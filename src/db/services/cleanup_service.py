"""Cleanup log persistence service.

Owns transaction boundaries via get_session(). This module only *persists*
cleanup execution records; it does NOT implement the cleanup service or any
cron/scheduler (that is a later phase and is explicitly out of scope here).
"""
from datetime import datetime
from typing import List, Optional

from src.db.config import get_session
from src.db.models import CleanupLog
from src.db.repositories import cleanup_repository as repo


class CleanupLogServiceError(ValueError):
    """Raised when a cleanup log operation is invalid."""


def create_cleanup_log(is_dry_run: bool = False,
                     execution_metadata: Optional[dict] = None) -> CleanupLog:
    """Create a cleanup execution record (status defaults to 'success').

    The service does not perform cleanup; it only records that a cleanup
    execution started.
    """
    with get_session() as session:
        return repo.create(
            session,
            is_dry_run=is_dry_run,
            status="success",
            execution_metadata=execution_metadata,
        )


def update_cleanup_log(
    log_id,
    *,
    status: Optional[str] = None,
    completed_at: Optional[datetime] = None,
    execution_duration_ms: Optional[int] = None,
    deleted_snapshots_count: Optional[int] = None,
    deleted_articles_count: Optional[int] = None,
    error_message: Optional[str] = None,
    execution_metadata: Optional[dict] = None,
) -> CleanupLog:
    """Record completion details for a cleanup execution.

    This function performs no deletion itself; it only persists the outcome of
    a cleanup execution that some other (later) service will carry out.
    """
    with get_session() as session:
        log = repo.update_completion(
            session,
            log_id,
            status=status,
            completed_at=completed_at,
            execution_duration_ms=execution_duration_ms,
            deleted_snapshots_count=deleted_snapshots_count,
            deleted_articles_count=deleted_articles_count,
            error_message=error_message,
            execution_metadata=execution_metadata,
        )
        if log is None:
            raise CleanupLogServiceError(f"Cleanup log {log_id} not found")
        return log


def get_cleanup_log(log_id) -> Optional[CleanupLog]:
    with get_session() as session:
        return repo.get_by_id(session, log_id)


def list_cleanup_logs(limit: int = 100) -> List[CleanupLog]:
    with get_session() as session:
        return repo.list_all(session, limit=limit)
