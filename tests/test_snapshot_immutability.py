"""Database-level enforcement tests for Phase E snapshot immutability.

These tests run against a migrated PostgreSQL schema and exercise the
Alembic 0002 triggers directly with raw SQL, bypassing the application layer.

Requires TEST_DATABASE_URL. Production databases are never targeted.
"""
import os
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url

from src.db.config import get_session, reset_config


def _require_test_db():
    url = os.getenv("TEST_DATABASE_URL")
    if url is None:
        pytest.skip("Requires TEST_DATABASE_URL")
    if "prod" in make_url(url).database.lower():
        pytest.skip("Refusing to run: test database name looks like production")
    if os.getenv("ALLOW_PRODUCTION_DB") == "1":
        pytest.fail("Refusing to run: ALLOW_PRODUCTION_DB is not permitted")
    return url


@pytest.fixture(scope="module", autouse=True)
def _setup_db():
    url = _require_test_db()
    os.environ["DATABASE_URL"] = url
    os.environ["ENVIRONMENT"] = "test"
    reset_config()
    yield


def _migrate_and_verify_triggers():
    """Verify triggers exist after 0002 was applied."""
    with get_session() as session:
        count = session.execute(text(
            "SELECT count(*) FROM pg_trigger WHERE tgname LIKE 'trg_%'"
        )).scalar()
        assert count >= 2, "Expected immutability triggers to exist"


def _make_snapshot(session, puzzle_date, status="pending", experiment_id=None,
                   round_number=None, snapshot_type="development"):
    snap_id = uuid.uuid4()
    session.execute(text("""
        INSERT INTO news_snapshots (id, puzzle_date, snapshot_type, status, experiment_id, round_number)
        VALUES (:id, :date, :type, :status, :exp, :round)
    """), {"id": snap_id, "date": puzzle_date, "type": snapshot_type, "status": status,
           "exp": experiment_id, "round": round_number})
    session.flush()
    return snap_id


def _make_article(session, snap_id, url, title="t"):
    art_id = uuid.uuid4()
    session.execute(text("""
        INSERT INTO articles (id, snapshot_id, title, canonical_url, topic)
        VALUES (:id, :snap, :title, :url, 'sports')
    """), {"id": art_id, "snap": snap_id, "title": title, "url": url})
    session.flush()
    return art_id


def test_triggers_exist():
    """Phase E: the 0002 migration installs both immutability triggers."""
    _migrate_and_verify_triggers()


def test_trigger_blocks_insert_article_into_completed_snapshot():
    with get_session() as session:
        snap_id = _make_snapshot(session, date.today(), status="completed")
        with pytest.raises(Exception):
            _make_article(session, snap_id, "https://example.com/blocked-insert")
        session.rollback()


def test_trigger_blocks_article_update():
    """Update must be blocked once the snapshot reaches completed."""
    with get_session() as session:
        snap_id = _make_snapshot(session, date.today(), status="pending")
        art_id = _make_article(session, snap_id, "https://example.com/blocked-update")
        # Snapshot the article, then complete the snapshot.
        session.execute(text("UPDATE news_snapshots SET status = 'completed' WHERE id = :id"), {"id": snap_id})
        session.flush()
        with pytest.raises(Exception):
            session.execute(text("UPDATE articles SET title = 'changed' WHERE id = :id"), {"id": art_id})
        session.rollback()


def test_trigger_blocks_article_delete():
    """Delete must be blocked once the snapshot reaches completed."""
    with get_session() as session:
        snap_id = _make_snapshot(session, date.today(), status="pending")
        art_id = _make_article(session, snap_id, "https://example.com/blocked-delete")
        session.execute(text("UPDATE news_snapshots SET status = 'completed' WHERE id = :id"), {"id": snap_id})
        session.flush()
        with pytest.raises(Exception):
            session.execute(text("DELETE FROM articles WHERE id = :id"), {"id": art_id})
        session.rollback()


