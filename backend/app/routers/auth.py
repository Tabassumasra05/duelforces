"""Authentication routes: signup, OTP verification, login, logout, and password reset."""

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.database import get_db, utcnow
from app.dependencies import get_current_user, is_admin_user
from app.email_service import send_otp_email
from app.models import OtpCode, User
from app.schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    MeUserOut,
    RegisterRequest,
    ResendOtpRequest,
    ResetPasswordRequest,
    VerifyOtpRequest,
)
from app.security import (
    calculate_academic_year,
    clear_auth_cookie,
    clear_rate_limit_events,
    count_recent_events,
    create_access_token,
    generate_otp_code,
    hash_secret,
    parse_iiita_email_info,
    record_rate_limit_event,
    set_auth_cookie,
    validate_iiita_email,
    validate_password_strength,
    validate_username,
    verify_secret,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

OTP_EXPIRY_MINUTES = 10
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_COOLDOWN_SECONDS = 60
OTP_HOURLY_SEND_LIMIT = 10
OTP_VERIFY_FAIL_LIMIT = 10
OTP_VERIFY_WINDOW_SECONDS = 15 * 60
LOGIN_MAX_FAILS = 5
LOGIN_WINDOW_SECONDS = 15 * 60


def _user_to_me_out(user: User) -> MeUserOut:
    """Convert a User ORM instance to MeUserOut without exposing password_hash."""
    return MeUserOut(
        id=user.id,
        email=user.email,
        username=user.username,
        full_name=user.full_name,
        branch=user.branch,
        admission_year=user.admission_year,
        academic_year=calculate_academic_year(user.admission_year),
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


def _issue_otp(db: Session, email: str, purpose: str) -> None:
    """Enforce resend cooldown & hourly cap, invalidate old OTPs, store new hashed OTP, and send it."""
    cooldown_key = f"{email}:{purpose}"
    if count_recent_events(db, "otp_send", cooldown_key, OTP_RESEND_COOLDOWN_SECONDS) >= 1:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Please wait 60 seconds before requesting another OTP.",
        )

    if count_recent_events(db, "otp_send_hour", email, 3600) >= OTP_HOURLY_SEND_LIMIT:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many OTP requests for this email. Please try again later.",
        )

    # Mark any previous unused OTPs for the same email and purpose as used so only the newest works.
    db.query(OtpCode).filter(
        OtpCode.email == email,
        OtpCode.purpose == purpose,
        OtpCode.used == False,  # noqa: E712
    ).update({"used": True})

    code = generate_otp_code()
    otp_row = OtpCode(
        email=email,
        purpose=purpose,
        code_hash=hash_secret(code),
        expires_at=utcnow() + timedelta(minutes=OTP_EXPIRY_MINUTES),
    )
    db.add(otp_row)
    db.commit()

    record_rate_limit_event(db, "otp_send", cooldown_key)
    record_rate_limit_event(db, "otp_send_hour", email)

    send_otp_email(email, code, purpose)


