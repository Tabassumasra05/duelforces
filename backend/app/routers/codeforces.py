"""Codeforces handle verification (COMPILATION_ERROR check), unlinking, and manual refresh routes."""

from datetime import timedelta
import json
import re

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db, utcnow
from app.dependencies import get_current_active_user
from app.models import CodeforcesProfileCache, HandleVerification, User
from app.schemas import CfVerifyStartRequest
from app.services import codeforces_service
from app.services.codeforces_service import PROFILE_MANUAL_COOLDOWN_MINUTES, CodeforcesAPIError

router = APIRouter(prefix="/api/codeforces", tags=["codeforces"])


def _serialize_cf_cache(cache: CodeforcesProfileCache | None) -> dict | None:
    """Parse JSON columns from CodeforcesProfileCache for API responses."""
    if not cache:
        return None
    return {
        "handle": cache.handle,
        "rating": cache.rating,
        "max_rating": cache.max_rating,
        "rank": cache.rank,
        "max_rank": cache.max_rank,
        "avatar_url": cache.avatar_url,
        "unique_solved_count": cache.unique_solved_count,
        "rating_history": json.loads(cache.rating_history_json or "[]"),
        "solved_by_rating": json.loads(cache.solved_by_rating_json or "{}"),
        "top_tags": json.loads(cache.top_tags_json or "[]"),
        "recent_accepted": json.loads(cache.recent_accepted_json or "[]"),
        "fetched_at": cache.fetched_at,
    }


@router.post("/verify/start")
def start_cf_verification(
    payload: CfVerifyStartRequest,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Start a 3-minute Codeforces handle verification challenge using a COMPILATION_ERROR submission."""
    raw_handle = payload.handle.strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", raw_handle):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid Codeforces handle format.")

    # Verify handle is not already claimed by a different student.
    taken = (
        db.query(User)
        .filter(func.lower(User.cf_handle) == raw_handle.lower(), User.id != user.id)
        .first()
    )
    if taken:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This Codeforces handle is already linked to another account.",
        )

    try:
        info = codeforces_service.fetch_user_info(raw_handle)
    except CodeforcesAPIError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Codeforces error: {exc}")

    canonical_handle = info.get("handle", raw_handle)

    try:
        codeforces_service.ensure_cf_problemset_cached(db)
    except CodeforcesAPIError:
        # Non-fatal: pick_verification_problem falls back to built-in easy problems.
        pass

    problem = codeforces_service.pick_verification_problem(db)
    now = utcnow()
    expires_at = now + timedelta(minutes=3)

    db.query(HandleVerification).filter(
        HandleVerification.user_id == user.id,
        HandleVerification.platform == "codeforces",
    ).delete()

    challenge = {
        "contest_id": problem["contest_id"],
        "index": problem["index"],
        "name": problem["name"],
        "rating": problem.get("rating"),
    }
    db.add(
        HandleVerification(
            user_id=user.id,
            platform="codeforces",
            handle=canonical_handle,
            challenge_json=json.dumps(challenge),
            requested_at=now,
            expires_at=expires_at,
        )
    )
    db.commit()

    return {
        "handle": canonical_handle,
        "problem": {
            **challenge,
            "url": f"https://codeforces.com/problemset/problem/{problem['contest_id']}/{problem['index']}",
        },
        "requested_at": now,
        "expires_at": expires_at,
        "instructions": (
            f"Submit a solution that gets COMPILATION_ERROR on {problem['contest_id']}{problem['index']} "
            f"({problem['name']}) within 3 minutes, then click Verify."
        ),
    }


@router.post("/verify/check")
def check_cf_verification(
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Verify Codeforces handle ownership by checking recent COMPILATION_ERROR submissions."""
    pending = (
        db.query(HandleVerification)
        .filter(HandleVerification.user_id == user.id, HandleVerification.platform == "codeforces")
        .order_by(HandleVerification.id.desc())
        .first()
    )
    if not pending:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No pending Codeforces verification found.")

    now = utcnow()
    if now > pending.expires_at:
        db.delete(pending)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification window (3 minutes) expired. Please start verification again.",
        )

    taken = (
        db.query(User)
        .filter(func.lower(User.cf_handle) == pending.handle.lower(), User.id != user.id)
        .first()
    )
    if taken:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This Codeforces handle was just linked to another account.",
        )

    challenge = json.loads(pending.challenge_json)
    target_cid = int(challenge["contest_id"])
    target_idx = str(challenge["index"])
    # Allow a 5-second clock skew buffer relative to our server timestamp.
    min_ts = int(pending.requested_at.replace(tzinfo=None).timestamp())
    # Note: utcnow() is naive UTC; calendar.timegm or datetime(..., tzinfo=timezone.utc).timestamp() gives true UTC epoch.
    from datetime import timezone
    min_ts = int(pending.requested_at.replace(tzinfo=timezone.utc).timestamp()) - 5

    try:
        submissions = codeforces_service.fetch_user_status(pending.handle, count=25)
    except CodeforcesAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Codeforces API error: {exc}")

    matched = False
    for sub in submissions:
        prob = sub.get("problem") or {}
        if (
            prob.get("contestId") == target_cid
            and str(prob.get("index")) == target_idx
            and sub.get("verdict") == "COMPILATION_ERROR"
            and int(sub.get("creationTimeSeconds") or 0) >= min_ts
        ):
            matched = True
            break

    if not matched:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"No COMPILATION_ERROR submission found for {target_cid}{target_idx} after your request time. "
                "Please submit a compilation error and try again."
            ),
        )

    user.cf_handle = pending.handle
    db.delete(pending)
    db.commit()
    db.refresh(user)

    cf_error = None
    cache = None
    try:
        cache = codeforces_service.sync_cf_profile_cache(db, user)
    except CodeforcesAPIError as exc:
        cf_error = str(exc)

    return {
        "message": f"Codeforces handle '{user.cf_handle}' verified and linked!",
        "cf_handle": user.cf_handle,
        "codeforces": _serialize_cf_cache(cache),
        "cf_error": cf_error,
    }


