"""Article persistence repository.

Query/write helpers only. Repositories do not commit; services wrap the work
in a transaction (via :func:`src.db.config.get_session`).

Immutability: articles belonging to a completed snapshot must not be added,
modified, or deleted through ordinary persistence operations. The repository
exposes no generic update/delete helpers; the service layer enforces the guard.
"""
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.db.models import Article


def insert(session: Session, *, snapshot_id, title: str, canonical_url: str,
           topic: str, source_name: Optional[str] = None,
           publication_datetime=None, publication_timezone: Optional[str] = None,
           extracted_content: Optional[str] = None,
           content_hash: Optional[str] = None,
           extraction_status: str = "success") -> Article:
    """Insert a single article. Raises IntegrityError on duplicate URL."""
    article = Article(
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
    session.add(article)
    session.flush()
    return article


def bulk_insert(session: Session, *, snapshot_id, articles) -> List[Article]:
    """Bulk insert articles. Returns the list of inserted objects.

    Raises IntegrityError on a duplicate canonical_url within the same snapshot.
    """
    out: List[Article] = []
    for a in articles:
        article = Article(
            snapshot_id=snapshot_id,
            title=a["title"],
            canonical_url=a["canonical_url"],
            topic=a.get("topic", "other"),
            source_name=a.get("source_name"),
            publication_datetime=a.get("publication_datetime"),
            publication_timezone=a.get("publication_timezone"),
            extracted_content=a.get("extracted_content"),
            content_hash=a.get("content_hash"),
            extraction_status=a.get("extraction_status", "success"),
        )
        session.add(article)
        out.append(article)
    session.flush()
    return out


def get_by_id(session: Session, article_id) -> Optional[Article]:
    return session.get(Article, article_id)


def list_by_snapshot(session: Session, snapshot_id) -> List[Article]:
    """List articles for a snapshot, newest publication first."""
    stmt = (
        select(Article)
        .where(Article.snapshot_id == snapshot_id)
        .order_by(Article.publication_datetime.desc().nullslast(), Article.created_at.desc())
    )
    return list(session.scalars(stmt).all())


def list_by_topic(session: Session, snapshot_id, topic: str) -> List[Article]:
    """List articles for a snapshot filtered by topic."""
    stmt = (
        select(Article)
        .where(Article.snapshot_id == snapshot_id, Article.topic == topic)
        .order_by(Article.publication_datetime.desc().nullslast(), Article.created_at.desc())
    )
    return list(session.scalars(stmt).all())


def list_by_publication_date(session: Session, *, from_dt=None, to_dt=None,
                            snapshot_id=None, limit: int = 100) -> List[Article]:
    """List articles filtered by publication date range."""
    stmt = select(Article)
    if snapshot_id is not None:
        stmt = stmt.where(Article.snapshot_id == snapshot_id)
    if from_dt is not None:
        stmt = stmt.where(Article.publication_datetime >= from_dt)
    if to_dt is not None:
        stmt = stmt.where(Article.publication_datetime <= to_dt)
    stmt = stmt.order_by(Article.publication_datetime.desc().nullslast()).limit(limit)
    return list(session.scalars(stmt).all())


def canonical_url_exists(session: Session, snapshot_id, canonical_url: str) -> bool:
    """Check whether a canonical URL already exists for a snapshot."""
    stmt = select(Article.id).where(
        Article.snapshot_id == snapshot_id, Article.canonical_url == canonical_url
    ).limit(1)
    return session.scalar(stmt) is not None


def content_hash_exists(session: Session, snapshot_id, content_hash: str) -> bool:
    """Check whether a content hash already exists for a snapshot."""
    stmt = select(Article.id).where(
        Article.snapshot_id == snapshot_id, Article.content_hash == content_hash
    ).limit(1)
    return session.scalar(stmt) is not None


def get_by_canonical_url(session: Session, snapshot_id, canonical_url: str) -> Optional[Article]:
    """Fetch an article by snapshot + canonical URL, or None."""
    stmt = select(Article).where(
        Article.snapshot_id == snapshot_id, Article.canonical_url == canonical_url
    )
    return session.scalars(stmt).first()
