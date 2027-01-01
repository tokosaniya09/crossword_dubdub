"""Experiment persistence repository.

Query/write helpers only. Repositories do not commit: callers wrap the work in
a transaction (services use :func:`src.db.config.get_session`) so that related
writes stay atomic.
"""
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.db.models import ExperimentRun


def create(
    session: Session,
    experiment_name: str,
    status: str = "pending",
    metadata_json: Optional[dict] = None,
) -> ExperimentRun:
    """Insert an experiment. Returns the flushed object."""
    experiment = ExperimentRun(
        experiment_name=experiment_name,
        status=status,
        metadata_json=metadata_json,
    )
    session.add(experiment)
    session.flush()
    return experiment


def get_by_id(session: Session, experiment_id) -> Optional[ExperimentRun]:
    """Fetch an experiment by primary key, or None if it does not exist."""
    return session.get(ExperimentRun, experiment_id)


def list_all(session: Session, limit: int = 100) -> List[ExperimentRun]:
    """List experiments, newest first."""
    stmt = (
        select(ExperimentRun)
        .order_by(ExperimentRun.created_at.desc())
        .limit(limit)
    )
    return list(session.scalars(stmt).all())


def update_status(
    session: Session, experiment_id, status: str
) -> Optional[ExperimentRun]:
    """Update the experiment status.

    Sets ``completed_at`` when transitioning to ``completed``; leaves it as-is
    for other statuses (it is only written on completion).
    Returns None if the experiment does not exist.
    """
    experiment = session.get(ExperimentRun, experiment_id)
    if experiment is None:
        return None
    experiment.status = status
    if status == "completed" and experiment.completed_at is None:
        experiment.completed_at = datetime.now(timezone.utc)
    session.flush()
    return experiment


def mark_completed(session: Session, experiment_id) -> Optional[ExperimentRun]:
    """Convenience wrapper: mark an experiment completed."""
    return update_status(session, experiment_id, "completed")


def mark_failed(session: Session, experiment_id) -> Optional[ExperimentRun]:
    """Convenience wrapper: mark an experiment failed."""
    return update_status(session, experiment_id, "failed")
