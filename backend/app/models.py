"""SQLAlchemy ORM models for DuelForces."""

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, LargeBinary, String
from sqlalchemy.orm import relationship

from app.database import Base, utcnow


class User(Base):
    """Registered IIIT Allahabad student account."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    username = Column(String(32), unique=True, index=True, nullable=False)
    full_name = Column(String(100), nullable=False)
    password_hash = Column(String(255), nullable=False)

    branch = Column(String(32), nullable=True)
    admission_year = Column(Integer, nullable=True)
    bio = Column(String(500), default="", nullable=False)

    is_verified = Column(Boolean, default=False, nullable=False)
    is_banned = Column(Boolean, default=False, nullable=False)

    # Profile picture uploaded by user (resized to JPEG/PNG/WebP bytes, max 1 MB upload).
    avatar_bytes = Column(LargeBinary, nullable=True)
    avatar_mime = Column(String(64), nullable=True)

    last_seen_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class OtpCode(Base):
    """Hashed 6-digit OTP codes for account verification and password resets."""

    __tablename__ = "otp_codes"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), index=True, nullable=False)
    purpose = Column(String(32), nullable=False)  # "register" or "reset_password"
    code_hash = Column(String(255), nullable=False)
    attempts = Column(Integer, default=0, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class RateLimitEvent(Base):
    """Simple DB-backed sliding-window rate limit log (works across SQLite & Postgres)."""

    __tablename__ = "rate_limit_events"

    id = Column(Integer, primary_key=True, index=True)
    action = Column(String(64), index=True, nullable=False)
    key = Column(String(255), index=True, nullable=False)
    created_at = Column(DateTime, default=utcnow, index=True, nullable=False)


class UserReport(Base):
    """User-submitted report against another student (e.g., suspected cheating)."""

    __tablename__ = "user_reports"

    id = Column(Integer, primary_key=True, index=True)
    reporter_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    reported_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    reason = Column(String(500), nullable=False)
    status = Column(String(32), default="open", nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    reporter = relationship("User", foreign_keys=[reporter_id])
    reported_user = relationship("User", foreign_keys=[reported_user_id])