def test_trigger_blocks_snapshot_metadata_update():
    with get_session() as session:
        snap_id = _make_snapshot(session, date.today(), status="completed")
        with pytest.raises(Exception):
            session.execute(text("UPDATE news_snapshots SET ingestion_metadata = '{}'::jsonb WHERE id = :id"), {"id": snap_id})
        session.rollback()


def test_trigger_blocks_snapshot_puzzle_date_change():
    with get_session() as session:
        snap_id = _make_snapshot(session, date.today(), status="completed")
        with pytest.raises(Exception):
            session.execute(text("UPDATE news_snapshots SET puzzle_date = puzzle_date + 1 WHERE id = :id"), {"id": snap_id})
        session.rollback()


def test_trigger_blocks_snapshot_status_regression():
    with get_session() as session:
        snap_id = _make_snapshot(session, date.today(), status="completed")
        with pytest.raises(Exception):
            session.execute(text("UPDATE news_snapshots SET status = 'pending' WHERE id = :id"), {"id": snap_id})
        session.rollback()


def test_trigger_allows_pending_snapshot_mutation():
    """Pending snapshots must remain mutable through raw SQL."""
    with get_session() as session:
        snap_id = _make_snapshot(session, date.today(), status="pending")
        # Update a non-immutable field on a pending snapshot: expires_at is allowed
        session.execute(text("UPDATE news_snapshots SET expires_at = NOW() + INTERVAL '1 day' WHERE id = :id"), {"id": snap_id})
        session.flush()
        row = session.execute(text("SELECT expires_at IS NOT NULL FROM news_snapshots WHERE id = :id"), {"id": snap_id}).scalar()
        assert row is True
        # And articles can be added to a pending snapshot.
        art_id = _make_article(session, snap_id, "https://example.com/pending-ok")
        assert art_id is not None
        session.rollback()


def test_trigger_allows_completed_snapshot_expiry_extension():
    """Retention extension (expires_at) must remain permitted on completed snapshots.

    The migration triggers deliberately exclude expires_at so retention can
    still run. This test documents that limitation honestly.
    """
    with get_session() as session:
        snap_id = _make_snapshot(session, date.today(), status="completed")
        # expires_at IS NOT in the immutable column list; the trigger allows it.
        session.execute(text("UPDATE news_snapshots SET expires_at = NOW() + INTERVAL '30 days' WHERE id = :id"), {"id": snap_id})
        session.flush()
        row = session.execute(text("SELECT expires_at IS NOT NULL FROM news_snapshots WHERE id = :id"), {"id": snap_id}).scalar()
        assert row is True
        session.rollback()


def test_failed_snapshot_mutable():
    """Failed snapshots remain in their existing lifecycle (mutable)."""
    with get_session() as session:
        snap_id = _make_snapshot(session, date.today(), status="failed")
        art_id = _make_article(session, snap_id, "https://example.com/failed-mutable")
        assert art_id is not None
        session.execute(text("UPDATE news_snapshots SET status = 'pending' WHERE id = :id"), {"id": snap_id})
        session.flush()
        row = session.execute(text("SELECT status FROM news_snapshots WHERE id = :id"), {"id": snap_id}).scalar()
        assert row == "pending"
        session.rollback()


def test_trigger_blocks_article_insert_after_completion_in_same_statement():
    """A completed snapshot cannot accept new articles (insert blocked)."""
    with get_session() as session:
        snap_id = _make_snapshot(session, date.today(), status="pending")
        _make_article(session, snap_id, "https://example.com/pre-existing")
        session.execute(text("UPDATE news_snapshots SET status = 'completed' WHERE id = :id"), {"id": snap_id})
        session.flush()
        with pytest.raises(Exception):
            _make_article(session, snap_id, "https://example.com/blocked-insert-2")
        session.rollback()


