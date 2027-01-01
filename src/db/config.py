"""
Database configuration for the crossword application.

Phase A hardening:
- No silent fallback to SQLite.
- SQLite is only allowed when explicitly configured (ENVIRONMENT=test and SQLITE_TEST_DB set).
- Connection pooling is configurable via environment variables.
- session context manager that commits/rolls back/closes properly.
- Exceptions are logged without credentials.
"""

import os
import logging
from contextlib import contextmanager
from typing import Generator, Optional

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker, Session, declarative_base

logger = logging.getLogger(__name__)
load_dotenv()


class ConfigurationError(RuntimeError):
    """Raised when required database configuration is missing or invalid."""
    pass


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        raise ConfigurationError(f"Environment variable {name} must be an integer, got {raw!r}")


def _resolve_database_url() -> str:
    """
    Resolve the database URL.
    - If ENVIRONMENT == 'test' and SQLITE_TEST_DB is set, use that SQLite URL explicitly.
    - Otherwise, require DATABASE_URL and return it.
    """
    environment = os.getenv("ENVIRONMENT", "development").strip().lower()

    sqlite_url = os.getenv("SQLITE_TEST_DB", "").strip()
    if sqlite_url:
        # Explicit SQLite opt-in. Only allowed in test environment.
        if environment != "test":
            raise ConfigurationError(
                "SQLITE_TEST_DB is set but ENVIRONMENT is not 'test'. "
                "SQLite may only be used explicitly in test mode."
            )
        logger.info("Using explicit SQLite test database.")
        return sqlite_url

    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise ConfigurationError(
            "DATABASE_URL is not set. Refusing to start without a database configuration. "
            "Set DATABASE_URL (Neon PostgreSQL) or, in test mode, SQLITE_TEST_DB."
        )
    return database_url


def _build_engine(database_url: str) -> Engine:
    """Build a SQLAlchemy engine based on configuration."""
    pool_size = _env_int("DB_POOL_SIZE", 5)
    max_overflow = _env_int("DB_MAX_OVERFLOW", 10)
    pool_timeout = _env_int("DB_POOL_TIMEOUT", 30)
    pool_recycle = _env_int("DB_POOL_RECYCLE", 1800)

    # Validate pooling configuration.
    if pool_size < 0 or pool_size > 100:
        raise ConfigurationError(f"DB_POOL_SIZE must be between 0 and 100, got {pool_size}")
    if max_overflow < 0 or max_overflow > 100:
        raise ConfigurationError(f"DB_MAX_OVERFLOW must be between 0 and 100, got {max_overflow}")
    if pool_timeout <= 0 or pool_timeout > 300:
        raise ConfigurationError(f"DB_POOL_TIMEOUT must be between 1 and 300, got {pool_timeout}")
    if pool_recycle < 0 or pool_recycle > 86400:
        raise ConfigurationError(f"DB_POOL_RECYCLE must be between 0 and 86400, got {pool_recycle}")

    kwargs = {"future": True, "pool_pre_ping": True}
    if database_url.startswith("sqlite"):
        from sqlalchemy.pool import StaticPool
        kwargs.update({"poolclass": StaticPool})
    else:
        kwargs.update({
            "pool_size": pool_size,
            "max_overflow": max_overflow,
            "pool_timeout": pool_timeout,
            "pool_recycle": pool_recycle,
        })
    return create_engine(database_url, **kwargs)


# Global configuration, resolved lazily to allow tests to monkeypatch env vars.
_DATABASE_URL: Optional[str] = None
_engine: Optional[Engine] = None

def get_database_url() -> str:
    global _DATABASE_URL
    if _DATABASE_URL is None:
        _DATABASE_URL = _resolve_database_url()
    return _DATABASE_URL

def get_engine() -> Engine:
    global _engine
    if _engine is None:
        url = get_database_url()
        _engine = _build_engine(url)
    return _engine

def reset_config():
    """Reset cached config, useful for tests."""
    global _DATABASE_URL, _engine
    if _engine is not None:
        try:
            _engine.dispose()
        except Exception:
            pass
    _DATABASE_URL = None
    _engine = None
    SessionLocal._factory = None

# Module-level aliases for convenience (resolved on first access via lazy wrappers)
DATABASE_URL = None  # placeholder
engine = None

# We provide a lazy engine proxy
class _LazyEngine:
    def __getattr__(self, name):
        return getattr(get_engine(), name)
    def __call__(self, *args, **kwargs):
        return get_engine()(*args, **kwargs)

engine = _LazyEngine()

# Lazy session factory: engine resolution is deferred until first use,
# so importing this module never fails when DATABASE_URL is unset.
class _LazySessionFactory:
    def __init__(self):
        self._factory = None

    def _ensure(self):
        if self._factory is None:
            self._factory = sessionmaker(autocommit=False, autoflush=False, bind=get_engine())
        return self._factory

    def __getattr__(self, name):
        return getattr(self._ensure(), name)

    def __call__(self, *args, **kwargs):
        return self._ensure()(*args, **kwargs)

    def __bool__(self):
        return True


SessionLocal = _LazySessionFactory()

Base = declarative_base()


def _mask_credentials(url: str) -> str:
    """Mask password in connection string for safe logging."""
    try:
        from sqlalchemy.engine.url import make_url
        url_obj = make_url(url)
        return url_obj.render_as_string(hide_password=True)
    except Exception:
        # Fallback: crude masking
        parts = url.split("@")
        if len(parts) == 2:
            return f"***@{parts[1]}"
        return "***"


def _safe_session_factory():
    # expire_on_commit=False: services return ORM objects after get_session()
    # closes the session; without this, attribute access would raise
    # DetachedInstanceError on the default expire_on_commit=True behavior.
    return sessionmaker(
        autocommit=False, autoflush=False, bind=get_engine(), expire_on_commit=False
    )

@contextmanager
def get_session() -> Generator[Session, None, None]:
    """
    Proper session context manager.
    - Commits on success.
    - Rolls back on exception.
    - Always closes the session.
    """
    session = _safe_session_factory()()
    try:
        yield session
        session.commit()
    except Exception as e:
        session.rollback()
        # Log without credentials (generic error message, no URL).
        logger.error("Database session error: %s", e)
        raise
    finally:
        session.close()


def check_connection() -> bool:
    """Verify database connectivity via a simple ping query. Does not log credentials."""
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception as e:
        logger.error("Database connection failed: %s", e)
        return False
