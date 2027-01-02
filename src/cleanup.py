"""Automated cleanup service with dry-run support.

Phase F: identifies expired development snapshots, deletes them via the
authorized PostgreSQL cleanup function, and records audit logs.

Usage:
    python -m src.cleanup            # dry-run (default)
    python -m src.cleanup --dry-run  # dry-run
    python -m src.cleanup --execute  # destructive execution
"""
import argparse
import sys
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import select, func, text

from src.db.config import get_session
from src.db.models import Article, NewsSnapshot, PuzzleRun
from src.db.repositories import cleanup_repository as clean_repo


def _eligible_snapshots(session) -> List[NewsSnapshot]:
    """Identify eligible snapshots at the database level (no Python filtering)."""
    stmt = (
        select(NewsSnapshot)
        .where(
            NewsSnapshot.snapshot_type == "development",
            NewsSnapshot.expires_at.is_not(None),
            NewsSnapshot.expires_at < text("NOW()"),
        )
        .where(
            ~NewsSnapshot.id.in_(
                select(PuzzleRun.snapshot_id)
            )
        )
        .order_by(NewsSnapshot.expires_at)
    )
    return list(session.scalars(stmt).all())


def _count_articles(session, snapshot_ids) -> int:
    if not snapshot_ids:
        return 0
    stmt = select(func.count()).select_from(Article).where(Article.snapshot_id.in_(snapshot_ids))
    return session.scalar(stmt) or 0


def _last_cleanup_log_id(session) -> Optional[str]:
    logs = clean_repo.list_all(session, limit=1)
    return logs[0].id if logs else None


def _audit(status: str, started: datetime, completed: datetime, duration_ms: int,
           dry_run: bool, eligible_count: int, projected_articles: int,
           deleted_snapshots: int, deleted_articles: int,
           snapshot_ids: List[str], error: Optional[str]) -> None:
    """Persist a cleanup audit entry in its own transaction (separate commit)."""
    metadata = {
        "eligible_snapshot_ids": snapshot_ids,
        "projected_snapshots": eligible_count,
        "projected_articles": projected_articles,
    }
    if dry_run:
        metadata["projected_deletion_snapshots"] = eligible_count
        metadata["projected_deletion_articles"] = projected_articles
        metadata["deleted_snapshots"] = 0
        metadata["deleted_articles"] = 0
    else:
        metadata["deleted_snapshots"] = deleted_snapshots
        metadata["deleted_articles"] = deleted_articles
    if error:
        metadata["error"] = error
    try:
        with get_session() as session:
            log = clean_repo.create(
                session,
                is_dry_run=dry_run,
                status=status,
                started_at=started,
                execution_metadata=metadata,
            )
            clean_repo.update_completion(
                session,
                log.id,
                status=status,
                completed_at=completed,
                execution_duration_ms=duration_ms,
                deleted_snapshots_count=0 if dry_run else deleted_snapshots,
                deleted_articles_count=0 if dry_run else deleted_articles,
                error_message=error,
                execution_metadata=metadata,
            )
    except Exception:
        # Audit persistence must never mask the primary operation result.
        pass


def run_cleanup(dry_run: bool = True) -> dict:
    started = datetime.now(timezone.utc)
    eligible: List[NewsSnapshot] = []
    snapshot_ids: List[str] = []
    projected_articles = 0
    deleted_snapshots = 0
    deleted_articles = 0
    error: Optional[str] = None
    status = "success"

    try:
        with get_session() as session:
            eligible = _eligible_snapshots(session)
            snapshot_ids = [str(s.id) for s in eligible]
            projected_articles = _count_articles(session, [s.id for s in eligible])

        if not dry_run:
            # Execute authorized deletion; each snapshot revalidated inside
            # the SECURITY DEFINER function (eligibility revalidation).
            for snap in eligible:
                with get_session() as session:
                    session.execute(
                        text("SELECT authorized_delete_expired_development_snapshot(:id)"),
                        {"id": snap.id},
                    )
                deleted_snapshots += 1
            # Actual deleted article count: only meaningful when a snapshot was
            # deleted. Recompute via a cleanup log row is not tracked per-snapshot;
            # use the projected count when deletion succeeded.
            deleted_articles = projected_articles if deleted_snapshots else 0
    except Exception as e:
        status = "failed"
        error = str(e)

    completed = datetime.now(timezone.utc)
    duration_ms = int((completed - started).total_seconds() * 1000)

    _audit(
        status=status,
        started=started,
        completed=completed,
        duration_ms=duration_ms,
        dry_run=dry_run,
        eligible_count=len(snapshot_ids),
        projected_articles=projected_articles,
        deleted_snapshots=deleted_snapshots,
        deleted_articles=deleted_articles,
        snapshot_ids=snapshot_ids,
        error=error,
    )

    return {
        "dry_run": dry_run,
        "status": status,
        "eligible_snapshots": len(snapshot_ids),
        "eligible_articles": projected_articles,
        "deleted_snapshots": 0 if dry_run else deleted_snapshots,
        "deleted_articles": 0 if dry_run else deleted_articles,
        "duration_ms": duration_ms,
        "error": error,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Automated cleanup service")
    parser.add_argument("--dry-run", action="store_true", help="Run in dry-run mode (default)")
    parser.add_argument("--execute", action="store_true", help="Perform destructive cleanup")
    args = parser.parse_args(argv)

    if args.dry_run and args.execute:
        print("Error: --dry-run and --execute are mutually exclusive", file=sys.stderr)
        return 2

    dry_run = not args.execute
    result = run_cleanup(dry_run=dry_run)

    print(f"Cleanup {'(dry-run)' if dry_run else '(execute)'}: {result['status']}")
    print(f"Eligible snapshots: {result['eligible_snapshots']}")
    print(f"Eligible articles: {result['eligible_articles']}")
    if not dry_run:
        print(f"Deleted snapshots: {result['deleted_snapshots']}")
        print(f"Deleted articles: {result['deleted_articles']}")
    if result.get("error"):
        print(f"Error: {result['error']}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())