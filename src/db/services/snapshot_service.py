"""News snapshot persistence service.

Owns transaction boundaries via get_session() and enforces the application-level
immutability rule: completed snapshots cannot be added to, modified, or deleted
through ordinary persistence operations (only expires_at may be updated for
retention, via explicit functions).
"""
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.db.config import get_session
from src.db.models import Article, NewsSnapshot
from src.db.repositories import snapshot_repository as repo

SNAPSHOT_TYPES = ("development", "training", "evaluation")
SNAPSHOT_STATUSES = ("pending", "completed", "failed")


def create_snapshot(puzzle_date, snapshot_type: str, status: str = "pending",
                   experiment_id=None, round_number: Optional[int] = None,
                   expires_at: Optional[datetime] = None,
                   ingestion_metadata: Optional[dict] = None) -> NewsSnapshot:
    """Create a news snapshot.

    Snapshots are created in a pending state by default and are marked completed
    only after successful ingestion validation (see mark_snapshot_completed).
    """
    if snapshot_type not in SNAPSHOT_TYPES:
        raise ValueError(f"Invalid snapshot type: {snapshot_type}")
    if status not in SNAPSHOT_STATUSES:
        raise ValueError(f"Invalid snapshot status: {status}")

    with get_session() as session:
        snapshot = repo.create(
            session,
            puzzle_date=puzzle_date,
            snapshot_type=snapshot_type,
            status=status,
            experiment_id=experiment_id,
            round_number=round_number,
            expires_at=expires_at,
            ingestion_metadata=ingestion_metadata,
        )
        return snapshot


def get_snapshot(snapshot_id) -> Optional[NewsSnapshot]:
    with get_session() as session:
        return repo.get_by_id(session, snapshot_id)


def get_snapshot_by_date_and_type(puzzle_date, snapshot_type: str) -> Optional[NewsSnapshot]:
    with get_session() as session:
        return repo.get_by_date_and_type(session, puzzle_date, snapshot_type)


def list_snapshots_by_experiment(experiment_id) -> List[NewsSnapshot]:
    with get_session() as session:
        return repo.list_by_experiment(session, experiment_id)


def list_snapshots_by_date(puzzle_date) -> List[NewsSnapshot]:
    with get_session() as session:
        return repo.list_by_puzzle_date(session, puzzle_date)


def list_completed_snapshots(puzzle_date=None) -> List[NewsSnapshot]:
    """Only completed snapshots are eligible for puzzle generation."""
    with get_session() as session:
        return repo.list_completed(session, puzzle_date=puzzle_date)


def _article_count(session: Session, snapshot_id) -> int:
    return session.scalar(
        select(func.count()).select_from(Article).where(
            Article.snapshot_id == snapshot_id
        )
    ) or 0


def mark_snapshot_completed(snapshot_id, expected_articles: Optional[int] = None) -> NewsSnapshot:
    """Mark a snapshot completed only after successful ingestion validation.

    Requires the snapshot to be pending. If ``expected_articles`` is provided,
    the snapshot must contain at least that many articles or ValueError is
    raised. Sets status='completed'.
    """
    with get_session() as session:
        snapshot = repo.get_by_id(session, snapshot_id)
        if snapshot is None:
            raise ValueError(f"Snapshot {snapshot_id} not found")
        if snapshot.status == "completed":
            raise ValueError(f"Snapshot {snapshot_id} is already completed")
        if snapshot.status != "pending":
            raise ValueError(
                f"Cannot mark snapshot {snapshot_id} completed from status "
                f"{snapshot.status!r}"
            )
        if expected_articles is not None:
            count = _article_count(session, snapshot_id)
            if count < expected_articles:
                raise ValueError(
                    f"Snapshot {snapshot_id} has {count} articles, "
                    f"expected at least {expected_articles}"
                )
        return repo.mark_completed(session, snapshot_id)


def mark_snapshot_failed(snapshot_id) -> NewsSnapshot:
    """Mark a pending snapshot as failed."""
    with get_session() as session:
        snapshot = repo.get_by_id(session, snapshot_id)
        if snapshot is None:
            raise ValueError(f"Snapshot {snapshot_id} not found")
        if snapshot.status == "completed":
            raise ValueError(f"Snapshot {snapshot_id} is completed and immutable")
        return repo.mark_failed(session, snapshot_id)


def extend_snapshot_expiry(snapshot_id, expires_at: datetime) -> Optional[NewsSnapshot]:
    """Extend retention for a snapshot (permitted even when completed)."""
    with get_session() as session:
        return repo.extend_expiry(session, snapshot_id, expires_at)


def snapshot_articles_count(snapshot_id) -> int:
    """Number of articles in a snapshot."""
    with get_session() as session:
        return _article_count(session, snapshot_id)
