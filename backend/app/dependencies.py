"""FastAPI dependencies for authentication, admin checks, and last-seen tracking."""

from datetime import timedelta

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db, utcnow
from app.models import User
from app.security import decode_access_token


def get_current_user(
    db: Session = Depends(get_db),
    df_access_token: str | None = Cookie(default=None, alias=settings.cookie_name),
) -> User:
    """Resolve the logged-in user from the httpOnly JWT cookie and update last_seen_at."""
    if not df_access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    user_id = decode_access_token(df_access_token)
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session. Please log in again.",
        )

    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not found or not verified.",
        )

    # Throttle last_seen_at writes to at most once per minute to avoid extra DB writes on polling.
    now = utcnow()
    if user.last_seen_at is None or (now - user.last_seen_at) > timedelta(minutes=1):
        user.last_seen_at = now
        db.commit()

    return user


def get_current_active_user(user: User = Depends(get_current_user)) -> User:
    """Ensure the authenticated user is not banned."""
    if user.is_banned:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been banned.",
        )
    return user


def is_admin_user(user: User) -> bool:
    """Return True if the user's email is configured in ADMIN_EMAILS."""
    return user.email.lower() in settings.admin_emails


def get_current_admin(user: User = Depends(get_current_active_user)) -> User:
    """Restrict access to configured admin emails."""
    if not is_admin_user(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required.",
        )
    return user
