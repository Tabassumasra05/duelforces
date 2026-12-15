"""Pydantic request and response schemas for Phase 1 API endpoints."""

from datetime import datetime
from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    username: str = Field(..., min_length=3, max_length=24)
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=1, max_length=256)
    branch: str | None = Field(default=None, max_length=32)
    admission_year: int | None = Field(default=None, ge=2000, le=2100)


class VerifyOtpRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    otp: str = Field(..., min_length=6, max_length=6)


class ResendOtpRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    purpose: str = Field(default="register")  # "register" or "reset_password"


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=1, max_length=72)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)


class ResetPasswordRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    otp: str = Field(..., min_length=6, max_length=6)
    new_password: str = Field(..., min_length=1, max_length=256)


class ProfileUpdateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    username: str = Field(..., min_length=3, max_length=24)
    branch: str | None = Field(default=None, max_length=32)
    admission_year: int | None = Field(default=None, ge=2000, le=2100)
    bio: str = Field(default="", max_length=500)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=72)
    new_password: str = Field(..., min_length=1, max_length=256)


class DeleteAccountRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=72)


class ReportUserRequest(BaseModel):
    reason: str = Field(..., min_length=5, max_length=500)


class CfVerifyStartRequest(BaseModel):
    handle: str = Field(..., min_length=1, max_length=64)


class LcVerifyStartRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)


class CreateDuelRequest(BaseModel):
    opponent_username: str | None = None
    is_open: bool = False
    platform: str = "codeforces"  # codeforces, leetcode, mix
    problem_count: int = 1
    cf_count: int = 0
    lc_count: int = 0
    cf_min_rating: int | None = None
    cf_max_rating: int | None = None
    cf_increasing_difficulty: bool = False
    cf_min_year: int | None = None
    lc_difficulties: list[str] = Field(default_factory=list)
    include_tags: list[str] = Field(default_factory=list)
    exclude_tags: list[str] = Field(default_factory=list)
    duration_minutes: int
    is_rated: bool = True


class RerollRequest(BaseModel):
    duel_problem_id: int


class PublicUserOut(BaseModel):
    """Public user representation — NEVER includes email or password_hash."""

    id: int
    username: str
    full_name: str
    branch: str | None = None
    admission_year: int | None = None
    academic_year: int | None = None
    bio: str
    cf_handle: str | None = None
    lc_username: str | None = None
    duel_rating: int = 1200
    duels_played: int = 0
    duel_wins: int = 0
    duel_losses: int = 0
    duel_draws: int = 0
    current_streak: int = 0
    best_streak: int = 0
    cf_avatar_url: str | None = None
    is_banned: bool
    has_avatar: bool
    last_seen_at: datetime | None = None
    created_at: datetime


class MeUserOut(PublicUserOut):
    """Logged-in user's own profile (includes their own email and admin flag)."""

    email: str
    is_admin: bool


class AdminUserOut(PublicUserOut):
    """Admin-only view of users for moderation."""

    email: str
    is_verified: bool
    is_admin: bool


class ReportOut(BaseModel):
    id: int
    reporter_username: str
    reported_username: str
    reason: str
    status: str
    created_at: datetime