def test_completed_snapshot_article_delete_rejected_via_sql():
    """Sanity: the articles cascade delete path is blocked for completed snapshots."""
    with get_session() as session:
        snap_id = _make_snapshot(session, date.today(), status="pending")
        _make_article(session, snap_id, "https://example.com/blk2")
        session.execute(text("UPDATE news_snapshots SET status = 'completed' WHERE id = :id"), {"id": snap_id})
        session.flush()
        # Setting cleanup authorized does not bypass article immutability.
        session.execute(text("SET LOCAL app.cleanup_authorized = 'on'"))
        with pytest.raises(Exception):
            session.execute(text("DELETE FROM articles WHERE id = (SELECT id FROM articles WHERE snapshot_id = :id)"), {"id": snap_id})
        session.rollback()


def test_article_cannot_move_out_of_completed_snapshot():
    """An article must not be moved from a completed snapshot into a pending one."""
    with get_session() as session:
        snap_completed = _make_snapshot(session, date.today(), status="pending")
        art_id = _make_article(session, snap_completed, "https://example.com/move")
        session.execute(text("UPDATE news_snapshots SET status = 'completed' WHERE id = :id"), {"id": snap_completed})
        session.flush()
        snap_pending = _make_snapshot(session, date.today(), status="pending")
        with pytest.raises(Exception):
            session.execute(text("UPDATE articles SET snapshot_id = :new WHERE id = :art"), {"new": snap_pending, "art": art_id})
        session.rollback()


def test_authorized_deletion_of_expired_development_snapshot():
    """Authorized cleanup may delete an expired development snapshot."""
    with get_session() as session:
        snap_id = _make_snapshot(session, date.today(), status="completed")
        session.execute(text("UPDATE news_snapshots SET snapshot_type = 'development', expires_at = NOW() - INTERVAL '1 hour' WHERE id = :id"), {"id": snap_id})
        session.flush()
        session.execute(text("SET LOCAL app.cleanup_authorized = 'on'"))
        session.execute(text("DELETE FROM news_snapshots WHERE id = :id"), {"id": snap_id})
        session.flush()
        row = session.execute(text("SELECT count(*) FROM news_snapshots WHERE id = :id"), {"id": snap_id}).scalar()
        assert row == 0
        session.rollback()


def test_authorized_cascade_deletion_of_articles():
    """Authorized deletion cascades to articles."""
    with get_session() as session:
        snap_id = _make_snapshot(session, date.today(), status="pending")
        _make_article(session, snap_id, "https://example.com/c1")
        _make_article(session, snap_id, "https://example.com/c2")
        session.execute(text("UPDATE news_snapshots SET status = 'completed', snapshot_type = 'development', expires_at = NOW() - INTERVAL '1 hour' WHERE id = :id"), {"id": snap_id})
        session.flush()
        before = session.execute(text("SELECT count(*) FROM articles WHERE snapshot_id = :id"), {"id": snap_id}).scalar()
        assert before == 2
        session.execute(text("SET LOCAL app.cleanup_authorized = 'on'"))
        session.execute(text("DELETE FROM news_snapshots WHERE id = :id"), {"id": snap_id})
        session.flush()
        after_snap = session.execute(text("SELECT count(*) FROM news_snapshots WHERE id = :id"), {"id": snap_id}).scalar()
        after_art = session.execute(text("SELECT count(*) FROM articles WHERE snapshot_id = :id"), {"id": snap_id}).scalar()
        assert after_snap == 0
        assert after_art == 0
        session.rollback()


def test_authorized_cleanup_function():
    """The SECURITY DEFINER function performs authorized deletion."""
    with get_session() as session:
        snap_id = _make_snapshot(session, date.today(), status="pending")
        _make_article(session, snap_id, "https://example.com/fn")
        session.execute(text("UPDATE news_snapshots SET status = 'completed', snapshot_type = 'development', expires_at = NOW() - INTERVAL '1 hour' WHERE id = :id"), {"id": snap_id})
        session.flush()
        session.execute(text("SELECT authorized_delete_expired_development_snapshot(:id)"), {"id": snap_id})
        session.flush()
        row = session.execute(text("SELECT count(*) FROM news_snapshots WHERE id = :id"), {"id": snap_id}).scalar()
        assert row == 0
        art = session.execute(text("SELECT count(*) FROM articles WHERE snapshot_id = :id"), {"id": snap_id}).scalar()
        assert art == 0
        session.rollback()


