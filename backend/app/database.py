"""Database engine, session factory, and UTC timestamp helper."""

from datetime import datetime, timezone
from typing import Generator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from app.config import settings


def utcnow() -> datetime:
    """Return current UTC time as a naive datetime.

    Why naive UTC: SQLite strips timezone info on read while PostgreSQL keeps it.
    Storing naive UTC everywhere avoids TypeError when comparing datetimes across DBs.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


def build_engine(database_url: str) -> Engine:
    """Build a SQLAlchemy engine tuned for local SQLite or free-tier Neon PostgreSQL."""
    if database_url.startswith("sqlite"):
        # SQLite needs check_same_thread=False because FastAPI handles sync routes on a threadpool.
        return create_engine(
            database_url,
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
        )

    # PostgreSQL (Neon free tier): keep a small connection pool and recycle connections before
    # Neon suspends idle computes, while pool_pre_ping recovers seamlessly from scaled-to-zero drops.
    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_recycle=300,
    )


engine = build_engine(settings.database_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a DB session and closes it after the request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
