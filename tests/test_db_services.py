"""Phase D persistence services tests.

Requires TEST_DATABASE_URL pointing at an isolated PostgreSQL database.
Production databases are never targeted.
"""
import os
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy.engine import make_url

from src.db.config import get_session, reset_config
from src.db.models import Article, NewsSnapshot, PuzzleRun, ExperimentRun, CleanupLog
from src.db.services import (
    experiment_service as exp_svc,
    snapshot_service as snap_svc,
    article_service as art_svc,
    puzzle_service as puzz_svc,
    cleanup_service as clean_svc,
)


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


# ---- Experiments ----
def test_experiment_create_retrieve_status():
    exp = exp_svc.create_experiment("test-experiment")
    assert exp.id is not None
    fetched = exp_svc.get_experiment(exp.id)
    assert fetched is not None
    assert fetched.experiment_name == "test-experiment"
    assert fetched.status == "pending"
    updated = exp_svc.update_status(exp.id, "running")
    assert updated.status == "running"
    completed = exp_svc.mark_completed(exp.id)
    assert completed.status == "completed"
    assert completed.completed_at is not None


def test_experiment_list():
    exp_svc.create_experiment("listed-1")
    exp_svc.create_experiment("listed-2")
    items = exp_svc.list_experiments(limit=10)
    assert len(items) >= 2


# ---- Snapshots ----
def test_snapshot_create_retrieve_isolation():
    snap = snap_svc.create_snapshot(date.today(), "development")
    assert snap.id is not None
    assert snap.status == "pending"
    fetched = snap_svc.get_snapshot(snap.id)
    assert fetched.id == snap.id
    # completed snapshots only
    completed = snap_svc.list_completed_snapshots()
    assert all(s.status == "completed" for s in completed)


def test_snapshot_mark_completed_requires_articles():
    snap = snap_svc.create_snapshot(date.today(), "development")
    with pytest.raises(ValueError):
        snap_svc.mark_snapshot_completed(snap.id, expected_articles=1)


def test_snapshot_mark_completed_success():
    snap = snap_svc.create_snapshot(date.today(), "training")
    art_svc.insert_article(snap.id, title="t", canonical_url="https://example.com/x", topic="sports")
    result = snap_svc.mark_snapshot_completed(snap.id)
    assert result.status == "completed"
    # immutability
    with pytest.raises(Exception):
        art_svc.insert_article(snap.id, title="t2", canonical_url="https://example.com/y", topic="sports")


def test_snapshot_mark_failed():
    snap = snap_svc.create_snapshot(date.today(), "evaluation")
    failed = snap_svc.mark_snapshot_failed(snap.id)
    assert failed.status == "failed"


# ---- Articles ----
def test_article_insert_and_list():
    snap = snap_svc.create_snapshot(date.today(), "development")
    art = art_svc.insert_article(snap.id, title="Title", canonical_url="https://example.com/a", topic="sports")
    assert art.id is not None
    items = art_svc.list_articles(snap.id)
    assert len(items) == 1
    assert items[0].topic == "sports"


def test_article_bulk_insert():
    snap = snap_svc.create_snapshot(date.today(), "development")
    items = art_svc.insert_articles_bulk(snap.id, [
        {"title": "a", "canonical_url": "https://example.com/b1", "topic": "sports"},
        {"title": "b", "canonical_url": "https://example.com/b2", "topic": "entertainment"},
    ])
    assert len(items) == 2


def test_article_duplicate_canonical_url_rejected():
    snap = snap_svc.create_snapshot(date.today(), "development")
    art_svc.insert_article(snap.id, title="t1", canonical_url="https://example.com/dup", topic="sports")
    with pytest.raises(Exception):
        art_svc.insert_article(snap.id, title="t2", canonical_url="https://example.com/dup", topic="sports")


def test_article_duplicate_canonical_url_across_snapshots_allowed():
    snap1 = snap_svc.create_snapshot(date.today(), "development")
    snap2 = snap_svc.create_snapshot(date.today(), "development")
    art_svc.insert_article(snap1.id, title="t", canonical_url="https://example.com/cross", topic="sports")
    art2 = art_svc.insert_article(snap2.id, title="t", canonical_url="https://example.com/cross", topic="sports")
    assert art2 is not None


def test_article_topic_filtering():
    snap = snap_svc.create_snapshot(date.today(), "development")
    art_svc.insert_article(snap.id, title="s", canonical_url="https://example.com/s", topic="sports")
    art_svc.insert_article(snap.id, title="e", canonical_url="https://example.com/e", topic="entertainment")
    sports = art_svc.list_articles_by_topic(snap.id, "sports")
    assert len(sports) == 1
    assert sports[0].topic == "sports"


def test_article_canonical_url_helpers():
    snap = snap_svc.create_snapshot(date.today(), "development")
    art_svc.insert_article(snap.id, title="t", canonical_url="https://example.com/helper", topic="sports")
    assert art_svc.article_canonical_url_exists(snap.id, "https://example.com/helper")
    found = art_svc.get_article_by_canonical_url(snap.id, "https://example.com/helper")
    assert found is not None


