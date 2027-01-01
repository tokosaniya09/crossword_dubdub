"""
Phase C migration tests.

Run against a dedicated PostgreSQL test database:

    export TEST_DATABASE_URL='postgresql+psycopg://user:pass@host/testdb'
    pytest tests/test_migrations.py -v

Guards:
- Requires TEST_DATABASE_URL (no fallback to DATABASE_URL).
- Rejects databases named 'prod' and blocks ALLOW_PRODUCTION_DB.
- Never runs against production without explicit opt-in.
"""

import os
from typing import Optional

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from src.db.config import Base, reset_config
from src.db import models  # noqa: F401


def _test_db_url() -> Optional[str]:
    return os.getenv("TEST_DATABASE_URL")


def _require_test_db() -> str:
    url = _test_db_url()
    if not url:
        pytest.skip("Requires TEST_DATABASE_URL (no fallback to DATABASE_URL)")
    if os.getenv("ALLOW_PRODUCTION_DB") == "1":
        pytest.fail("Refusing to run: ALLOW_PRODUCTION_DB is not permitted")
    url_obj = make_url(url)
    if "prod" in (url_obj.host or "").lower() or "prod" in (url_obj.database or "").lower():
        pytest.skip("Refusing to run: test database looks like production")
    return url


@pytest.fixture(scope="module")
def alembic_cfg():
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", _require_test_db())
    return cfg


def test_upgrade_creates_all_tables(alembic_cfg):
    command.upgrade(alembic_cfg, "head")
    engine = create_engine(_require_test_db(), future=True)
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    assert {"experiment_runs", "news_snapshots", "articles", "puzzle_runs", "cleanup_logs"} <= tables
    engine.dispose()


def test_columns_exist(alembic_cfg):
    command.upgrade(alembic_cfg, "head")
    engine = create_engine(_require_test_db(), future=True)
    insp = inspect(engine)
    for table, expected in {
        "experiment_runs": {"id", "experiment_name", "status", "created_at", "completed_at", "metadata_json"},
        "news_snapshots": {"id", "puzzle_date", "snapshot_type", "status", "experiment_id", "round_number",
                           "created_at", "expires_at", "ingestion_metadata"},
        "articles": {"id", "snapshot_id", "title", "canonical_url", "source_name", "publication_datetime",
                     "publication_timezone", "topic", "extracted_content", "content_hash",
                     "extraction_status", "created_at"},
        "puzzle_runs": {"id", "snapshot_id", "experiment_id", "puzzle_id", "status", "creator_version",
                        "puzzle_config", "grid_data", "evaluation_results", "started_at", "completed_at", "created_at"},
        "cleanup_logs": {"id", "started_at", "executed_at", "completed_at", "execution_duration_ms",
                         "is_dry_run", "status", "deleted_snapshots_count", "deleted_articles_count",
                         "error_message", "execution_metadata"},
    }.items():
        cols = {c["name"] for c in insp.get_columns(table)}
        missing = expected - cols
        assert not missing, f"{table} missing columns: {missing}"
    engine.dispose()


def test_foreign_keys_and_cascades(alembic_cfg):
    command.upgrade(alembic_cfg, "head")
    engine = create_engine(_require_test_db(), future=True)
    insp = inspect(engine)

    def fk_map(table):
        fks = insp.get_foreign_keys(table)
        return {(f["constrained_table"], f["options"].get("ondelete")) for f in fks}

    assert ("news_snapshots", "SET NULL") in fk_map("news_snapshots")
    assert ("experiment_runs", "SET NULL") in fk_map("puzzle_runs")
    assert ("news_snapshots", "CASCADE") in fk_map("articles")
    assert ("news_snapshots", "RESTRICT") in fk_map("puzzle_runs")
    engine.dispose()


