"""Experiment persistence service.

Owns transaction boundaries via get_session().
"""
from typing import Optional

from src.db.config import get_session
from src.db.repositories import experiment_repository as repo


def create_experiment(experiment_name: str, status: str = "pending",
                     metadata_json: Optional[dict] = None):
    with get_session() as session:
        return repo.create(session, experiment_name, status=status,
                           metadata_json=metadata_json)


def get_experiment(experiment_id):
    with get_session() as session:
        return repo.get_by_id(session, experiment_id)


def list_experiments(limit: int = 100):
    with get_session() as session:
        return repo.list_all(session, limit=limit)


def update_status(experiment_id, status: str):
    with get_session() as session:
        return repo.update_status(session, experiment_id, status)


def mark_completed(experiment_id):
    with get_session() as session:
        return repo.mark_completed(session, experiment_id)


def mark_failed(experiment_id):
    with get_session() as session:
        return repo.mark_failed(session, experiment_id)


def save_learning_state(experiment_id, learning_state: dict):
    with get_session() as session:
        experiment = repo.get_by_id(session, experiment_id)
        if experiment is None:
            return None
        experiment.learning_state = learning_state
        session.flush()
        return experiment