@router.delete("/unlink")
def unlink_cf_handle(
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Unlink the user's Codeforces handle and remove cached CF stats."""
    user.cf_handle = None
    db.query(CodeforcesProfileCache).filter(CodeforcesProfileCache.user_id == user.id).delete()
    db.query(HandleVerification).filter(
        HandleVerification.user_id == user.id,
        HandleVerification.platform == "codeforces",
    ).delete()
    db.commit()
    return {"message": "Codeforces handle unlinked."}


@router.post("/refresh/{username}")
def refresh_cf_stats(
    username: str,
    _: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Manually refresh a student's Codeforces stats (max once every 5 minutes per profile)."""
    target = (
        db.query(User)
        .filter(User.username == username.strip().lower(), User.is_verified == True)  # noqa: E712
        .first()
    )
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")
    if not target.cf_handle:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Student has no linked Codeforces handle.")

    existing = db.query(CodeforcesProfileCache).filter(CodeforcesProfileCache.user_id == target.id).first()
    if existing and (utcnow() - existing.fetched_at) < timedelta(minutes=PROFILE_MANUAL_COOLDOWN_MINUTES):
        wait_secs = int((timedelta(minutes=PROFILE_MANUAL_COOLDOWN_MINUTES) - (utcnow() - existing.fetched_at)).total_seconds())
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Codeforces stats were refreshed recently. Please wait {max(1, wait_secs)}s.",
        )

    try:
        cache = codeforces_service.sync_cf_profile_cache(db, target)
    except CodeforcesAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Codeforces API unavailable: {exc}")

    return {"message": "Codeforces stats refreshed.", "codeforces": _serialize_cf_cache(cache)}
