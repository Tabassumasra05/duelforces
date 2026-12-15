"""User routes: profile settings, avatar upload, password change, delete account, public profile, and search."""

import io
from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_active_user, get_current_user, is_admin_user
from app.models import CodeforcesProfileCache, Duel, DuelRatingHistory, LeetCodeProfileCache, User, UserBadge, UserReport
from app.routers.codeforces import _serialize_cf_cache
from app.routers.leetcode import serialize_lc_cache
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
from app.services.codeforces_service import get_cf_profile_with_auto_refresh
from app.services.leetcode_service import get_lc_profile_with_auto_refresh

router = APIRouter(prefix="/api/users", tags=["users"])

MAX_AVATAR_BYTES = 1024 * 1024  # 1 MB limit per spec
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}


def to_public_user_out(user: User, cf_avatar_url: str | None = None) -> PublicUserOut:
    """Convert User ORM object to PublicUserOut without leaking email or password hash."""
    return PublicUserOut(
        id=user.id,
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
        cf_avatar_url=cf_avatar_url,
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


@router.post("/me/avatar")
async def upload_avatar(
    file: UploadFile = File(...),
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Upload, validate (<=1MB, jpg/png/webp), resize (256x256), and store profile picture in DB."""
    raw = await file.read(MAX_AVATAR_BYTES + 1)
    if len(raw) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(raw) > MAX_AVATAR_BYTES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Profile picture must be 1 MB or smaller.")

    try:
        img = Image.open(io.BytesIO(raw))
        img_format = (img.format or "").upper()
        if img_format not in ALLOWED_IMAGE_FORMATS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only JPG, PNG, and WebP images are supported.",
            )
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
        img.thumbnail((256, 256), Image.Resampling.LANCZOS)

        out = io.BytesIO()
        img.save(out, format="WEBP", quality=85)
        user.avatar_bytes = out.getvalue()
        user.avatar_mime = "image/webp"
        db.commit()
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or corrupted image file.")

    return {"message": "Profile picture updated.", "has_avatar": True}


@router.delete("/me/avatar")
def delete_avatar(
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Remove custom uploaded avatar and fall back to Codeforces avatar or initials."""
    user.avatar_bytes = None
    user.avatar_mime = None
    db.commit()
    return {"message": "Custom profile picture removed.", "has_avatar": False}


@router.get("/{username}/avatar")
def get_avatar(
    username: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Serve a student's uploaded avatar bytes from the database."""
    target = (
        db.query(User)
        .filter(User.username == username.strip().lower(), User.is_verified == True)  # noqa: E712
        .first()
    )
    if not target or not target.avatar_bytes:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Avatar not found.")
    return Response(content=target.avatar_bytes, media_type=target.avatar_mime or "image/webp")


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


@router.get("/discover")
def discover_students(
    q: str = Query(default="", max_length=64),
    branch: str = Query(default=""),
    academic_year: int | None = Query(default=None, ge=1, le=4),
    cf_min: int | None = Query(default=None),
    cf_max: int | None = Query(default=None),
    duel_min: int | None = Query(default=None),
    duel_max: int | None = Query(default=None),
    viewer: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Discover IIITA students for the Duel Arena with branch, year, CF rating, and duel Elo filters."""
    query = db.query(User).filter(User.is_verified == True, User.is_banned == False, User.id != viewer.id)  # noqa: E712

    term = q.strip().lower()
    if term:
        pattern = f"%{term}%"
        query = query.filter(
            or_(
                User.username.ilike(pattern),
                User.full_name.ilike(pattern),
                User.cf_handle.ilike(pattern),
                User.lc_username.ilike(pattern),
            )
        )
    if branch.strip():
        query = query.filter(User.branch.ilike(branch.strip()))
    if duel_min is not None:
        query = query.filter(User.duel_rating >= duel_min)
    if duel_max is not None:
        query = query.filter(User.duel_rating <= duel_max)

    students = query.order_by(User.duel_rating.desc(), User.username.asc()).limit(100).all()
    if not students:
        return []

    uids = [u.id for u in students]
    cf_map = {c.user_id: c for c in db.query(CodeforcesProfileCache).filter(CodeforcesProfileCache.user_id.in_(uids)).all()}
    lc_map = {c.user_id: c for c in db.query(LeetCodeProfileCache).filter(LeetCodeProfileCache.user_id.in_(uids)).all()}

    results = []
    for u in students:
        ay = calculate_academic_year(u.admission_year)
        if academic_year is not None and ay != academic_year:
            continue
        cf_c = cf_map.get(u.id)
        lc_c = lc_map.get(u.id)
        cf_rating = cf_c.rating if cf_c else None
        if cf_min is not None and (cf_rating is None or cf_rating < cf_min):
            continue
        if cf_max is not None and (cf_rating is None or cf_rating > cf_max):
            continue

        pub = to_public_user_out(u, cf_avatar_url=cf_c.avatar_url if cf_c else None).model_dump()
        pub["cf_rating"] = cf_rating
        pub["cf_rank"] = cf_c.rank if cf_c else None
        pub["lc_solved"] = lc_c.total_solved if lc_c else 0
        results.append(pub)

    return results


@router.get("/search", response_model=list[PublicUserOut])
def search_users(
    q: str = Query(default="", max_length=64),
    _: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> list[PublicUserOut]:
    """Search verified students by full name, username, Codeforces handle, or LeetCode username."""
    query = db.query(User).filter(User.is_verified == True)  # noqa: E712
    term = q.strip().lower()
    if term:
        pattern = f"%{term}%"
        query = query.filter(
            or_(
                User.username.ilike(pattern),
                User.full_name.ilike(pattern),
                User.cf_handle.ilike(pattern),
                User.lc_username.ilike(pattern),
            )
        )
    users = query.order_by(User.username.asc()).limit(30).all()

    user_ids = [u.id for u in users]
    cf_avatars = {}
    if user_ids:
        caches = db.query(CodeforcesProfileCache).filter(CodeforcesProfileCache.user_id.in_(user_ids)).all()
        cf_avatars = {c.user_id: c.avatar_url for c in caches}

    return [to_public_user_out(u, cf_avatar_url=cf_avatars.get(u.id)) for u in users]


@router.get("/{username}", response_model=PublicUserOut)
def get_public_profile(
    username: str,
    _: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> PublicUserOut:
    """Fetch a student's basic public profile by username (requires login)."""
    target = (
        db.query(User)
        .filter(User.username == username.strip().lower(), User.is_verified == True)  # noqa: E712
        .first()
    )
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")
    cache = db.query(CodeforcesProfileCache).filter(CodeforcesProfileCache.user_id == target.id).first()
    return to_public_user_out(target, cf_avatar_url=cache.avatar_url if cache else None)


@router.get("/{username}/profile")
def get_full_profile(
    username: str,
    viewer: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Return full profile details: student info, Codeforces stats (auto-refreshed >30m), duel stats, H2H, badges."""
    target = (
        db.query(User)
        .filter(User.username == username.strip().lower(), User.is_verified == True)  # noqa: E712
        .first()
    )
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")

    cf_cache, cf_error = get_cf_profile_with_auto_refresh(db, target)
    lc_cache, lc_error = get_lc_profile_with_auto_refresh(db, target)
    win_rate = round((target.duel_wins / target.duels_played) * 100, 1) if target.duels_played else 0.0

    # Compute real duel history, platform breakdown, rating graph, and Head-to-Head vs viewer.
    completed_duels = (
        db.query(Duel)
        .filter(
            Duel.status == "completed",
            or_(Duel.challenger_id == target.id, Duel.opponent_id == target.id),
        )
        .order_by(Duel.completed_at.desc())
        .all()
    )

    by_platform = {
        "codeforces": {"played": 0, "wins": 0, "losses": 0, "draws": 0},
        "leetcode": {"played": 0, "wins": 0, "losses": 0, "draws": 0},
        "mix": {"played": 0, "wins": 0, "losses": 0, "draws": 0},
    }
    h2h = {"played": 0, "viewer_wins": 0, "target_wins": 0, "draws": 0}
    history_items = []

    for d in completed_duels:
        is_challenger = d.challenger_id == target.id
        other = d.opponent if is_challenger else d.challenger
        if d.is_draw:
            outcome = "draw"
        elif d.winner_id == target.id:
            outcome = "win"
        else:
            outcome = "loss"

        plat_stats = by_platform.get(d.platform)
        if plat_stats:
            plat_stats["played"] += 1
            if outcome == "win":
                plat_stats["wins"] += 1
            elif outcome == "loss":
                plat_stats["losses"] += 1
            else:
                plat_stats["draws"] += 1

        if viewer.id != target.id and other and other.id == viewer.id:
            h2h["played"] += 1
            if d.is_draw:
                h2h["draws"] += 1
            elif d.winner_id == viewer.id:
                h2h["viewer_wins"] += 1
            else:
                h2h["target_wins"] += 1

        r_before = d.challenger_rating_before if is_challenger else d.opponent_rating_before
        r_after = d.challenger_rating_after if is_challenger else d.opponent_rating_after
        history_items.append(
            {
                "duel_id": d.id,
                "platform": d.platform,
                "opponent_username": other.username if other else "unknown",
                "outcome": outcome,
                "is_rated": d.is_rated,
                "rating_delta": (r_after - r_before) if (r_after is not None and r_before is not None) else 0,
                "completed_at": d.completed_at,
            }
        )

    rating_rows = (
        db.query(DuelRatingHistory)
        .filter(DuelRatingHistory.user_id == target.id)
        .order_by(DuelRatingHistory.id.asc())
        .limit(40)
        .all()
    )

    badge_rows = (
        db.query(UserBadge)
        .filter(UserBadge.user_id == target.id)
        .order_by(UserBadge.earned_at.desc())
        .all()
    )

    return {
        "user": to_public_user_out(target, cf_avatar_url=cf_cache.avatar_url if cf_cache else None),
        "is_own_profile": viewer.id == target.id,
        "codeforces": _serialize_cf_cache(cf_cache),
        "cf_error": cf_error,
        "leetcode": serialize_lc_cache(lc_cache),
        "lc_error": lc_error,
        "duel_stats": {
            "rating": target.duel_rating,
            "played": target.duels_played,
            "wins": target.duel_wins,
            "losses": target.duel_losses,
            "draws": target.duel_draws,
            "win_rate": win_rate,
            "current_streak": target.current_streak,
            "best_streak": target.best_streak,
            "by_platform": by_platform,
            "rating_history": [
                {"duel_id": r.duel_id, "rating": r.rating, "delta": r.delta} for r in rating_rows
            ],
            "history": history_items[:30],
        },
        "head_to_head": h2h,
        "badges": [
            {
                "slug": b.slug,
                "name": b.name,
                "description": b.description,
                "earned_at": b.earned_at,
            }
            for b in badge_rows
        ],
    }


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
