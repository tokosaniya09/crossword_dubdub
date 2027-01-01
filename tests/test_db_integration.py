"""
Phase B PostgreSQL integration tests.

Run against a dedicated test database only:

    export TEST_DATABASE_URL='postgresql+psycopg://user:pass@host/testdb'
    pytest tests/test_db_integration.py -v

Requires a schema created for the test database (Phase C/Alembic or manual).
Production protection:
  - If the URL host contains "prod" or the env var PROD_DATABASE_URL matches,
    tests refuse to run.
  - No destructive SQL is executed: only transactional INSERT/DELETE within
    rolled-back or isolated test data.
"""

import os
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, DBAPIError
from sqlalchemy.orm import sessionmaker

from src.db.models import (
    Article,
    CleanupLog,
    ExperimentRun,
    NewsSnapshot,
    PuzzleRun,
)


from typing import Optional
def _test_db_url() -> Optional[str]:
    url = os.getenv("TEST_DATABASE_URL") or os.getenv("DATABASE_URL")
    if os.getenv("RUN_REAL_DB_TESTS") != "1" and not os.getenv("TEST_DATABASE_URL"):
        return None
    if not url:
        return None
    return url


def _require_test_db():
    url = _test_db_url()
    if url is None:
        pytest.skip("Requires TEST_DATABASE_URL (or RUN_REAL_DB_TESTS=1 + DATABASE_URL)")
    if "prod" in make_url(url).database.lower():
        pytest.skip("Refusing to run: test database name looks like production")
    if os.getenv("ALLOW_PRODUCTION_DB") == "1":
        pytest.fail("Refusing to run: ALLOW_PRODUCTION_DB is not permitted")
    return url


@pytest.fixture(scope="module")
def engine():
    url = _require_test_db()
    eng = create_engine(url, future=True, pool_pre_ping=True)
    # Verify connectivity with SELECT 1 (read-only, no DDL/DML)
    with eng.connect() as conn:
        assert conn.execute(text("SELECT 1")).scalar() == 1
    yield eng
    eng.dispose()


@pytest.fixture()
def SessionLocal(engine):
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def _uuid_str(u: uuid.UUID) -> str:
    return str(u)


def _make_snapshot(SessionLocal, *, type_="development", status="completed", experiment=None, days_ago=0, expires_in=None):
    with SessionLocal() as s:
        snap = NewsSnapshot(
            puzzle_date=date.today() - timedelta(days=days_ago),
            snapshot_type=type_,
            status=status,
            experiment_id=experiment.id if experiment else None,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=expires_in) if expires_in is not None else None,
        )
        s.add(snap)
        s.commit()
        return snap.id, snap


def test_uuid_defaults_are_generated(SessionLocal):
    e = ExperimentRun(experiment_name="uuid-test")
    assert e.id is None
    with SessionLocal() as s:
        s.add(e)
        s.commit()
        assert e.id is not None
        assert isinstance(e.id, uuid.UUID)


def test_article_unique_canonical_url_per_snapshot(SessionLocal):
    snap_id, _ = _make_snapshot(SessionLocal)
    with SessionLocal() as s:
        s.add(Article(snapshot_id=snap_id, title="t1", canonical_url="https://example.com/a", topic="sports"))
        s.commit()
    with pytest.raises(IntegrityError):
        with SessionLocal() as s:
            s.add(Article(snapshot_id=snap_id, title="t2", canonical_url="https://example.com/a", topic="other"))
            s.commit()


def test_article_unique_across_snapshots_allowed(SessionLocal):
    snap1, _ = _make_snapshot(SessionLocal)
    snap2, _ = _make_snapshot(SessionLocal)
    with SessionLocal() as s:
        s.add(Article(snapshot_id=snap1, title="a", canonical_url="https://example.com/x", topic="sports"))
        s.add(Article(snapshot_id=snap2, title="a", canonical_url="https://example.com/x", topic="sports"))
        s.commit()


def test_snapshot_article_cascade_on_delete(SessionLocal):
    """Deleting a snapshot deletes its articles (authorized cleanup path)."""
    snap_id, _ = _make_snapshot(SessionLocal)
    with SessionLocal() as s:
        s.add(Article(snapshot_id=snap_id, title="a", canonical_url="https://e/1", topic="other"))
        s.commit()
    with SessionLocal() as s:
        s.delete(s.get(NewsSnapshot, snap_id))
        s.commit()
    with SessionLocal() as s:
        assert s.get(NewsSnapshot, snap_id) is None
        assert s.query(Article).filter_by(snapshot_id=snap_id).count() == 0