def _verify_otp_or_raise(db: Session, email: str, purpose: str, otp: str) -> None:
    """Check OTP rate limits, expiry, max 5 wrong attempts, and hashed code match."""
    if not otp.isdigit() or len(otp) != 6:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OTP must be a 6-digit code.")

    fail_key = f"{email}:{purpose}"
    if count_recent_events(db, "otp_verify_fail", fail_key, OTP_VERIFY_WINDOW_SECONDS) >= OTP_VERIFY_FAIL_LIMIT:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed OTP attempts. Please try again in 15 minutes.",
        )

    otp_row = (
        db.query(OtpCode)
        .filter(
            OtpCode.email == email,
            OtpCode.purpose == purpose,
            OtpCode.used == False,  # noqa: E712
        )
        .order_by(OtpCode.id.desc())
        .first()
    )

    if not otp_row:
        record_rate_limit_event(db, "otp_verify_fail", fail_key)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No active OTP found. Please request a new one.")

    if utcnow() > otp_row.expires_at:
        otp_row.used = True
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OTP has expired. Please request a new one.")

    if otp_row.attempts >= OTP_MAX_ATTEMPTS:
        otp_row.used = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Too many wrong OTP attempts. Please request a new OTP.",
        )

    if not verify_secret(otp, otp_row.code_hash):
        otp_row.attempts += 1
        if otp_row.attempts >= OTP_MAX_ATTEMPTS:
            otp_row.used = True
        db.commit()
        record_rate_limit_event(db, "otp_verify_fail", fail_key)
        remaining = max(0, OTP_MAX_ATTEMPTS - otp_row.attempts)
        if remaining == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Maximum wrong OTP attempts reached. Please request a new OTP.",
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Incorrect OTP. {remaining} attempt(s) remaining.",
        )

    otp_row.used = True
    db.commit()
    clear_rate_limit_events(db, "otp_verify_fail", fail_key)


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> dict:
    """Create a pending student account and send a 6-digit OTP to their @iiita.ac.in email."""
    try:
        email = validate_iiita_email(payload.email)
        username = validate_username(payload.username)
        validate_password_strength(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    existing_email = db.query(User).filter(User.email == email).first()
    if existing_email and existing_email.is_verified:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    existing_username = db.query(User).filter(User.username == username).first()
    if existing_username and (not existing_email or existing_username.id != existing_email.id):
        if existing_username.is_verified:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This username is already taken.")
        # Clean up stale unverified claim only if old; otherwise reject collision.
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This username is currently reserved. Try another.")

    parsed_branch, parsed_year = parse_iiita_email_info(email)
    branch = (payload.branch.strip() if payload.branch else None) or parsed_branch
    admission_year = payload.admission_year if payload.admission_year is not None else parsed_year

    if existing_email and not existing_email.is_verified:
        # Allow re-registering an unverified account so typos in password/name don't trap the student.
        existing_email.full_name = payload.full_name.strip()
        existing_email.username = username
        existing_email.password_hash = hash_secret(payload.password)
        existing_email.branch = branch
        existing_email.admission_year = admission_year
        db.commit()
    else:
        user = User(
            email=email,
            username=username,
            full_name=payload.full_name.strip(),
            password_hash=hash_secret(payload.password),
            branch=branch,
            admission_year=admission_year,
            is_verified=False,
        )
        db.add(user)
        db.commit()

    _issue_otp(db, email, "register")
    return {"message": "OTP sent to your IIITA email. Please verify within 10 minutes.", "email": email}


@router.post("/verify-otp")
def verify_otp(payload: VerifyOtpRequest, response: Response, db: Session = Depends(get_db)) -> dict:
    """Activate a newly registered account and set the httpOnly auth cookie."""
    try:
        email = validate_iiita_email(payload.email)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No registration found for this email.")
    if user.is_verified:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Account is already verified. Please log in.")

    _verify_otp_or_raise(db, email, "register", payload.otp.strip())

    user.is_verified = True
    user.last_seen_at = utcnow()
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id)
    set_auth_cookie(response, token)
    return {"message": "Account verified successfully.", "user": _user_to_me_out(user)}


@router.post("/resend-otp")
def resend_otp(payload: ResendOtpRequest, db: Session = Depends(get_db)) -> dict:
    """Resend an OTP for registration or password reset (once per 60 seconds)."""
    if payload.purpose not in {"register", "reset_password"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OTP purpose.")

    try:
        email = validate_iiita_email(payload.email)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No account found for this email.")

    if payload.purpose == "register" and user.is_verified:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Account is already verified.")
    if payload.purpose == "reset_password" and not user.is_verified:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Please verify your account first.")

    _issue_otp(db, email, payload.purpose)
    return {"message": "A new OTP has been sent to your email."}


@router.post("/login")
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)) -> dict:
    """Verify email + password (verified accounts only) and issue an httpOnly JWT cookie."""
    email = payload.email.strip().lower()

    if count_recent_events(db, "login_fail", email, LOGIN_WINDOW_SECONDS) >= LOGIN_MAX_FAILS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Please wait 15 minutes before trying again.",
        )

    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_secret(payload.password, user.password_hash):
        record_rate_limit_event(db, "login_fail", email)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    if not user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is not verified yet. Please verify with your OTP first.",
        )

    if user.is_banned:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been banned by an administrator.",
        )

    clear_rate_limit_events(db, "login_fail", email)
    user.last_seen_at = utcnow()
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id)
    set_auth_cookie(response, token)
    return {"message": "Logged in successfully.", "user": _user_to_me_out(user)}


@router.post("/logout")
def logout(response: Response) -> dict:
    """Clear the httpOnly authentication cookie."""
    clear_auth_cookie(response)
    return {"message": "Logged out successfully."}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)) -> dict:
    """Send a password-reset OTP to a verified IIITA email."""
    try:
        email = validate_iiita_email(payload.email)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    user = db.query(User).filter(User.email == email, User.is_verified == True).first()  # noqa: E712
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No verified account found for this email.")

    _issue_otp(db, email, "reset_password")
    return {"message": "Password reset OTP sent to your email."}


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)) -> dict:
    """Verify password-reset OTP and update the user's password."""
    try:
        email = validate_iiita_email(payload.email)
        validate_password_strength(payload.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    user = db.query(User).filter(User.email == email, User.is_verified == True).first()  # noqa: E712
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No verified account found for this email.")

    _verify_otp_or_raise(db, email, "reset_password", payload.otp.strip())

    user.password_hash = hash_secret(payload.new_password)
    db.commit()
    clear_rate_limit_events(db, "login_fail", email)
    return {"message": "Password updated successfully. You can now log in."}


@router.get("/me", response_model=MeUserOut)
def get_me(user: User = Depends(get_current_user)) -> MeUserOut:
    """Return the currently authenticated user's profile."""
    return _user_to_me_out(user)
