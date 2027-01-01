import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, declarative_base

load_dotenv()

# Read from DATABASE_URL
DATABASE_URL = os.getenv("DATABASE_URL")

# If no DATABASE_URL is set, default to an in-memory or fallback SQLite for safe non-destructive testing/CI
if not DATABASE_URL:
    DATABASE_URL = "sqlite:///:memory:"

# Configure engine kwargs
engine_kwargs = {"future": True}

# Only configure PostgreSQL connection pooling when using a PostgreSQL dialect
if DATABASE_URL.startswith("postgresql"):
    engine_kwargs.update({
        "pool_size": 5,
        "max_overflow": 10,
        "pool_timeout": 30,
        "pool_recycle": 1800,
    })

engine = create_engine(DATABASE_URL, **engine_kwargs)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    """Context manager for database sessions with automatic transaction management."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

def check_connection() -> bool:
    """Verify database connectivity via a simple ping query."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception as e:
        print(f"Database connection failed: {e}")
        return False
