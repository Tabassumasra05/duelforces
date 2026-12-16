"""Tests for PostgreSQL URL normalization, Neon pooling, and production safety checks."""

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings, normalize_database_url
from app.database import build_engine
from app.main import create_app


def test_normalize_database_url_converts_neon_and_keeps_sqlite():
    neon_url = "postgresql://user:pass@ep-cool-123.us-east-2.aws.neon.tech/neondb?sslmode=require"
    assert (
        normalize_database_url(neon_url)
        == "postgresql+psycopg://user:pass@ep-cool-123.us-east-2.aws.neon.tech/neondb?sslmode=require"
    )

    heroku_url = "postgres://user:pass@host:5432/dbname?sslmode=require"
    assert (
        normalize_database_url(heroku_url)
        == "postgresql+psycopg://user:pass@host:5432/dbname?sslmode=require"
    )

    already = "postgresql+psycopg://user:pass@host/db?sslmode=require"
    assert normalize_database_url(already) == already

    sqlite_url = "sqlite:///./duelforces.db"
    assert normalize_database_url(sqlite_url) == sqlite_url


def test_build_engine_configures_small_pool_for_postgres_and_keeps_sqlite_working():
    sqlite_engine = build_engine("sqlite:///./duelforces_check.db")
    assert sqlite_engine.url.drivername == "sqlite"
    assert sqlite_engine.pool._pre_ping is True
    sqlite_engine.dispose()

    pg_engine = build_engine(
        normalize_database_url("postgresql://user:pass@ep-test.neon.tech/neondb?sslmode=require")
    )
    assert pg_engine.url.drivername == "postgresql+psycopg"
    assert pg_engine.pool._pre_ping is True
    assert pg_engine.pool.size() == 5
    assert pg_engine.pool._max_overflow == 5
    pg_engine.dispose()


def test_production_safety_requirements_and_mock_removal(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("JWT_SECRET", "a" * 32)
    monkeypatch.setenv("FRONTEND_ORIGIN", "https://duelforces.vercel.app/")
    monkeypatch.setenv("MOCK_MODE", "true")
    monkeypatch.setenv("COOKIE_SECURE", "false")

    prod_settings = get_settings()
    assert prod_settings.is_production is True
    assert prod_settings.mock_mode is False
    assert prod_settings.cookie_secure is True
    assert prod_settings.frontend_origin == "https://duelforces.vercel.app"

    prod_app = create_app(prod_settings, init_db=False)
    route_paths = {getattr(r, "path", "") for r in prod_app.routes}
    assert "/api/dev/mock/state" not in route_paths

    with TestClient(prod_app) as c:
        health = c.get("/api/health")
        assert health.status_code == 200
        assert health.json() == {
            "status": "ok",
            "environment": "production",
            "mock_mode": False,
        }
        mock_res = c.get("/api/dev/mock/state")
        assert mock_res.status_code == 404


def test_production_refuses_missing_jwt_secret_or_frontend_origin(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("JWT_SECRET", "short-secret")
    monkeypatch.setenv("FRONTEND_ORIGIN", "https://duelforces.vercel.app")
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        get_settings()

    monkeypatch.setenv("JWT_SECRET", "b" * 32)
    monkeypatch.setenv("FRONTEND_ORIGIN", "")
    with pytest.raises(RuntimeError, match="FRONTEND_ORIGIN"):
        get_settings()


def test_password_reset_link_uses_frontend_origin(client, db_session, monkeypatch, captured_reset_links):
    from app.config import settings

    r = client.post(
        "/api/auth/register",
        json={
            "username": "resetcheck",
            "email": "resetcheck@example.com",
            "password": "Password1",
            "confirm_password": "Password1",
        },
    )
    assert r.status_code == 201

    monkeypatch.setattr(settings, "frontend_origin", "https://duelforces.vercel.app")
    res = client.post("/api/auth/forgot-password", json={"email": "resetcheck@example.com"})
    assert res.status_code == 200
    assert len(captured_reset_links) == 1
    assert captured_reset_links[0]["link"].startswith("https://duelforces.vercel.app/reset-password?token=")