def test_unique_and_check_constraints(alembic_cfg):
    command.upgrade(alembic_cfg, "head")
    engine = create_engine(_require_test_db(), future=True)
    insp = inspect(engine)
    uqs = [tuple(u["column_names"]) for u in insp.get_unique_constraints("articles")]
    assert ("snapshot_id", "canonical_url") in uqs
    checks = {c["name"] for c in insp.get_check_constraints("articles")}
    assert "ck_article_topic" in checks
    checks2 = {c["name"] for c in insp.get_check_constraints("experiment_runs")}
    assert "ck_experiment_status" in checks2
    engine.dispose()


def test_indexes_created(alembic_cfg):
    command.upgrade(alembic_cfg, "head")
    engine = create_engine(_require_test_db(), future=True)
    insp = inspect(engine)
    idx = {i["name"] for i in insp.get_indexes("news_snapshots")}
    assert "ix_news_snapshots_puzzle_date" in idx
    idx2 = {i["name"] for i in insp.get_indexes("articles")}
    assert "ix_articles_snapshot_id" in idx2
    idx3 = {i["name"] for i in insp.get_indexes("puzzle_runs")}
    assert "ix_puzzle_runs_snapshot_id" in idx3
    engine.dispose()


def test_downgrade_and_reupgrade(alembic_cfg):
    command.upgrade(alembic_cfg, "head")
    command.downgrade(alembic_cfg, "-1")
    engine = create_engine(_require_test_db(), future=True)
    insp = inspect(engine)
    assert "experiment_runs" not in insp.get_table_names()
    assert "articles" not in insp.get_table_names()
    engine.dispose()
    # Re-upgrade works and creates tables again
    command.upgrade(alembic_cfg, "head")
    engine2 = create_engine(_require_test_db(), future=True)
    insp2 = inspect(engine2)
    assert "experiment_runs" in insp2.get_table_names()
    engine2.dispose()


def test_idempotent_upgrade(alembic_cfg):
    command.upgrade(alembic_cfg, "head")
    command.upgrade(alembic_cfg, "head")  # should not error
    engine = create_engine(_require_test_db(), future=True)
    insp = inspect(engine)
    assert "experiment_runs" in insp.get_table_names()
    engine.dispose()


def test_alembic_uses_explicit_url_over_database_url(monkeypatch):
    """Regression: Alembic must honor sqlalchemy.url even if DATABASE_URL points elsewhere."""
    import sys
    import types
    import importlib.util

    test_url = "postgresql+psycopg://user:pass@localhost:5432/testdb"
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://postgres:postgres@prod.example.com/prod",
    )

    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", test_url)

    # Stub dependencies BEFORE loading the module, so module-level imports
    # don't try to resolve DATABASE_URL or connect to a real DB.
    sys.modules.setdefault("src", types.ModuleType("src"))
    sys.modules.setdefault("src.db", types.ModuleType("src.db"))
    sys.modules.setdefault("src.db.config", types.SimpleNamespace(
        Base=types.SimpleNamespace(metadata={}),
        get_database_url=lambda: "postgresql+psycopg://should/not/be/used",
    ))
    sys.modules.setdefault("src.db.models", types.ModuleType("src.db.models"))

    # Stub alembic.context before loading env.py. Offline mode avoids any
    # connection attempt; _resolve_url() is exercised directly afterward.
    import alembic

    class _Ctx:
        config = cfg
        is_offline_mode = staticmethod(lambda: True)
        def configure(self, **kwargs):
            pass
        def begin_transaction(self):
            return self
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return None
        def run_migrations(self):
            pass

    alembic.context = _Ctx()

    # Load alembic/env.py the same way Alembic does
    spec = importlib.util.spec_from_file_location("_alembic_env_under_test", "alembic/env.py")
    env_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(env_mod)

    resolved = env_mod._resolve_url()
    assert resolved == test_url, f"expected {test_url!r}, got {resolved!r}"
    assert resolved != os.environ["DATABASE_URL"]
    assert "prod.example.com" not in resolved
