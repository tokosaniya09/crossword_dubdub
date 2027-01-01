"""News snapshot persistence repository.

Query/write helpers only. Repositories do not commit; services wrap the work
in a transaction (via :func:`src.db.config.get_session`).

Immutability: the repository deliberately exposes *no* generic "update snapshot"
helper. Snapshot lifecycle changes are limited to explicit intent-revealing
functions (mark_completed / mark_failed / extend_expiry) and are guarded by the
application-level immutability check (snapshot_service).
"""
from datetime import datetime
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.db.models import NewsSnapshot


def create(
    session: Session,
    puzzle_date,
    snapshot_type: str,
    status: str = "pending",
    experiment_id=None,
    round_number: Optional[int] = None,
    expires_at: Optional[datetime] = None,
    ingestion_metadata: Optional[dict] = None,
) -> NewsSnapshot:
    """Insert a snapshot. The snapshot row is always created by a valid path."""
    snapshot = NewsSnapshot(
        puzzle_date=puzzle_date,
        snapshot_type=snapshot_type,
        status=status,
        experiment_id=experiment_id,
        round_number=round_number,
        expires_at=expires_at,
        ingestion_metadata=ingestion_metadata,
    )
    session.add(snapshot)
    session.flush()
    return snapshot


def get_by_id(session: Session, snapshot_id) -> Optional[NewsSnapshot]:
    """Fetch a snapshot by primary key, or None if it does not exist."""
    return session.get(NewsSnapshot, snapshot_id)


def get_by_date_and_type(
    session: Session, puzzle_date, snapshot_type: str
) -> Optional[NewsSnapshot]:
    """Fetch the snapshot for a puzzle date and type, or None."""
    stmt = (
        select(NewsSnapshot)
        .where(
            NewsSnapshot.puzzle_date == puzzle_date,
            NewsSnapshot.snapshot_type == snapshot_type,
        )
        .limit(1)
    )
    return session.scalars(stmt).first()


def list_by_experiment(session: Session, experiment_id) -> List[NewsSnapshot]:
    """List snapshots for an experiment, newest first."""
    stmt = (
        select(NewsSnapshot)
        .where(NewsSnapshot.experiment_id == experiment_id)
        .order_by(NewsSnapshot.created_at.desc())
    )
    return list(session.scalars(stmt).all())


def list_by_puzzle_date(session: Session, puzzle_date) -> List[NewsSnapshot]:
    """List all snapshots for a puzzle date."""
    stmt = (
        select(NewsSnapshot)
        .where(NewsSnapshot.puzzle_date == puzzle_date)
        .order_by(NewsSnapshot.created_at.desc())
    )
    return list(session.scalars(stmt).all())


def list_completed(session: Session, puzzle_date=None) -> List[NewsSnapshot]:
    """List completed snapshots.

    Returns only ``status == 'completed'`` rows, i.e. snapshots safe to use
    for puzzle generation. ``puzzle_date`` optionally narrows by date.
    """
    stmt = select(NewsSnapshot).where(NewsSnapshot.status == "completed")
    if puzzle_date is not None:
        stmt = stmt.where(NewsSnapshot.puzzle_date == puzzle_date)
    stmt = stmt.order_by(NewsSnapshot.puzzle_date.desc())
    return list(session.scalars(stmt).all())


def mark_completed(session: Session, snapshot_id) -> Optional[NewsSnapshot]:
    """Mark a pending snapshot as completed. Fails for already-completed rows.

    Raises ValueError if the snapshot is already completed (immutability guard).
    """
    snapshot = session.get(NewsSnapshot, snapshot_id)
    if snapshot is None:
        return None
    if snapshot.status == "completed":
        raise ValueError(f"Snapshot {snapshot_id} is already completed and immutable")
    snapshot.status = "completed"
    session.flush()
    return snapshot


def mark_failed(session: Session, snapshot_id) -> Optional[NewsSnapshot]:
    """Mark a pending snapshot as failed (pending -> failed only)."""
    snapshot = session.get(NewsSnapshot, snapshot_id)
    if snapshot is None:
        return None
    if snapshot.status == "completed":
        raise ValueError(f"Snapshot {snapshot_id} is completed and immutable")
    snapshot.status = "failed"
    session.flush()
    return snapshot


def extend_expiry(session: Session, snapshot_id, expires_at: datetime) -> Optional[NewsSnapshot]:
    """Update only ``expires_at`` on a snapshot (permitted even when completed).

    This is the one mutation allowed on completed snapshots for retention.
    """
    snapshot = session.get(NewsSnapshot, snapshot_id)
    if snapshot is None:
        return None
    snapshot.expires_at = expires_at
    session.flush()
    return snapshot