def test_article_insert_or_duplicate_returns_existing():
    snap = snap_svc.create_snapshot(date.today(), "development")
    first = art_svc.insert_article(snap.id, title="t", canonical_url="https://example.com/idem", topic="sports")
    second = art_svc.insert_article_or_duplicate(snap.id, title="t2", canonical_url="https://example.com/idem", topic="sports")
    assert second.id == first.id


def test_article_completed_snapshot_protection():
    snap = snap_svc.create_snapshot(date.today(), "development")
    art_svc.insert_article(snap.id, title="t", canonical_url="https://example.com/p", topic="sports")
    snap_svc.mark_snapshot_completed(snap.id)
    with pytest.raises(Exception):
        art_svc.insert_article(snap.id, title="t2", canonical_url="https://example.com/p2", topic="sports")


# ---- Puzzle runs ----
def test_puzzle_run_requires_completed_snapshot():
    snap = snap_svc.create_snapshot(date.today(), "development")
    with pytest.raises(Exception):
        puzz_svc.create_puzzle_run(snap.id, "puzzle-1")


def test_puzzle_run_create_against_completed_snapshot():
    snap = snap_svc.create_snapshot(date.today(), "development")
    art_svc.insert_article(snap.id, title="t", canonical_url="https://example.com/pz", topic="sports")
    snap_svc.mark_snapshot_completed(snap.id)
    run = puzz_svc.create_puzzle_run(snap.id, "puzzle-2")
    assert run.id is not None
    assert run.snapshot_id == snap.id


def test_puzzle_evaluation_validation():
    snap = snap_svc.create_snapshot(date.today(), "development")
    art_svc.insert_article(snap.id, title="t", canonical_url="https://example.com/pz2", topic="sports")
    snap_svc.mark_snapshot_completed(snap.id)
    run = puzz_svc.create_puzzle_run(snap.id, "puzzle-3")
    # invalid (missing persona)
    with pytest.raises(ValueError):
        puzz_svc.save_evaluation_results(run.id, {"sports": {"solved_count": 1}})
    # valid
    results = {
        "sports": {"solved_count": 5},
        "entertainment": {"solved_count": 6},
        "current_affairs": {"solved_count": 4},
    }
    updated = puzz_svc.save_evaluation_results(run.id, results)
    assert set(updated.evaluation_results.keys()) == {"sports", "entertainment", "current_affairs"}
    # complete only after evaluations
    completed = puzz_svc.complete_puzzle_run(run.id)
    assert completed.status == "completed"


def test_puzzle_complete_requires_all_personas():
    snap = snap_svc.create_snapshot(date.today(), "development")
    art_svc.insert_article(snap.id, title="t", canonical_url="https://example.com/pz3", topic="sports")
    snap_svc.mark_snapshot_completed(snap.id)
    run = puzz_svc.create_puzzle_run(snap.id, "puzzle-4")
    with pytest.raises(ValueError):
        puzz_svc.complete_puzzle_run(run.id)


def test_puzzle_list_by_experiment():
    exp = exp_svc.create_experiment("pz-exp")
    snap = snap_svc.create_snapshot(date.today(), "development", experiment_id=exp.id)
    art_svc.insert_article(snap.id, title="t", canonical_url="https://example.com/pz4", topic="sports")
    snap_svc.mark_snapshot_completed(snap.id)
    run = puzz_svc.create_puzzle_run(snap.id, "puzzle-5", experiment_id=exp.id)
    items = puzz_svc.list_puzzle_runs_by_experiment(exp.id)
    assert any(r.id == run.id for r in items)


# ---- Cleanup logs ----
def test_cleanup_log_create_update():
    log = clean_svc.create_cleanup_log(is_dry_run=True, execution_metadata={"foo": "bar"})
    assert log.id is not None
    updated = clean_svc.update_cleanup_log(
        log.id,
        status="success",
        execution_duration_ms=123,
        deleted_snapshots_count=0,
        deleted_articles_count=0,
    )
    assert updated.status == "success"
    assert updated.execution_duration_ms == 123
    fetched = clean_svc.get_cleanup_log(log.id)
    assert fetched is not None


# ---- Transaction rollback ----
def test_transaction_rollback_on_failure():
    snap = snap_svc.create_snapshot(date.today(), "development")
    # force a failure mid-transaction via service-level path: duplicate URL in bulk
    with pytest.raises(Exception):
        art_svc.insert_articles_bulk(snap.id, [
            {"title": "a", "canonical_url": "https://example.com/rb1", "topic": "sports"},
            {"title": "b", "canonical_url": "https://example.com/rb1", "topic": "sports"},
        ])
    # first row should NOT have been committed (rollback)
    items = art_svc.list_articles(snap.id)
    assert len(items) == 0


def test_fk_violation_propagates():
    import uuid as _u
    with pytest.raises(Exception):
        puzz_svc.create_puzzle_run(_u.uuid4(), "puzzle-fk")


def test_retrieve_completed_snapshots_for_puzzle_generation():
    snap = snap_svc.create_snapshot(date.today(), "development")
    art_svc.insert_article(snap.id, title="t", canonical_url="https://example.com/cg", topic="sports")
    snap_svc.mark_snapshot_completed(snap.id)
    completed = snap_svc.list_completed_snapshots(date.today())
    assert any(s.id == snap.id for s in completed)
