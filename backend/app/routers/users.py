"""User routes: profile settings, password change, delete account, public profile, and user reports."""

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_active_user, get_current_user, is_admin_user
from app.models import User, UserReport
from app.schemas import (
    ChangePasswordRequest,
    DeleteAccountRequest,
    MeUserOut,
    ProfileUpdateRequest,
    PublicUserOut,
    ReportUserRequest,
)
from app.security import (
    calculate_academic_year,
    clear_auth_cookie,
    hash_secret,
    validate_password_strength,
    validate_username,
    verify_secret,
)

router = APIRouter(prefix="/api/users", tags=["users"])


def to_public_user_out(user: User) -> PublicUserOut:
    """Convert User ORM object to PublicUserOut without leaking email or password hash."""
    return PublicUserOut(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        branch=user.branch,
        admission_year=user.admission_year,
        academic_year=calculate_academic_year(user.admission_year),
        bio=user.bio,
        is_banned=user.is_banned,
        has_avatar=user.avatar_bytes is not None,
        last_seen_at=user.last_seen_at,
        created_at=user.created_at,
    )


@router.put("/me", response_model=MeUserOut)
def update_my_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> MeUserOut:
    """Edit the logged-in user's profile information."""
    try:
        new_username = validate_username(payload.username)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    if new_username != user.username:
        clash = db.query(User).filter(User.username == new_username, User.id != user.id).first()
        if clash:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This username is already taken.")

    user.full_name = payload.full_name.strip()
    user.username = new_username
    user.branch = payload.branch.strip() if payload.branch and payload.branch.strip() else None
    user.admission_year = payload.admission_year
    user.bio = payload.bio.strip()
    db.commit()
    db.refresh(user)

    return MeUserOut(
        id=user.id,
        email=user.email,
        username=user.username,
        full_name=user.full_name,
        branch=user.branch,
        admission_year=user.admission_year,
        academic_year=calculate_academic_year(user.admission_year),
        bio=user.bio,
        is_banned=user.is_banned,
        is_admin=is_admin_user(user),
        has_avatar=user.avatar_bytes is not None,
        last_seen_at=user.last_seen_at,
        created_at=user.created_at,
    )


@router.post("/me/change-password")
def change_password(
    payload: ChangePasswordRequest,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Change password after verifying the current password."""
    if not verify_secret(payload.current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect.")

    try:
        validate_password_strength(payload.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    user.password_hash = hash_secret(payload.new_password)
    db.commit()
    return {"message": "Password changed successfully."}


@router.delete("/me")
def delete_my_account(
    payload: DeleteAccountRequest,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Permanently delete the user's account after confirming their password."""
    if not verify_secret(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Incorrect password.")

    db.delete(user)
    db.commit()
    clear_auth_cookie(response)
    return {"message": "Your account has been deleted."}


@router.get("/search", response_model=list[PublicUserOut])
def search_users(
    q: str = Query(default="", max_length=64),
    _: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> list[PublicUserOut]:
    """Search verified students by full name or username."""
    query = db.query(User).filter(User.is_verified == True)  # noqa: E712
    term = q.strip().lower()
    if term:
        pattern = f"%{term}%"
        query = query.filter(
            or_(
                User.username.ilike(pattern),
                User.full_name.ilike(pattern),
            )
        )
    users = query.order_by(User.username.asc()).limit(30).all()
    return [to_public_user_out(u) for u in users]


@router.get("/{username}", response_model=PublicUserOut)
def get_public_profile(
    username: str,
    _: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> PublicUserOut:
    """Fetch a student's public profile by username (requires login)."""
    target = (
        db.query(User)
        .filter(User.username == username.strip().lower(), User.is_verified == True)  # noqa: E712
        .first()
    )
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")
    return to_public_user_out(target)


@router.post("/{username}/report", status_code=status.HTTP_201_CREATED)
def report_user(
    username: str,
    payload: ReportUserRequest,
    reporter: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Submit a moderation report against another student."""
    target = (
        db.query(User)
        .filter(User.username == username.strip().lower(), User.is_verified == True)  # noqa: E712
        .first()
    )
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")
    if target.id == reporter.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot report yourself.")

    report = UserReport(
        reporter_id=reporter.id,
        reported_user_id=target.id,
        reason=payload.reason.strip(),
    )
    db.add(report)
    db.commit()
    return {"message": "Report submitted for admin review."}