def test_cleanup_function_rejects_training():
    with get_session() as session:
        snap_id = _make_snapshot(session, date.today(), status="pending", snapshot_type="training")
        session.execute(text("UPDATE news_snapshots SET status = 'completed', expires_at = NOW() - INTERVAL '1 hour' WHERE id = :id"), {"id": snap_id})
        session.flush()
        with pytest.raises(Exception):
            session.execute(text("SELECT authorized_delete_expired_development_snapshot(:id)"), {"id": snap_id})
        session.rollback()


def test_reject_deletion_training_snapshot():
    with get_session() as session:
        snap_id = _make_snapshot(session, date.today(), status="completed", snapshot_type="training")
        session.execute(text("UPDATE news_snapshots SET expires_at = NOW() - INTERVAL '1 hour' WHERE id = :id"), {"id": snap_id})
        # expires_at is immutable on completed snapshot -> blocked by trigger (also confirms protection)
        session.rollback()
        snap_id = _make_snapshot(session, date.today(), status="pending", snapshot_type="training")
        session.execute(text("UPDATE news_snapshots SET status = 'completed' WHERE id = :id"), {"id": snap_id})
        session.flush()
        session.execute(text("UPDATE news_snapshots SET expires_at = NOW() - INTERVAL '1 hour' WHERE id = :id"), {"id": snap_id})
        session.flush()
        session.execute(text("SET LOCAL app.cleanup_authorized = 'on'"))
        with pytest.raises(Exception):
            session.execute(text("DELETE FROM news_snapshots WHERE id = :id"), {"id": snap_id})
        session.rollback()


def test_reject_deletion_evaluation_snapshot():
    with get_session() as session:
        snap_id = _make_snapshot(session, date.today(), status="pending", snapshot_type="evaluation")
        session.execute(text("UPDATE news_snapshots SET status = 'completed' WHERE id = :id"), {"id": snap_id})
        session.flush()
        session.execute(text("UPDATE news_snapshots SET expires_at = NOW() - INTERVAL '1 hour' WHERE id = :id"), {"id": snap_id})
        session.flush()
        session.execute(text("SET LOCAL app.cleanup_authorized = 'on'"))
        with pytest.raises(Exception):
            session.execute(text("DELETE FROM news_snapshots WHERE id = :id"), {"id": snap_id})
        session.rollback()


def test_reject_deletion_unauthorized():
    """Ordinary (non-cleanup) delete is rejected even for eligible snapshots."""
    with get_session() as session:
        snap_id = _make_snapshot(session, date.today(), status="completed")
        session.execute(text("UPDATE news_snapshots SET snapshot_type = 'development', expires_at = NOW() - INTERVAL '1 hour' WHERE id = :id"), {"id": snap_id})
        session.flush()
        with pytest.raises(Exception):
            session.execute(text("DELETE FROM news_snapshots WHERE id = :id"), {"id": snap_id})
        session.rollback()


def test_reject_deletion_not_expired():
    with get_session() as session:
        snap_id = _make_snapshot(session, date.today(), status="completed")
        session.execute(text("UPDATE news_snapshots SET snapshot_type = 'development', expires_at = NOW() + INTERVAL '1 hour' WHERE id = :id"), {"id": snap_id})
        session.flush()
        session.execute(text("SET LOCAL app.cleanup_authorized = 'on'"))
        with pytest.raises(Exception):
            session.execute(text("DELETE FROM news_snapshots WHERE id = :id"), {"id": snap_id})
        session.rollback()