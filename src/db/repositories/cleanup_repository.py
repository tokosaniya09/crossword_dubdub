"""Cleanup log persistence repository.

Query/write helpers only. Repositories do not commit.
"""
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.db.models import CleanupLog


def create(session: Session, *, is_dry_run: bool = False,
           status: str = "success", started_at=None,
           execution_metadata: Optional[dict] = None) -> CleanupLog:
    """Create a cleanup execution record."""
    log = CleanupLog(
        is_dry_run=is_dry_run,
        status=status,
        started_at=started_at if started_at is not None else datetime.now(timezone.utc),
        execution_metadata=execution_metadata,
    )
    session.add(log)
    session.flush()
    return log


def get_by_id(session: Session, log_id) -> Optional[CleanupLog]:
    return session.get(CleanupLog, log_id)


def list_all(session: Session, limit: int = 100) -> List[CleanupLog]:
    stmt = (
        select(CleanupLog)
        .order_by(CleanupLog.executed_at.desc())
        .limit(limit)
    )
    return list(session.scalars(stmt).all())


def update_completion(
    session: Session,
    log_id,
    *,
    status: Optional[str] = None,
    completed_at: Optional[datetime] = None,
    execution_duration_ms: Optional[int] = None,
    deleted_snapshots_count: Optional[int] = None,
    deleted_articles_count: Optional[int] = None,
    error_message: Optional[str] = None,
    execution_metadata: Optional[dict] = None,
) -> Optional[CleanupLog]:
    """Update completion status and counts for an execution record."""
    log = session.get(CleanupLog, log_id)
    if log is None:
        return None
    if status is not None:
        if status not in ("success", "failed"):
            raise ValueError(f"Invalid cleanup status: {status}")
        log.status = status
    if completed_at is not None:
        log.completed_at = completed_at
    else:
        log.completed_at = datetime.now(timezone.utc)
    if execution_duration_ms is not None:
        log.execution_duration_ms = execution_duration_ms
    if deleted_snapshots_count is not None:
        log.deleted_snapshots_count = deleted_snapshots_count
    if deleted_articles_count is not None:
        log.deleted_articles_count = deleted_articles_count
    if error_message is not None:
        log.error_message = error_message
    if execution_metadata is not None:
        log.execution_metadata = execution_metadata
    session.flush()
    return log
