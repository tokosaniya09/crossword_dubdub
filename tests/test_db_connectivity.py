"""
Phase A database connectivity and session management tests.

- Local config tests run by default and do NOT require a real database.
- Real Neon connectivity tests are skipped unless RUN_REAL_DB_TESTS=1 and DATABASE_URL points to a test database.
- Session commit/rollback/cleanup behaviors are tested using an explicit SQLite test database.
"""

import os
import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError


def test_missing_database_url_raises_configuration_error(monkeypatch):
    """Missing DATABASE_URL must raise ConfigurationError, not silently fall back."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("SQLITE_TEST_DB", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "development")

    # Import inside test so top-level import doesn't fail on missing DATABASE_URL during collection
    from src.db import config
    with pytest.raises(config.ConfigurationError):
        config._resolve_database_url()


def test_sqlite_only_allowed_in_test_environment(monkeypatch):
    """SQLITE_TEST_DB requires ENVIRONMENT=test."""
    monkeypatch.setenv("SQLITE_TEST_DB", "sqlite:///:memory:")
    monkeypatch.setenv("ENVIRONMENT", "development")

    from src.db import config
    with pytest.raises(config.ConfigurationError):
        config._resolve_database_url()


def test_session_commit_and_rollback(monkeypatch):
    """
    Use an explicit SQLite test database to verify session commit/rollback/cleanup.
    This test never touches Neon.
    """
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("SQLITE_TEST_DB", "sqlite:///:memory:")

    from src.db import config
    url = config._resolve_database_url()
    assert url.startswith("sqlite")

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    engine = create_engine(url, future=True)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    # Create a dummy table for testing
    from sqlalchemy import MetaData, Table, Column, Integer, String
    metadata = MetaData()
    t = Table("test_items", metadata, Column("id", Integer, primary_key=True), Column("name", String))
    metadata.create_all(engine)

    # Successful commit
    with SessionLocal() as session:
        session.execute(t.insert().values(name="alpha"))
        session.commit()
        result = session.execute(text("SELECT name FROM test_items")).fetchall()
        assert result == [("alpha",)]

    # Rollback on exception
    with pytest.raises(ValueError):
        with SessionLocal() as session:
            session.execute(t.insert().values(name="beta"))
            session.flush()
            raise ValueError("boom")
    # After rollback, beta should not exist
    with SessionLocal() as session:
        result = session.execute(text("SELECT name FROM test_items")).fetchall()
        assert result == [("alpha",)]

    engine.dispose()


@pytest.mark.skipif(
    os.getenv("RUN_REAL_DB_TESTS") != "1" or not os.getenv("DATABASE_URL"),
    reason="Real Neon connectivity tests require RUN_REAL_DB_TESTS=1 and DATABASE_URL",
)
def test_real_neon_connectivity_and_session():
    """Run against a dedicated Neon test database only when explicitly enabled."""
    from src.db import config
    assert config.check_connection() is True
    with config.get_session() as session:
        result = session.execute(text("SELECT 1 AS alive")).fetchone()
        assert result[0] == 1
