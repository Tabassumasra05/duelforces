"""Pydantic request and response schemas for DuelForces API endpoints."""

from datetime import datetime
from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=20)
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=1, max_length=256)
    confirm_password: str = Field(..., min_length=1, max_length=256)
    full_name: str | None = Field(default=None, max_length=100)
    institute: str | None = Field(default=None, max_length=120)
    country: str | None = Field(default=None, max_length=80)


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=1, max_length=255)  # username or email
    password: str = Field(..., min_length=1, max_length=256)
    remember_me: bool = False


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=10, max_length=256)
    new_password: str = Field(..., min_length=1, max_length=256)
    confirm_password: str = Field(..., min_length=1, max_length=256)


class ProfileUpdateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    username: str = Field(..., min_length=3, max_length=20)
    institute: str | None = Field(default=None, max_length=120)
    country: str | None = Field(default=None, max_length=80)
    bio: str = Field(default="", max_length=500)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=256)
    new_password: str = Field(..., min_length=1, max_length=256)


class DeleteAccountRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=256)


class ReportUserRequest(BaseModel):
    reason: str = Field(..., min_length=5, max_length=500)


class CfVerifyStartRequest(BaseModel):
    handle: str = Field(..., min_length=1, max_length=64)


class LcVerifyStartRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)


class PublicUserOut(BaseModel):
    """Public user representation — NEVER includes email or password_hash."""

    id: int
    username: str
    full_name: str
    institute: str | None = None
    country: str | None = None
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


class CreateDuelRequest(BaseModel):
    opponent_username: str | None = None
    is_open: bool = False
    platform: str = "codeforces"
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


class CreateRoomRequest(BaseModel):
    mode: str = "DUEL"  # DUEL, BATTLE, or SOLO
    max_players: int = 2
    is_public: bool = False
    invited_username: str | None = None
    platform: str = "codeforces"
    problem_count: int = 1
    cf_count: int = 0
    lc_count: int = 0
    cf_min_rating: int | None = None
    cf_max_rating: int | None = None
    cf_increasing_difficulty: bool = False
    cf_min_year: int | None = None
    lc_difficulties: list[str] = Field(default_factory=list)
    include_tags: list[str] | None = None
    exclude_tags: list[str] = Field(default_factory=list)
    duration_minutes: int | None = 30
    no_time_limit: bool = False
    is_rated: bool = True


class UpdateRoomSettingsRequest(BaseModel):
    is_public: bool = False
    max_players: int | None = None
    platform: str = "codeforces"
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
    duration_minutes: int = 30
    is_rated: bool = True


class JoinRoomRequest(BaseModel):
    code: str = Field(..., min_length=4, max_length=12)


class RoomRerollRequest(BaseModel):
    room_problem_id: int
