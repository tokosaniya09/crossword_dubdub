"""Puzzle run persistence service.

Owns transaction boundaries via get_session(). Enforces:
  - A puzzle run must be created against a completed snapshot.
  - All three player persona results are preserved independently in
    evaluation_results JSONB; exactly three distinct expected personas are
    required before a run can be marked completed.
"""
from datetime import datetime, timezone
from typing import List, Optional

from src.db.config import get_session
from src.db.models import NewsSnapshot, PuzzleRun
from src.db.repositories import puzzle_repository as repo

EXPECTED_PERSONAS = ("sports_fan", "entertainment_fan", "current_affairs_fan")


class PuzzleValidationError(ValueError):
    """Raised when puzzle run state is invalid."""


def _require_completed_snapshot(session, snapshot_id) -> NewsSnapshot:
    snapshot = session.get(NewsSnapshot, snapshot_id)
    if snapshot is None:
        raise PuzzleValidationError(f"Snapshot {snapshot_id} not found")
    if snapshot.status != "completed":
        raise PuzzleValidationError(
            f"Puzzle run requires a completed snapshot; snapshot "
            f"{snapshot_id} is {snapshot.status!r}"
        )
    return snapshot


def create_puzzle_run(snapshot_id, puzzle_id: str,
                     experiment_id=None, creator_version: Optional[str] = None,
                     puzzle_config: Optional[dict] = None,
                     grid_data: Optional[dict] = None) -> PuzzleRun:
    """Create a puzzle run against a completed snapshot."""
    with get_session() as session:
        _require_completed_snapshot(session, snapshot_id)
        return repo.create(
            session,
            snapshot_id=snapshot_id,
            puzzle_id=puzzle_id,
            experiment_id=experiment_id,
            creator_version=creator_version,
            puzzle_config=puzzle_config,
            grid_data=grid_data,
        )


def save_puzzle_data(run_id, *, puzzle_config: Optional[dict] = None,
                    grid_data: Optional[dict] = None,
                    puzzle_id: Optional[str] = None,
                    creator_version: Optional[str] = None) -> PuzzleRun:
    """Persist generated puzzle data for a run (e.g. grid + clues)."""
    with get_session() as session:
        run = repo.save_puzzle_data(
            session, run_id,
            puzzle_config=puzzle_config,
            grid_data=grid_data,
            puzzle_id=puzzle_id,
            creator_version=creator_version,
        )
        if run is None:
            raise PuzzleValidationError(f"Puzzle run {run_id} not found")
        return run


def save_evaluation_results(run_id, evaluation_results: dict) -> PuzzleRun:
    """Persist player evaluation results for a run.

    Requires exactly the three expected personas, each present exactly once.
    """
    with get_session() as session:
        run = repo.get_by_id(session, run_id)
        if run is None:
            raise PuzzleValidationError(f"Puzzle run {run_id} not found")
        _validate_evaluation_results(evaluation_results)
        return repo.save_evaluation_results(session, run_id, evaluation_results)


def _validate_evaluation_results(evaluation_results: dict) -> None:
    if not isinstance(evaluation_results, dict):
        raise PuzzleValidationError("evaluation_results must be a mapping")
    keys = set(evaluation_results.keys())
    expected = set(EXPECTED_PERSONAS)
    missing = expected - keys
    extra = keys - expected
    if missing or extra:
        raise PuzzleValidationError(
            f"evaluation_results must contain exactly the three personas "
            f"{sorted(expected)}; missing={sorted(missing)}, extra={sorted(extra)}"
        )


def complete_puzzle_run(run_id) -> PuzzleRun:
    """Mark a run completed only after all three persona evaluations exist."""
    with get_session() as session:
        run = repo.get_by_id(session, run_id)
        if run is None:
            raise PuzzleValidationError(f"Puzzle run {run_id} not found")
        _validate_evaluation_results(run.evaluation_results or {})
        return repo.mark_completed(session, run_id)


def update_puzzle_status(run_id, status: str) -> PuzzleRun:
    with get_session() as session:
        run = repo.update_status(session, run_id, status)
        if run is None:
            raise PuzzleValidationError(f"Puzzle run {run_id} not found")
        return run


def get_puzzle_run(run_id) -> Optional[PuzzleRun]:
    with get_session() as session:
        return repo.get_by_id(session, run_id)


def get_puzzle_run_by_puzzle_id(puzzle_id: str) -> Optional[PuzzleRun]:
    with get_session() as session:
        return repo.get_by_puzzle_id(session, puzzle_id)


def list_puzzle_runs_by_experiment(experiment_id) -> List[PuzzleRun]:
    with get_session() as session:
        return repo.list_by_experiment(session, experiment_id)


def list_puzzle_runs_by_snapshot(snapshot_id) -> List[PuzzleRun]:
    with get_session() as session:
        return repo.list_by_snapshot(session, snapshot_id)
