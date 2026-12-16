"""Security helpers: bcrypt hashing, JWT cookies, email/username validation, reset tokens, rate limiting."""

import hashlib
import re
from datetime import timedelta

import bcrypt
import jwt
from fastapi import Response
from sqlalchemy.orm import Session

from app.config import settings
from app.database import utcnow
from app.disposable_domains import DISPOSABLE_EMAIL_DOMAINS
from app.models import RateLimitEvent

# bcrypt truncates passwords silently past 72 bytes, so we enforce <= 72 bytes explicitly.
MAX_PASSWORD_BYTES = 72
EMAIL_REGEX = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$")


def validate_email(email: str) -> str:
    """Normalize email, check syntax, and block disposable email providers."""
    cleaned = email.strip().lower()
    if not EMAIL_REGEX.fullmatch(cleaned):
        raise ValueError("Please enter a valid email address.")
    domain = cleaned.split("@", 1)[1]
    if domain in DISPOSABLE_EMAIL_DOMAINS:
        raise ValueError("Disposable email addresses are not allowed.")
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
    """Normalize and validate unique handle format (3-20 lowercase chars, letters/numbers/_)."""
    cleaned = username.strip().lower()
    if not re.fullmatch(r"[a-z0-9_]{3,20}", cleaned):
        raise ValueError("Username must be 3-20 characters using letters, numbers, or underscores.")
    return cleaned


def hash_secret(plain: str) -> str:
    """Hash a password using bcrypt with an automatic random salt."""
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_secret(plain: str, hashed: str) -> bool:
    """Verify a plaintext password against its bcrypt hash."""
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def hash_reset_token(raw_token: str) -> str:
    """Hash a high-entropy 256-bit reset token with SHA-256 for indexed DB lookup."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(user_id: int, remember_me: bool = False) -> str:
    """Create a signed JWT containing user ID and expiry (30 days if remember_me, else 1 day)."""
    now = utcnow()
    days = 30 if remember_me else 1
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(days=days),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> int | None:
    """Decode and verify a JWT, returning user_id or None if invalid/expired."""
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        return int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def set_auth_cookie(response: Response, token: str, remember_me: bool = False) -> None:
    """Attach the JWT in an httpOnly SameSite=Lax cookie (30d if remember_me, else 1d)."""
    max_age_days = 30 if remember_me else 1
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=max_age_days * 24 * 60 * 60,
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
