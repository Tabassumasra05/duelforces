"""Security helpers: bcrypt hashing, JWT cookies, OTP generation, and DB rate limiting."""

import re
import secrets
from datetime import timedelta

import bcrypt
import jwt
from fastapi import Response
from sqlalchemy.orm import Session

from app.config import settings
from app.database import utcnow
from app.models import RateLimitEvent


# bcrypt truncates passwords silently past 72 bytes, so we enforce <= 72 bytes explicitly.
MAX_PASSWORD_BYTES = 72
IIITA_DOMAIN = "@iiita.ac.in"

BRANCH_PREFIX_MAP = {
    "iit": "IT",
    "iib": "IT-BI",
    "iec": "ECE",
    "imb": "IT-BI",
    "ics": "CS",
    "icb": "CS-AI",
}


def validate_iiita_email(email: str) -> str:
    """Normalize email and ensure it belongs to @iiita.ac.in."""
    cleaned = email.strip().lower()
    if not cleaned.endswith(IIITA_DOMAIN) or "@" not in cleaned or cleaned.startswith("@"):
        raise ValueError("Only @iiita.ac.in email addresses are allowed.")
    local_part = cleaned.split("@", 1)[0]
    if not re.fullmatch(r"[a-z0-9._-]+", local_part):
        raise ValueError("Invalid characters in email address.")
    return cleaned


def validate_password_strength(password: str) -> None:
    """Enforce min 8 chars, at least one letter and one number, and max 72 UTF-8 bytes."""
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise ValueError("Password must be at most 72 bytes.")
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if not re.search(r"[A-Za-z]", password):
        raise ValueError("Password must contain at least one letter.")
    if not re.search(r"[0-9]", password):
        raise ValueError("Password must contain at least one number.")


def validate_username(username: str) -> str:
    """Normalize and validate unique handle format (3-24 lowercase chars)."""
    cleaned = username.strip().lower()
    if not re.fullmatch(r"[a-z0-9_]{3,24}", cleaned):
        raise ValueError("Username must be 3-24 characters using letters, numbers, or underscores.")
    return cleaned


def parse_iiita_email_info(email: str) -> tuple[str | None, int | None]:
    """Extract branch and admission year from an IIITA email prefix like iit2025063."""
    local = email.strip().lower().split("@", 1)[0]
    match = re.match(r"^([a-z]{2,4})(20\d{2})\d*$", local)
    if not match:
        return None, None
    prefix, year_str = match.group(1), match.group(2)
    branch = BRANCH_PREFIX_MAP.get(prefix)
    year = int(year_str)
    if year < 2000 or year > 2100:
        return branch, None
    return branch, year


def calculate_academic_year(admission_year: int | None) -> int | None:
    """Compute academic year (1st-4th) from admission year using India's July academic calendar."""
    if admission_year is None:
        return None
    now = utcnow()
    # New academic session starts in July (month 7).
    year_num = (now.year - admission_year + 1) if now.month >= 7 else (now.year - admission_year)
    if year_num < 1:
        return 1
    if year_num > 4:
        return 4
    return year_num


def hash_secret(plain: str) -> str:
    """Hash a password or OTP using bcrypt with an automatic random salt."""
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_secret(plain: str, hashed: str) -> bool:
    """Verify a plaintext password or OTP against its bcrypt hash."""
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def generate_otp_code() -> str:
    """Generate a cryptographically random 6-digit OTP string."""
    return f"{secrets.randbelow(1_000_000):06d}"


def create_access_token(user_id: int) -> str:
    """Create a signed JWT containing the user ID and 7-day expiry."""
    now = utcnow()
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(days=settings.jwt_expire_days),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> int | None:
    """Decode and verify a JWT, returning user_id or None if invalid/expired."""
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        return int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def set_auth_cookie(response: Response, token: str) -> None:
    """Attach the JWT in an httpOnly SameSite=Lax cookie so JS cannot steal it via XSS."""
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=settings.jwt_expire_days * 24 * 60 * 60,
        path="/",
    )


def clear_auth_cookie(response: Response) -> None:
    """Clear the auth cookie on logout or account deletion."""
    response.delete_cookie(
        key=settings.cookie_name,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )


def count_recent_events(db: Session, action: str, key: str, window_seconds: int) -> int:
    """Count how many rate-limited events happened within the sliding window."""
    cutoff = utcnow() - timedelta(seconds=window_seconds)
    return (
        db.query(RateLimitEvent)
        .filter(
            RateLimitEvent.action == action,
            RateLimitEvent.key == key,
            RateLimitEvent.created_at >= cutoff,
        )
        .count()
    )


def record_rate_limit_event(db: Session, action: str, key: str) -> None:
    """Log one rate-limit event in the database."""
    db.add(RateLimitEvent(action=action, key=key))
    db.commit()


def clear_rate_limit_events(db: Session, action: str, key: str) -> None:
    """Reset rate-limit events for a key (for example, after a successful login)."""
    db.query(RateLimitEvent).filter(
        RateLimitEvent.action == action,
        RateLimitEvent.key == key,
    ).delete()
    db.commit()
