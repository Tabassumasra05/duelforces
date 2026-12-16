"""Application configuration loaded from environment variables."""

import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from backend/ or repo root if present; real environment variables still win.
_BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(_BACKEND_DIR / ".env", override=False)
load_dotenv(_BACKEND_DIR.parent / ".env", override=False)


class Settings:
    """Central settings object validated at import/startup time."""

    def __init__(self) -> None:
        self.database_url: str = os.getenv("DATABASE_URL", "sqlite:///./duelforces.db").strip()

        self.jwt_secret: str = os.getenv("JWT_SECRET", "").strip()
        # Refuse to start without a strong secret so forged JWT cookies are impossible.
        if len(self.jwt_secret) < 32:
            raise RuntimeError(
                "JWT_SECRET environment variable must be set and at least 32 characters long."
            )

        self.jwt_algorithm: str = "HS256"
        self.jwt_expire_days: int = 7
        self.cookie_name: str = "df_access_token"
        self.cookie_secure: bool = os.getenv("COOKIE_SECURE", "false").lower() == "true"

        self.frontend_origin: str = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173").strip().rstrip("/")

        raw_admins = os.getenv("ADMIN_EMAILS", "")
        self.admin_emails: set[str] = {
            e.strip().lower() for e in raw_admins.split(",") if e.strip()
        }

        self.smtp_host: str = os.getenv("SMTP_HOST", "").strip()
        self.smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
        self.smtp_user: str = os.getenv("SMTP_USER", "").strip()
        self.smtp_password: str = os.getenv("SMTP_PASSWORD", "").strip()
        self.smtp_from: str = os.getenv("SMTP_FROM", "DuelForces <noreply@duelforces.dev>").strip()

        self.mock_mode: bool = os.getenv("MOCK_MODE", "false").lower() == "true"


def get_settings() -> Settings:
    """Create and validate Settings (useful for startup and tests)."""
    return Settings()


settings = get_settings()
