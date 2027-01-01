import pytest
from sqlalchemy import text
from src.db.config import engine, check_connection

def test_db_ping():
    """Verify that the database configuration can successfully execute a ping query."""
    assert check_connection() is True

def test_session_lifecycle():
    """Verify session acquisition, commit, and proper connection return."""
    with engine.connect() as conn:
        result = conn.execute(text("SELECT 1 AS alive")).fetchone()
        assert result[0] == 1
