"""Database engine, session factory, and UTC timestamp helper."""

from datetime import datetime, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from typing import Generator

from app.config import settings


def utcnow() -> datetime:
    """Return current UTC time as a naive datetime.

    Why naive UTC: SQLite strips timezone info on read while PostgreSQL keeps it.
    Storing naive UTC everywhere avoids TypeError when comparing datetimes across DBs.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


# SQLite needs check_same_thread=False because FastAPI handles sync endpoints on a threadpool.
# PostgreSQL does not accept check_same_thread, so we branch cleanly here.
connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}

engine = create_engine(
    settings.database_url,
    connect_args=connect_args,
    # pool_pre_ping avoids stale connection errors on free hosted Postgres (e.g., Neon).
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a DB session and closes it after the request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
