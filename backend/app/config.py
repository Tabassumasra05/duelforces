"""Application configuration loaded from environment variables."""

import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from backend/ or repo root if present; real environment variables still win.
_BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(_BACKEND_DIR / ".env", override=False)
load_dotenv(_BACKEND_DIR.parent / ".env", override=False)


def normalize_database_url(raw_url: str) -> str:
    """Convert standard postgresql:// or postgres:// URLs (e.g. Neon) to SQLAlchemy psycopg v3 format."""
    cleaned = raw_url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
    return cleaned


class Settings:
    """Central settings object validated at import/startup time."""

    def __init__(self) -> None:
        self.environment: str = os.getenv("ENVIRONMENT", "development").strip().lower()
        self.is_production: bool = self.environment == "production"

        raw_db_url = os.getenv("DATABASE_URL", "sqlite:///./duelforces.db").strip()
        self.database_url: str = normalize_database_url(raw_db_url or "sqlite:///./duelforces.db")

        self.jwt_secret: str = os.getenv("JWT_SECRET", "").strip()
        # Refuse to start without a strong secret so forged JWT cookies are impossible.
        if len(self.jwt_secret) < 32:
            raise RuntimeError(
                "JWT_SECRET environment variable must be set and at least 32 characters long."
            )

        self.jwt_algorithm: str = "HS256"
        self.jwt_expire_days: int = 7
        self.cookie_name: str = "df_access_token"

        # Always require HTTPS-only cookies in production, regardless of COOKIE_SECURE env var.
        raw_cookie_secure = os.getenv("COOKIE_SECURE", "false").strip().lower() == "true"
        self.cookie_secure: bool = True if self.is_production else raw_cookie_secure

        raw_frontend_origin = os.getenv("FRONTEND_ORIGIN", "").strip().rstrip("/")
        # In production we must never fall back to localhost CORS or localhost password reset links.
        if self.is_production and not raw_frontend_origin:
            raise RuntimeError(
                "FRONTEND_ORIGIN environment variable must be set when ENVIRONMENT=production."
            )
        self.frontend_origin: str = raw_frontend_origin or "http://localhost:5173"

        raw_admins = os.getenv("ADMIN_EMAILS", "")
        self.admin_emails: set[str] = {
            e.strip().lower() for e in raw_admins.split(",") if e.strip()
        }

        self.smtp_host: str = os.getenv("SMTP_HOST", "").strip()
        self.smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
        self.smtp_user: str = os.getenv("SMTP_USER", "").strip()
        self.smtp_password: str = os.getenv("SMTP_PASSWORD", "").strip()
        self.smtp_from: str = os.getenv("SMTP_FROM", "DuelForces <noreply@duelforces.dev>").strip()

        # Mock endpoints and simulated provider data must never be active in production.
        raw_mock_mode = os.getenv("MOCK_MODE", "false").strip().lower() == "true"
        self.mock_mode: bool = False if self.is_production else raw_mock_mode


def get_settings() -> Settings:
    """Create and validate Settings (useful for startup and tests)."""
    return Settings()


settings = get_settings()
