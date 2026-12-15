"""LeetCode handle verification (profile summary/about token), unlink, and manual refresh."""

from datetime import timedelta
import json
import re
import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db, utcnow
from app.dependencies import get_current_active_user
from app.models import HandleVerification, LeetCodeProfileCache, User
from app.schemas import LcVerifyStartRequest
from app.services import leetcode_service
from app.services.leetcode_service import PROFILE_MANUAL_COOLDOWN_MINUTES, LeetCodeAPIError

router = APIRouter(prefix="/api/leetcode", tags=["leetcode"])


def serialize_lc_cache(cache: LeetCodeProfileCache | None) -> dict | None:
    """Convert LeetCodeProfileCache row to JSON-friendly dict."""
    if not cache:
        return None
    return {
        "username": cache.username,
        "total_solved": cache.total_solved,
        "easy_solved": cache.easy_solved,
        "medium_solved": cache.medium_solved,
        "hard_solved": cache.hard_solved,
        "contest_rating": cache.contest_rating,
        "recent_accepted": json.loads(cache.recent_accepted_json or "[]"),
        "fetched_at": cache.fetched_at,
    }


@router.post("/verify/start")
def start_lc_verification(
    payload: LcVerifyStartRequest,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Generate a random verification token for the user to place in their LeetCode Summary/About."""
    raw_username = payload.username.strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", raw_username):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid LeetCode username format.")

    taken = (
        db.query(User)
        .filter(func.lower(User.lc_username) == raw_username.lower(), User.id != user.id)
        .first()
    )
    if taken:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This LeetCode username is already linked to another account.",
        )

    try:
        bundle = leetcode_service.fetch_lc_user_bundle(raw_username)
    except LeetCodeAPIError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"LeetCode error: {exc}")

    canonical = bundle["username"]
    token = f"duelforces-{secrets.token_hex(4)}"
    now = utcnow()
    expires_at = now + timedelta(minutes=10)

    db.query(HandleVerification).filter(
        HandleVerification.user_id == user.id,
        HandleVerification.platform == "leetcode",
    ).delete()

    db.add(
        HandleVerification(
            user_id=user.id,
            platform="leetcode",
            handle=canonical,
            challenge_json=json.dumps({"token": token}),
            requested_at=now,
            expires_at=expires_at,
        )
    )
    db.commit()

    return {
        "username": canonical,
        "token": token,
        "expires_at": expires_at,
        "instructions": (
            f"Add '{token}' anywhere in your LeetCode profile Summary/About section "
            "(https://leetcode.com/profile/), then click Verify."
        ),
    }


@router.post("/verify/check")
def check_lc_verification(
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Verify LeetCode ownership by checking the user's profile Summary/About for the token."""
    pending = (
        db.query(HandleVerification)
        .filter(HandleVerification.user_id == user.id, HandleVerification.platform == "leetcode")
        .order_by(HandleVerification.id.desc())
        .first()
    )
    if not pending:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No pending LeetCode verification found.")

    if utcnow() > pending.expires_at:
        db.delete(pending)
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Verification expired. Please start again.")

    taken = (
        db.query(User)
        .filter(func.lower(User.lc_username) == pending.handle.lower(), User.id != user.id)
        .first()
    )
    if taken:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This LeetCode username was just linked to another account.",
        )

    token = json.loads(pending.challenge_json)["token"]

    try:
        bundle = leetcode_service.fetch_lc_user_bundle(pending.handle)
    except LeetCodeAPIError:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="LeetCode data unavailable")

    about_me = bundle.get("about_me") or ""
    if token not in about_me:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Token '{token}' not found in your LeetCode Summary/About section yet.",
        )

    user.lc_username = bundle["username"]
    db.delete(pending)
    db.commit()
    db.refresh(user)

    lc_error = None
    cache = None
    try:
        cache = leetcode_service.sync_lc_profile_cache(db, user)
    except LeetCodeAPIError:
        lc_error = "LeetCode data unavailable"

    return {
        "message": f"LeetCode username '{user.lc_username}' verified and linked!",
        "lc_username": user.lc_username,
        "leetcode": serialize_lc_cache(cache),
        "lc_error": lc_error,
    }


@router.delete("/unlink")
def unlink_lc_username(
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Unlink the user's LeetCode username and clear cached LeetCode stats."""
    user.lc_username = None
    db.query(LeetCodeProfileCache).filter(LeetCodeProfileCache.user_id == user.id).delete()
    db.query(HandleVerification).filter(
        HandleVerification.user_id == user.id,
        HandleVerification.platform == "leetcode",
    ).delete()
    db.commit()
    return {"message": "LeetCode username unlinked."}


@router.post("/refresh/{username}")
def refresh_lc_stats(
    username: str,
    _: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Manually refresh a student's LeetCode stats (max once every 5 minutes)."""
    target = (
        db.query(User)
        .filter(User.username == username.strip().lower(), User.is_verified == True)  # noqa: E712
        .first()
    )
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")
    if not target.lc_username:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Student has no linked LeetCode username.")

    existing = db.query(LeetCodeProfileCache).filter(LeetCodeProfileCache.user_id == target.id).first()
    if existing and (utcnow() - existing.fetched_at) < timedelta(minutes=PROFILE_MANUAL_COOLDOWN_MINUTES):
        wait_secs = int((timedelta(minutes=PROFILE_MANUAL_COOLDOWN_MINUTES) - (utcnow() - existing.fetched_at)).total_seconds())
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"LeetCode stats were refreshed recently. Please wait {max(1, wait_secs)}s.",
        )

    try:
        cache = leetcode_service.sync_lc_profile_cache(db, target)
    except LeetCodeAPIError:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="LeetCode data unavailable")

    return {"message": "LeetCode stats refreshed.", "leetcode": serialize_lc_cache(cache)}
