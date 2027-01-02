"""Article persistence service.

Owns transaction boundaries via get_session(). Enforces:
  - Articles always belong to a valid snapshot (FK + explicit check).
  - No silent overwrite of existing articles on duplicate canonical_url
    (raises IntegrityError / ValueError; the unique constraint is authoritative).
  - Duplicate content hashes are handled as duplicates, not overwrites.
  - Completed snapshots are immutable through ordinary operations.
"""
from datetime import datetime
from typing import Iterable, List, Optional

from sqlalchemy.exc import IntegrityError

from src.db.config import get_session
from src.db.models import Article, NewsSnapshot
from src.db.repositories import article_repository as repo


class SnapshotImmunityError(ValueError):
    """Raised when an article operation would modify a completed snapshot."""


def _validate_articles_not_completed(session, snapshot_id) -> None:
    """Raise if the snapshot is completed (immutable)."""
    snapshot = session.get(NewsSnapshot, snapshot_id)
    if snapshot is None:
        raise ValueError(f"Snapshot {snapshot_id} not found")
    if snapshot.status == "completed":
        raise SnapshotImmunityError(
            f"Snapshot {snapshot_id} is completed and immutable"
        )


def _to_articles(items: Iterable[dict]) -> List[dict]:
    return list(items)


def insert_article(snapshot_id, title: str, canonical_url: str, topic: str,
                  source_name: Optional[str] = None,
                  publication_datetime: Optional[datetime] = None,
                  publication_timezone: Optional[str] = None,
                  extracted_content: Optional[str] = None,
                  content_hash: Optional[str] = None,
                  extraction_status: str = "success") -> Article:
    """Insert one article into a pending snapshot.

    Raises SnapshotImmunityError if the snapshot is completed, and propagates
    IntegrityError if the canonical URL is already used in the snapshot.
    """
    with get_session() as session:
        _validate_articles_not_completed(session, snapshot_id)
        return repo.insert(
            session,
            snapshot_id=snapshot_id,
            title=title,
            canonical_url=canonical_url,
            topic=topic,
            source_name=source_name,
            publication_datetime=publication_datetime,
            publication_timezone=publication_timezone,
            extracted_content=extracted_content,
            content_hash=content_hash,
            extraction_status=extraction_status,
        )


def insert_articles_bulk(snapshot_id, articles: Iterable[dict]) -> List[Article]:
    """Bulk insert articles into a pending snapshot.

    Raises SnapshotImmunityError for a completed snapshot. Propagates
    IntegrityError on a duplicate canonical_url within the snapshot (all rows
    are rolled back by the transaction boundary).
    """
    with get_session() as session:
        _validate_articles_not_completed(session, snapshot_id)
        return repo.bulk_insert(session, snapshot_id=snapshot_id,
                                articles=list(articles))


import uuid as _uuid

def get_article(article_id) -> Optional[Article]:
    if isinstance(article_id, str):
        try:
            article_id = _uuid.UUID(article_id)
        except (ValueError, AttributeError):
            return None
    with get_session() as session:
        return repo.get_by_id(session, article_id)


def list_articles(snapshot_id) -> List[Article]:
    with get_session() as session:
        return repo.list_by_snapshot(session, snapshot_id)


def list_articles_by_topic(snapshot_id, topic: str) -> List[Article]:
    with get_session() as session:
        return repo.list_by_topic(session, snapshot_id, topic)


def list_articles_by_publication_date(*, snapshot_id=None, from_dt=None, to_dt=None,
                                     limit: int = 100) -> List[Article]:
    with get_session() as session:
        return repo.list_by_publication_date(
            session, from_dt=from_dt, to_dt=to_dt,
            snapshot_id=snapshot_id, limit=limit,
        )


def article_canonical_url_exists(snapshot_id, canonical_url: str) -> bool:
    with get_session() as session:
        return repo.canonical_url_exists(session, snapshot_id, canonical_url)


def article_content_hash_exists(snapshot_id, content_hash: str) -> bool:
    with get_session() as session:
        return repo.content_hash_exists(session, snapshot_id, content_hash)


def get_article_by_canonical_url(snapshot_id, canonical_url: str) -> Optional[Article]:
    with get_session() as session:
        return repo.get_by_canonical_url(session, snapshot_id, canonical_url)


def insert_article_or_duplicate(snapshot_id, title: str, canonical_url: str, topic: str,
                              source_name: Optional[str] = None,
                              publication_datetime: Optional[datetime] = None,
                              publication_timezone: Optional[str] = None,
                              extracted_content: Optional[str] = None,
                              content_hash: Optional[str] = None,
                              extraction_status: str = "success") -> Article:
    """Insert an article, returning the existing one if the canonical URL exists.

    This is the non-throwing helper for idempotent ingestion. It does NOT
    overwrite the existing article; it returns the stored row.

    The insert runs inside a savepoint so that a concurrent insert of the same
    canonical URL (IntegrityError) can be rolled back to the savepoint without
    aborting the outer transaction; the existing row is then re-read safely.
    """
    with get_session() as session:
        _validate_articles_not_completed(session, snapshot_id)
        existing = repo.get_by_canonical_url(session, snapshot_id, canonical_url)
        if existing is not None:
            return existing
        try:
            # Savepoint: an IntegrityError (e.g. duplicate canonical_url from a
            # concurrent writer) rolls back only this nested transaction, leaving
            # the outer transaction usable for the re-query below.
            with session.begin_nested():
                return repo.insert(
                    session,
                    snapshot_id=snapshot_id,
                    title=title,
                    canonical_url=canonical_url,
                    topic=topic,
                    source_name=source_name,
                    publication_datetime=publication_datetime,
                    publication_timezone=publication_timezone,
                    extracted_content=extracted_content,
                    content_hash=content_hash,
                    extraction_status=extraction_status,
                )
        except IntegrityError:
            # The failed savepoint was rolled back by SQLAlchemy; the outer
            # transaction is no longer in a failed state, so this query works.
            existing = repo.get_by_canonical_url(session, snapshot_id, canonical_url)
            if existing is None:
                raise
            return existing
