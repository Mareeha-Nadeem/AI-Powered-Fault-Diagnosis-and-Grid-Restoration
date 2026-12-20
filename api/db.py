"""MySQL database configuration and session management."""

import os
import logging

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

load_dotenv()
logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """SQLAlchemy declarative base."""


engine = None
SessionLocal = None
database_connected = False
initialization_attempted = False


def is_database_configured() -> bool:
    """A database is configured when host, user, and database name are set."""
    return all(os.getenv(key, "").strip() for key in ("DB_HOST", "DB_USER", "DB_NAME"))


def database_url():
    """Build a MySQL URL; an empty password is valid for local Laragon setups."""
    required = ("DB_HOST", "DB_USER", "DB_NAME")
    missing = [key for key in required if not os.getenv(key, "").strip()]
    if missing:
        raise RuntimeError(f"Missing database settings: {', '.join(missing)}")
    from sqlalchemy.engine import URL
    return URL.create(
        "mysql+pymysql", username=os.environ["DB_USER"], password=os.getenv("DB_PASSWORD", ""),
        host=os.environ["DB_HOST"], port=int(os.getenv("DB_PORT", "3306")),
        database=os.environ["DB_NAME"],
    )


def make_session_factory():
    """Create a MySQL engine with a bounded connection timeout."""
    db_engine = create_engine(
        database_url(), pool_pre_ping=True, connect_args={"connect_timeout": 3},
    )
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    return db_engine, factory


def initialize_database(*, retry: bool = False) -> bool:
    """Connect and create tables on demand; return False when MySQL is unavailable."""
    global engine, SessionLocal, database_connected, initialization_attempted
    if SessionLocal is not None and database_connected:
        return True
    if not is_database_configured():
        initialization_attempted = True
        database_connected = False
        return False
    if initialization_attempted and not retry:
        return False

    initialization_attempted = True
    candidate_engine = None
    try:
        candidate_engine, candidate_factory = make_session_factory()
        with candidate_engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        # Importing the model registers its table metadata; DDL runs only here.
        from . import models  # noqa: F401
        Base.metadata.create_all(candidate_engine)
        engine, SessionLocal = candidate_engine, candidate_factory
        database_connected = True
        return True
    except Exception as exc:
        if candidate_engine is not None:
            candidate_engine.dispose()
        engine, SessionLocal = None, None
        database_connected = False
        logger.warning("MySQL unavailable; continuing without database: %s", exc)
        return False


def mark_database_unavailable() -> None:
    """Disable a failed database connection while leaving the API operational."""
    global engine, SessionLocal, database_connected
    database_connected = False
    SessionLocal = None
    if engine is not None:
        engine.dispose()
    engine = None


def close_database() -> None:
    """Dispose of the active engine during application shutdown."""
    mark_database_unavailable()