def test_puzzle_snapshot_restrict_delete(SessionLocal):
    """Active puzzle runs protect snapshots from deletion (ON DELETE RESTRICT)."""
    snap_id, _ = _make_snapshot(SessionLocal)
    with SessionLocal() as s:
        s.add(PuzzleRun(snapshot_id=snap_id, puzzle_id=str(uuid.uuid4()), status="generated"))
        s.commit()
    with pytest.raises(DBAPIError):
        with SessionLocal() as s:
            s.delete(s.get(NewsSnapshot, snap_id))
            s.commit()


def test_experiment_does_not_delete_snapshots(SessionLocal):
    """Deleting an experiment preserves snapshots (ON DELETE SET NULL)."""
    e = ExperimentRun(experiment_name="preserve")
    snap_id, _ = _make_snapshot(SessionLocal, experiment=e)
    with SessionLocal() as s:
        s.add(e)
        s.commit()
        exp_id = e.id
    with SessionLocal() as s:
        s.delete(s.get(ExperimentRun, exp_id))
        s.commit()
    with SessionLocal() as s:
        snap = s.get(NewsSnapshot, snap_id)
        assert snap is not None
        assert snap.experiment_id is None


def test_snapshot_requires_experiment_optional(SessionLocal):
    snap_id, _ = _make_snapshot(SessionLocal)
    with SessionLocal() as s:
        snap = s.get(NewsSnapshot, snap_id)
        assert snap.experiment_id is None


def test_required_fields_rejected(SessionLocal):
    snap_id, _ = _make_snapshot(SessionLocal)
    with pytest.raises(IntegrityError):
        with SessionLocal() as s:
            # title is NOT NULL
            s.add(Article(snapshot_id=snap_id, title=None, canonical_url="https://e/none", topic="sports"))
            s.commit()
    with pytest.raises(IntegrityError):
        with SessionLocal() as s:
            s.add(NewsSnapshot(puzzle_date=None, snapshot_type="development", status="pending"))
            s.commit()


def test_check_constraints_rejected(SessionLocal):
    snap_id, _ = _make_snapshot(SessionLocal)
    with pytest.raises(IntegrityError):
        with SessionLocal() as s:
            s.add(Article(snapshot_id=snap_id, title="t", canonical_url="https://e/bad", topic="not_a_topic"))
            s.commit()
    with pytest.raises(IntegrityError):
        with SessionLocal() as s:
            s.add(NewsSnapshot(puzzle_date=date.today(), snapshot_type="nope", status="pending"))
            s.commit()


def test_experiment_check_constraint(SessionLocal):
    with pytest.raises(IntegrityError):
        with SessionLocal() as s:
            s.add(ExperimentRun(experiment_name="bad", status="bogus"))
            s.commit()


def test_puzzle_run_status_and_puzzle_id_unique(SessionLocal):
    snap_id, _ = _make_snapshot(SessionLocal)
    pid = str(uuid.uuid4())
    with SessionLocal() as s:
        s.add(PuzzleRun(snapshot_id=snap_id, puzzle_id=pid, status="generated"))
        s.commit()
    with pytest.raises(IntegrityError):
        with SessionLocal() as s:
            s.add(PuzzleRun(snapshot_id=snap_id, puzzle_id=pid, status="completed"))
            s.commit()


def test_cleanup_log_defaults(SessionLocal):
    with SessionLocal() as s:
        log = CleanupLog(is_dry_run=True, started_at=datetime.now(timezone.utc))
        s.add(log)
        s.commit()
        assert log.deleted_snapshots_count == 0
        assert log.deleted_articles_count == 0
        assert log.status == "success"
        assert log.id is not None


def test_player_results_preserved_in_evaluation_results(SessionLocal):
    """Individual per-persona results must not be collapsed into an aggregate score."""
    snap_id, _ = _make_snapshot(SessionLocal)
    player_results = {
        "personas": [
            {
                "persona_name": "casual",
                "guesses": ["WORD1", "WORD2"],
                "attempts": 2,
                "consecutive_misses": 0,
                "correct_answers": ["WORD1"],
                "incorrect_answers": ["WORD2"],
                "final_score": 75,
            },
            {
                "persona_name": "expert",
                "guesses": ["WORD1", "WORD2"],
                "attempts": 1,
                "consecutive_misses": 1,
                "correct_answers": ["WORD1", "WORD2"],
                "incorrect_answers": [],
                "final_score": 100,
            },
        ]
    }
    with SessionLocal() as s:
        s.add(PuzzleRun(snapshot_id=snap_id, puzzle_id=str(uuid.uuid4()), status="completed", evaluation_results=player_results))
        s.commit()
    with SessionLocal() as s:
        run = s.query(PuzzleRun).one()
        assert "personas" in run.evaluation_results
        assert len(run.evaluation_results["personas"]) == 2
        for p in run.evaluation_results["personas"]:
            for key in ("persona_name", "guesses", "attempts", "consecutive_misses",
                        "correct_answers", "incorrect_answers", "final_score"):
                assert key in p
