"""Puzzle run persistence repository.

Query/write helpers only. Repositories do not commit.
"""
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.db.models import PuzzleRun

EXPECTED_PERSONAS = ("sports_fan", "entertainment_fan", "current_affairs_fan")


def create(session: Session, *, snapshot_id, puzzle_id: str,
           experiment_id=None, creator_version: Optional[str] = None,
           puzzle_config=None, grid_data=None, status: str = "generated",
           started_at=None) -> PuzzleRun:
    """Insert a puzzle run bound to a (completed) snapshot."""
    run = PuzzleRun(
        snapshot_id=snapshot_id,
        experiment_id=experiment_id,
        puzzle_id=puzzle_id,
        status=status,
        creator_version=creator_version,
        puzzle_config=puzzle_config,
        grid_data=grid_data,
        started_at=started_at,
    )
    session.add(run)
    session.flush()
    return run


def get_by_id(session: Session, run_id) -> Optional[PuzzleRun]:
    return session.get(PuzzleRun, run_id)


def get_by_puzzle_id(session: Session, puzzle_id: str) -> Optional[PuzzleRun]:
    stmt = select(PuzzleRun).where(PuzzleRun.puzzle_id == puzzle_id)
    return session.scalars(stmt).first()


def list_by_experiment(session: Session, experiment_id) -> List[PuzzleRun]:
    stmt = (
        select(PuzzleRun)
        .where(PuzzleRun.experiment_id == experiment_id)
        .order_by(PuzzleRun.created_at.desc())
    )
    return list(session.scalars(stmt).all())


def list_by_snapshot(session: Session, snapshot_id) -> List[PuzzleRun]:
    stmt = (
        select(PuzzleRun)
        .where(PuzzleRun.snapshot_id == snapshot_id)
        .order_by(PuzzleRun.created_at.desc())
    )
    return list(session.scalars(stmt).all())


def save_puzzle_data(session: Session, run_id, *, puzzle_config=None,
                     grid_data=None, puzzle_id: Optional[str] = None,
                     creator_version: Optional[str] = None) -> Optional[PuzzleRun]:
    """Persist generated puzzle data for a run."""
    run = session.get(PuzzleRun, run_id)
    if run is None:
        return None
    if puzzle_config is not None:
        run.puzzle_config = puzzle_config
    if grid_data is not None:
        run.grid_data = grid_data
    if puzzle_id is not None:
        run.puzzle_id = puzzle_id
    if creator_version is not None:
        run.creator_version = creator_version
    session.flush()
    return run


def save_evaluation_results(session: Session, run_id, evaluation_results: dict) -> Optional[PuzzleRun]:
    """Persist player evaluation results for a run.

    Validates that evaluation_results contains exactly three distinct expected
    personas (sports, entertainment, current_affairs). Raises ValueError
    otherwise.
    """
    if not isinstance(evaluation_results, dict):
        raise ValueError("evaluation_results must be a mapping")
    keys = set(evaluation_results.keys())
    expected = set(EXPECTED_PERSONAS)
    if keys != expected:
        raise ValueError(
            f"evaluation_results must contain exactly the three personas "
            f"{sorted(expected)}, got {sorted(keys)}"
        )
    run = session.get(PuzzleRun, run_id)
    if run is None:
        return None
    run.evaluation_results = dict(evaluation_results)
    session.flush()
    return run


def update_status(session: Session, run_id, status: str) -> Optional[PuzzleRun]:
    """Update the execution status of a puzzle run."""
    run = session.get(PuzzleRun, run_id)
    if run is None:
        return None
    allowed = {"generated", "evaluating", "completed"}
    if status not in allowed:
        raise ValueError(f"Invalid puzzle status: {status}")
    run.status = status
    if status == "completed":
        run.completed_at = datetime.now(timezone.utc)
    if run.started_at is None:
        run.started_at = datetime.now(timezone.utc)
    session.flush()
    return run


def mark_completed(session: Session, run_id) -> Optional[PuzzleRun]:
    """Mark a run completed only if evaluation results are present and valid."""
    run = session.get(PuzzleRun, run_id)
    if run is None:
        return None
    if not isinstance(run.evaluation_results, dict):
        raise ValueError("Cannot complete puzzle run without evaluation results")
    keys = set(run.evaluation_results.keys())
    if keys != set(EXPECTED_PERSONAS):
        raise ValueError(
            "Cannot complete puzzle run: evaluation_results must contain all "
            "three personas (sports, entertainment, current_affairs)"
        )
    run.status = "completed"
    run.completed_at = datetime.now(timezone.utc)
    session.flush()
    return run
