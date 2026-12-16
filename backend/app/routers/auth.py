"""Authentication routes: open signup (no OTP), username/email login with remember-me, reset link."""

import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db, utcnow
from app.dependencies import get_current_user, is_admin_user
from app.email_service import send_password_reset_email
from app.models import PasswordResetToken, User
from app.schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    MeUserOut,
    RegisterRequest,
    ResetPasswordRequest,
)
from app.security import (
    clear_auth_cookie,
    clear_rate_limit_events,
    count_recent_events,
    create_access_token,
    hash_reset_token,
    hash_secret,
    record_rate_limit_event,
    set_auth_cookie,
    validate_email,
    validate_password_strength,
    validate_username,
    verify_secret,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

SIGNUP_MAX_PER_IP_HOUR = 5
SIGNUP_WINDOW_SECONDS = 3600
LOGIN_MAX_FAILS = 5
LOGIN_WINDOW_SECONDS = 15 * 60
RESET_TOKEN_EXPIRY_MINUTES = 30
RESET_REQUEST_COOLDOWN_SECONDS = 60


def _client_ip(request: Request) -> str:
    """Extract caller IP cleanly (honoring first X-Forwarded-For entry behind proxies)."""
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _user_to_me_out(user: User) -> MeUserOut:
    """Convert a User ORM instance to MeUserOut without exposing password_hash."""
    return MeUserOut(
        id=user.id,
        email=user.email,
        username=user.username,
        full_name=user.full_name,
        institute=user.institute,
        country=user.country,
        bio=user.bio,
        cf_handle=user.cf_handle,
        lc_username=user.lc_username,
        duel_rating=user.duel_rating,
        duels_played=user.duels_played,
        duel_wins=user.duel_wins,
        duel_losses=user.duel_losses,
        duel_draws=user.duel_draws,
        current_streak=user.current_streak,
        best_streak=user.best_streak,
        is_banned=user.is_banned,
        is_admin=is_admin_user(user),
        has_avatar=user.avatar_bytes is not None,
        last_seen_at=user.last_seen_at,
        created_at=user.created_at,
    )


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict:
    """Register an active account immediately (no OTP) and log the user in via httpOnly cookie."""
    ip = _client_ip(request)
    if count_recent_events(db, "signup_ip", ip, SIGNUP_WINDOW_SECONDS) >= SIGNUP_MAX_PER_IP_HOUR:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many signups from this IP address. Please try again later.",
        )

    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Passwords do not match.")

    try:
        email = validate_email(payload.email)
        username = validate_username(payload.username)
        validate_password_strength(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")
    if db.query(User).filter(User.username == username).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This username is already taken.")

    institute = payload.institute.strip() if payload.institute and payload.institute.strip() else None
    country = payload.country.strip() if payload.country and payload.country.strip() else None
    display_name = payload.full_name.strip() if payload.full_name and payload.full_name.strip() else username

    user = User(
        email=email,
        username=username,
        full_name=display_name,
        password_hash=hash_secret(payload.password),
        institute=institute,
        country=country,
        is_verified=True,
        last_seen_at=utcnow(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    record_rate_limit_event(db, "signup_ip", ip)

    token = create_access_token(user.id, remember_me=False)
    set_auth_cookie(response, token, remember_me=False)
    return {"message": "Account created successfully.", "user": _user_to_me_out(user)}


@router.post("/login")
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)) -> dict:
    """Log in using username OR email + password, with optional 30-day Remember Me cookie."""
    ident = payload.identifier.strip().lower()

    if count_recent_events(db, "login_fail", ident, LOGIN_WINDOW_SECONDS) >= LOGIN_MAX_FAILS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Please wait 15 minutes before trying again.",
        )

    user = (
        db.query(User)
        .filter(or_(User.email == ident, User.username == ident))
        .first()
    )
    if not user or not verify_secret(payload.password, user.password_hash):
        record_rate_limit_event(db, "login_fail", ident)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username/email or password.")

    if user.is_banned:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been banned by an administrator.",
        )

    clear_rate_limit_events(db, "login_fail", ident)
    clear_rate_limit_events(db, "login_fail", user.email)
    clear_rate_limit_events(db, "login_fail", user.username)
    user.last_seen_at = utcnow()
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, remember_me=payload.remember_me)
    set_auth_cookie(response, token, remember_me=payload.remember_me)
    return {"message": "Logged in successfully.", "user": _user_to_me_out(user)}


@router.post("/logout")
def logout(response: Response) -> dict:
    """Clear the httpOnly authentication cookie."""
    clear_auth_cookie(response)
    return {"message": "Logged out successfully."}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)) -> dict:
    """Generate a one-time hashed password reset link (30m expiry) and send via email/dev logs."""
    try:
        email = validate_email(payload.email)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    if count_recent_events(db, "reset_send", email, RESET_REQUEST_COOLDOWN_SECONDS) >= 1:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Please wait 60 seconds before requesting another reset link.",
        )
    record_rate_limit_event(db, "reset_send", email)

    user = db.query(User).filter(User.email == email).first()
    if user and not user.is_banned:
        # Invalidate previous unused reset tokens for this user.
        db.query(PasswordResetToken).filter(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used == False,  # noqa: E712
        ).update({"used": True})

        raw_token = secrets.token_urlsafe(32)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_reset_token(raw_token),
                expires_at=utcnow() + timedelta(minutes=RESET_TOKEN_EXPIRY_MINUTES),
            )
        )
        db.commit()

        reset_link = f"{settings.frontend_origin}/reset-password?token={raw_token}"
        send_password_reset_email(email, reset_link)

    return {"message": "If an account exists for that email, a password reset link has been sent (valid for 30 minutes)."}


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)) -> dict:
    """Verify a one-time reset token and update the user's password."""
    if payload.new_password != payload.confirm_password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Passwords do not match.")

    try:
        validate_password_strength(payload.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    token_hash = hash_reset_token(payload.token.strip())
    token_row = db.query(PasswordResetToken).filter(PasswordResetToken.token_hash == token_hash).first()

    if not token_row or token_row.used:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or already-used reset link.")

    if utcnow() > token_row.expires_at:
        token_row.used = True
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password reset link has expired.")

    user = db.query(User).filter(User.id == token_row.user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")

    user.password_hash = hash_secret(payload.new_password)
    token_row.used = True
    db.commit()

    clear_rate_limit_events(db, "login_fail", user.email)
    clear_rate_limit_events(db, "login_fail", user.username)
    return {"message": "Password updated successfully. You can now log in."}


@router.get("/me", response_model=MeUserOut)
def get_me(user: User = Depends(get_current_user)) -> MeUserOut:
    """Return the currently authenticated user's profile."""
    return _user_to_me_out(user)
