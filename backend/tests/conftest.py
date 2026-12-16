"""Shared pytest fixtures for DuelForces backend tests."""

import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Configure test environment BEFORE importing app modules so config.py validates cleanly.
_TEST_DB_FILE = Path(tempfile.gettempdir()) / "duelforces_test.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_FILE.as_posix()}"
os.environ["JWT_SECRET"] = "test-jwt-secret-key-that-is-over-32-chars-long"
os.environ["FRONTEND_ORIGIN"] = "http://localhost:5173"
os.environ["ADMIN_EMAILS"] = "admin@iiita.ac.in"
os.environ["SMTP_HOST"] = ""
os.environ["MOCK_MODE"] = "false"

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.routers import auth as auth_router  # noqa: E402


@pytest.fixture(autouse=True)
def clean_db():
    """Recreate all tables before each test for deterministic isolation."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def db_session():
    """Provide a direct SQLAlchemy session for test setup or assertions."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def client():
    """FastAPI TestClient with cookie jar support."""
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def captured_reset_links(monkeypatch):
    """Capture password reset links sent via email_service without needing SMTP."""
    sent = []

    def fake_send(to_email: str, reset_link: str) -> None:
        sent.append({"email": to_email, "link": reset_link})

    monkeypatch.setattr(auth_router, "send_password_reset_email", fake_send)
    return sent
