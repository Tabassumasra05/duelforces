"""Duel endpoints: challenge creation, accept/reject/cancel, ready check, re-roll, polling, give up, rematch."""

import hashlib
import json

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_active_user
from app.models import Duel, User, UserBadge
from app.routers.users import to_public_user_out
from app.schemas import CreateDuelRequest, RerollRequest
from app.services import duel_engine
from app.services.duel_engine import DuelEngineError

router = APIRouter(prefix="/api/duels", tags=["duels"])


def _serialize_duel(duel: Duel, platform_error: str | None = None, db: Session | None = None) -> dict:
    """Serialize a Duel + its DuelProblems and players into JSON-safe dict."""
    c_solved = sum(1 for p in duel.problems if p.challenger_status == "solved")
    o_solved = sum(1 for p in duel.problems if p.opponent_status == "solved")
    c_time = sum(p.challenger_solve_seconds or 0 for p in duel.problems if p.challenger_status == "solved")
    o_time = sum(p.opponent_solve_seconds or 0 for p in duel.problems if p.opponent_status == "solved")

    new_badges = []
    if db is not None and duel.status == "completed":
        rows = db.query(UserBadge).filter(UserBadge.duel_id == duel.id).order_by(UserBadge.id.asc()).all()
        seen_nb = set()
        for b in rows:
            key = (b.user_id, b.slug)
            if key in seen_nb:
                continue
            seen_nb.add(key)
            new_badges.append(
                {
                    "user_id": b.user_id,
                    "slug": b.slug,
                    "name": b.name,
                    "description": b.description,
                    "earned_at": b.earned_at,
                }
            )

    data = {
        "id": duel.id,
        "is_open": duel.is_open,
        "platform": duel.platform,
        "problem_count": duel.problem_count,
        "cf_count": duel.cf_count,
        "lc_count": duel.lc_count,
        "cf_min_rating": duel.cf_min_rating,
        "cf_max_rating": duel.cf_max_rating,
        "cf_increasing_difficulty": duel.cf_increasing_difficulty,
        "cf_min_year": duel.cf_min_year,
        "lc_difficulties": json.loads(duel.lc_difficulties_json or "[]"),
        "include_tags": json.loads(duel.include_tags_json or "[]"),
        "exclude_tags": json.loads(duel.exclude_tags_json or "[]"),
        "duration_minutes": duel.duration_minutes,
        "is_rated": duel.is_rated,
        "status": duel.status,
        "cancel_reason": duel.cancel_reason,
        "invite_expires_at": duel.invite_expires_at,
        "ready_deadline": duel.ready_deadline,
        "challenger_ready": duel.challenger_ready,
        "opponent_ready": duel.opponent_ready,
        "challenger_rerolls": duel.challenger_rerolls,
        "opponent_rerolls": duel.opponent_rerolls,
        "start_time": duel.start_time,
        "end_time": duel.end_time,
        "winner_id": duel.winner_id,
        "is_draw": duel.is_draw,
        "challenger_rating_before": duel.challenger_rating_before,
        "challenger_rating_after": duel.challenger_rating_after,
        "opponent_rating_before": duel.opponent_rating_before,
        "opponent_rating_after": duel.opponent_rating_after,
        "created_at": duel.created_at,
        "completed_at": duel.completed_at,
        "platform_error": platform_error,
        "new_badges": new_badges,
        "challenger": to_public_user_out(duel.challenger) if duel.challenger else None,
        "opponent": to_public_user_out(duel.opponent) if duel.opponent else None,
        "scoreboard": {
            "challenger_solved": c_solved,
            "challenger_total_seconds": c_time,
            "opponent_solved": o_solved,
            "opponent_total_seconds": o_time,
        },
        "problems": [
            {
                "id": p.id,
                "position": p.position,
                "platform": p.platform,
                "problem_key": p.problem_key,
                "title": p.title,
                "difficulty_label": p.difficulty_label,
                "url": p.url,
                "challenger_status": p.challenger_status,
                "challenger_solve_seconds": p.challenger_solve_seconds,
                "opponent_status": p.opponent_status,
                "opponent_solve_seconds": p.opponent_solve_seconds,
            }
            for p in duel.problems
        ],
    }
    c_info = data["challenger"].model_dump() if data["challenger"] else None
    o_info = data["opponent"].model_dump() if data["opponent"] else None
    digest_source = {**data, "challenger": c_info, "opponent": o_info}
    data["version"] = hashlib.sha256(
        json.dumps(digest_source, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()[:16]
    return data


def _serialize_duel_poll(
    duel: Duel,
    *,
    platform_error: str | None = None,
    db: Session | None = None,
    version: str | None = None,
    known_status: str | None = None,
) -> dict:
    data = _serialize_duel(duel, platform_error=platform_error, db=db)
    current_version = data["version"]
    if version and version == current_version:
        return {"unchanged": True, "version": current_version}

    if version and known_status in ("active", "finalizing") and duel.status == known_status:
        return {
            "unchanged": False,
            "delta": True,
            "version": current_version,
            "status": duel.status,
            "platform_error": platform_error,
            "scoreboard": data["scoreboard"],
            "problem_statuses": [
                {
                    "id": p["id"],
                    "challenger_status": p["challenger_status"],
                    "challenger_solve_seconds": p["challenger_solve_seconds"],
                    "opponent_status": p["opponent_status"],
                    "opponent_solve_seconds": p["opponent_solve_seconds"],
                }
                for p in data["problems"]
            ],
        }
    return data


@router.post("", status_code=status.HTTP_201_CREATED)
def create_challenge(
    payload: CreateDuelRequest,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Create a direct 1v1 challenge or an Open challenge in the Arena."""
    try:
        duel = duel_engine.create_duel_challenge(
            db,
            user,
            opponent_username=payload.opponent_username,
            is_open=payload.is_open,
            platform=payload.platform,
            problem_count=payload.problem_count,
            cf_count=payload.cf_count,
            lc_count=payload.lc_count,
            cf_min_rating=payload.cf_min_rating,
            cf_max_rating=payload.cf_max_rating,
            cf_increasing_difficulty=payload.cf_increasing_difficulty,
            cf_min_year=payload.cf_min_year,
            lc_difficulties=payload.lc_difficulties,
            include_tags=payload.include_tags,
            exclude_tags=payload.exclude_tags,
            duration_minutes=payload.duration_minutes,
            is_rated=payload.is_rated,
        )
    except DuelEngineError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return _serialize_duel(duel)


@router.get("/open")
def list_open_challenges(
    _: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    """List active open challenges waiting for any student to accept."""
    duel_engine.expire_stale_duels(db)
    duels = (
        db.query(Duel)
        .filter(Duel.is_open == True, Duel.status == "pending")  # noqa: E712
        .order_by(Duel.created_at.desc())
        .all()
    )
    return [_serialize_duel(d) for d in duels]


@router.get("/live")
def list_live_duels(
    _: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    """List ongoing duels available to spectate."""
    duel_engine.expire_stale_duels(db)
    duels = (
        db.query(Duel)
        .filter(Duel.status.in_(["ready_check", "active", "finalizing"]))
        .order_by(Duel.created_at.desc())
        .limit(30)
        .all()
    )
    return [_serialize_duel(d) for d in duels]


@router.get("/my")
def list_my_duels(
    platform: str = Query(default="all"),
    opponent: str = Query(default=""),
    _: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """List the logged-in user's incoming, outgoing, ongoing, and completed duels."""
    user = _
    duel_engine.expire_stale_duels(db)

    all_mine = (
        db.query(Duel)
        .filter(or_(Duel.challenger_id == user.id, Duel.opponent_id == user.id))
        .order_by(Duel.created_at.desc())
        .all()
    )

    incoming, outgoing, ongoing, completed = [], [], [], []
    opp_q = opponent.strip().lower()

    for d in all_mine:
        if d.status == "pending":
            if d.challenger_id == user.id:
                outgoing.append(_serialize_duel(d))
            elif d.opponent_id == user.id:
                incoming.append(_serialize_duel(d))
        elif d.status in ("ready_check", "active", "finalizing"):
            ongoing.append(_serialize_duel(d))
        elif d.status in ("completed", "cancelled", "declined", "expired"):
            if platform != "all" and d.platform != platform:
                continue
            if opp_q:
                other = d.opponent if d.challenger_id == user.id else d.challenger
                if not other or (opp_q not in other.username.lower() and opp_q not in other.full_name.lower()):
                    continue
            completed.append(_serialize_duel(d))

    return {
        "incoming": incoming,
        "outgoing": outgoing,
        "ongoing": ongoing,
        "completed": completed[:50],
    }


@router.get("/{duel_id}")
def get_duel_detail(
    duel_id: int,
    version: str | None = Query(default=None),
    known_status: str | None = Query(default=None),
    _: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Get duel state and trigger check-on-request platform submission verification."""
    duel = db.query(Duel).filter(Duel.id == duel_id).first()
    if not duel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Duel not found.")

    platform_error = duel_engine.check_duel_progress(db, duel)
    return _serialize_duel_poll(
        duel,
        platform_error=platform_error,
        db=db,
        version=version,
        known_status=known_status,
    )


@router.post("/{duel_id}/players/{username}/refresh")
def refresh_duel_player(
    duel_id: int,
    username: str,
    _: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Quick single-player CF/LC check (limited to once per 20 seconds per player)."""
    duel = db.query(Duel).filter(Duel.id == duel_id).first()
    if not duel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Duel not found.")
    try:
        updated, err = duel_engine.refresh_duel_player(db, duel, username)
    except DuelEngineError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return _serialize_duel(updated, platform_error=err, db=db)


@router.post("/{duel_id}/accept")
def accept_challenge(
    duel_id: int,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Accept a pending challenge, select common unsolved problems, and enter READY_CHECK."""
    duel = db.query(Duel).filter(Duel.id == duel_id).first()
    if not duel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Duel not found.")

    try:
        updated = duel_engine.accept_duel(db, duel, user)
    except DuelEngineError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return _serialize_duel(updated)


@router.post("/{duel_id}/reject")
def reject_challenge(
    duel_id: int,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Decline a direct pending invitation."""
    duel_engine.expire_stale_duels(db)
    duel = db.query(Duel).filter(Duel.id == duel_id).first()
    if not duel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Duel not found.")
    if duel.status != "pending" or duel.opponent_id != user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot decline this challenge.")
    duel.status = "declined"
    db.commit()
    return _serialize_duel(duel)


@router.post("/{duel_id}/cancel")
def cancel_challenge(
    duel_id: int,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Allow the challenger to cancel a pending outgoing challenge."""
    duel_engine.expire_stale_duels(db)
    duel = db.query(Duel).filter(Duel.id == duel_id).first()
    if not duel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Duel not found.")
    if duel.status != "pending" or duel.challenger_id != user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot cancel this challenge.")
    duel.status = "cancelled"
    duel.cancel_reason = "Cancelled by challenger"
    db.commit()
    return _serialize_duel(duel)


@router.post("/{duel_id}/ready")
def ready_up(
    duel_id: int,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Press Ready during READY_CHECK; duel timer starts once both players are ready."""
    duel = db.query(Duel).filter(Duel.id == duel_id).first()
    if not duel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Duel not found.")
    try:
        updated = duel_engine.mark_player_ready(db, duel, user)
    except DuelEngineError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return _serialize_duel(updated)


@router.post("/{duel_id}/reroll")
def reroll_problem(
    duel_id: int,
    payload: RerollRequest,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Re-roll a LeetCode problem during READY_CHECK (max 2 per player)."""
    duel = db.query(Duel).filter(Duel.id == duel_id).first()
    if not duel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Duel not found.")
    try:
        updated = duel_engine.reroll_leetcode_problem(db, duel, user, payload.duel_problem_id)
    except DuelEngineError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return _serialize_duel(updated)


@router.post("/{duel_id}/give-up")
def give_up(
    duel_id: int,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Forfeit an active duel; opponent wins immediately."""
    duel = db.query(Duel).filter(Duel.id == duel_id).first()
    if not duel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Duel not found.")
    try:
        updated = duel_engine.give_up_duel(db, duel, user)
    except DuelEngineError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return _serialize_duel(updated, db=db)


@router.post("/{duel_id}/rematch", status_code=status.HTTP_201_CREATED)
def rematch_duel(
    duel_id: int,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Send a rematch invitation to the same opponent with the exact same duel settings."""
    old = db.query(Duel).filter(Duel.id == duel_id).first()
    if not old:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Duel not found.")
    if user.id not in (old.challenger_id, old.opponent_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only participants can request a rematch.")

    other = old.opponent if user.id == old.challenger_id else old.challenger
    if not other:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Original opponent not found.")

    try:
        new_duel = duel_engine.create_duel_challenge(
            db,
            user,
            opponent_username=other.username,
            is_open=False,
            platform=old.platform,
            problem_count=old.problem_count,
            cf_count=old.cf_count,
            lc_count=old.lc_count,
            cf_min_rating=old.cf_min_rating,
            cf_max_rating=old.cf_max_rating,
            cf_increasing_difficulty=old.cf_increasing_difficulty,
            cf_min_year=old.cf_min_year,
            lc_difficulties=json.loads(old.lc_difficulties_json or "[]"),
            include_tags=json.loads(old.include_tags_json or "[]"),
            exclude_tags=json.loads(old.exclude_tags_json or "[]"),
            duration_minutes=old.duration_minutes,
            is_rated=old.is_rated,
        )
    except DuelEngineError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return _serialize_duel(new_duel)
