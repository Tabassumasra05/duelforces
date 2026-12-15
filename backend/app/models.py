"""SQLAlchemy ORM models for DuelForces."""

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint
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

    # Linked competitive programming accounts (one verified handle per platform per account).
    cf_handle = Column(String(64), unique=True, index=True, nullable=True)
    lc_username = Column(String(64), unique=True, index=True, nullable=True)

    # Duel rating & record (updated after rated/unrated duels in Phase 4).
    duel_rating = Column(Integer, default=1200, nullable=False)
    duels_played = Column(Integer, default=0, nullable=False)
    duel_wins = Column(Integer, default=0, nullable=False)
    duel_losses = Column(Integer, default=0, nullable=False)
    duel_draws = Column(Integer, default=0, nullable=False)
    current_streak = Column(Integer, default=0, nullable=False)
    best_streak = Column(Integer, default=0, nullable=False)

    # Profile picture uploaded by user (resized to WebP/JPEG/PNG bytes, max 1 MB upload).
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


class HandleVerification(Base):
    """Pending ownership challenge for verifying Codeforces or LeetCode handles."""

    __tablename__ = "handle_verifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    platform = Column(String(32), nullable=False)  # "codeforces" or "leetcode"
    handle = Column(String(64), nullable=False)
    challenge_json = Column(Text, nullable=False)
    requested_at = Column(DateTime, default=utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=False)


class CodeforcesProfileCache(Base):
    """Cached Codeforces profile, rating history, and submission breakdown per student."""

    __tablename__ = "codeforces_profile_cache"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    handle = Column(String(64), index=True, nullable=False)
    rating = Column(Integer, nullable=True)
    max_rating = Column(Integer, nullable=True)
    rank = Column(String(64), nullable=True)
    max_rank = Column(String(64), nullable=True)
    avatar_url = Column(String(500), nullable=True)
    unique_solved_count = Column(Integer, default=0, nullable=False)
    rating_history_json = Column(Text, default="[]", nullable=False)
    solved_by_rating_json = Column(Text, default="{}", nullable=False)
    top_tags_json = Column(Text, default="[]", nullable=False)
    recent_accepted_json = Column(Text, default="[]", nullable=False)
    active_days_60d_json = Column(Text, default="[]", nullable=False)
    fetched_at = Column(DateTime, default=utcnow, nullable=False)


class CodeforcesProblem(Base):
    """Cached Codeforces problemset entry with contest year for freshness filtering."""

    __tablename__ = "codeforces_problems"
    __table_args__ = (UniqueConstraint("contest_id", "problem_index", name="uq_cf_problem"),)

    id = Column(Integer, primary_key=True, index=True)
    contest_id = Column(Integer, index=True, nullable=False)
    problem_index = Column(String(16), nullable=False)
    name = Column(String(255), nullable=False)
    rating = Column(Integer, nullable=True, index=True)
    tags_json = Column(Text, default="[]", nullable=False)
    contest_year = Column(Integer, nullable=True, index=True)
    cached_at = Column(DateTime, default=utcnow, nullable=False)


class CacheMeta(Base):
    """Tracks last refresh timestamp for shared global caches (CF/LC problemsets)."""

    __tablename__ = "cache_meta"

    key = Column(String(64), primary_key=True)
    updated_at = Column(DateTime, default=utcnow, nullable=False)


class LeetCodeProfileCache(Base):
    """Cached LeetCode profile stats and recent accepted submissions per student."""

    __tablename__ = "leetcode_profile_cache"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    username = Column(String(64), index=True, nullable=False)
    total_solved = Column(Integer, default=0, nullable=False)
    easy_solved = Column(Integer, default=0, nullable=False)
    medium_solved = Column(Integer, default=0, nullable=False)
    hard_solved = Column(Integer, default=0, nullable=False)
    contest_rating = Column(Float, nullable=True)
    recent_accepted_json = Column(Text, default="[]", nullable=False)
    active_days_60d_json = Column(Text, default="[]", nullable=False)
    fetched_at = Column(DateTime, default=utcnow, nullable=False)


class LeetCodeProblem(Base):
    """Cached LeetCode problem list (public problems filtered to non-paid-only during selection)."""

    __tablename__ = "leetcode_problems"

    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String(255), unique=True, index=True, nullable=False)
    title = Column(String(255), nullable=False)
    difficulty = Column(String(16), index=True, nullable=False)  # Easy, Medium, Hard
    tags_json = Column(Text, default="[]", nullable=False)
    is_paid_only = Column(Boolean, default=False, nullable=False)
    cached_at = Column(DateTime, default=utcnow, nullable=False)
