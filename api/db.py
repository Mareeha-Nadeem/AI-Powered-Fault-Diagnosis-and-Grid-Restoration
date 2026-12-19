"""MySQL database configuration and session management."""

import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

load_dotenv()


class Base(DeclarativeBase):
    """SQLAlchemy declarative base."""


def database_url() -> str:
    """Build a MySQL URL from required environment settings."""
    required = ("DB_HOST", "DB_USER", "DB_PASSWORD", "DB_NAME")
    missing = [key for key in required if os.getenv(key) is None]
    if missing:
        raise RuntimeError(f"Missing database settings: {', '.join(missing)}")
    from sqlalchemy.engine import URL
    return URL.create(
        "mysql+pymysql", username=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"],
        host=os.environ["DB_HOST"], port=int(os.getenv("DB_PORT", "3306")),
        database=os.environ["DB_NAME"],
    ).render_as_string(hide_password=False)


def make_session_factory():
    """Create the engine and session factory when configured."""
    engine = create_engine(database_url(), pool_pre_ping=True)
    return engine, sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


try:
    engine, SessionLocal = make_session_factory()
except RuntimeError:
    engine, SessionLocal = None, None
