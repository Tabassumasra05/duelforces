"""Room endpoints: create, join by code, open rooms, lobby controls, ready check, re-roll, live & standings."""

import hashlib
import json

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_active_user
from app.models import Notification, Room, RoomPlayer, RoomPlayerProblem, UpsolveItem, User, UserBadge
from app.routers.users import to_public_user_out
from app.schemas import CreateRoomRequest, JoinRoomRequest, RoomRerollRequest, UpdateRoomSettingsRequest
from app.services import practice_service, room_engine
from app.services.room_engine import MAX_REROLLS_PER_PLAYER, RoomEngineError, SOLO_MAX_REROLLS

router = APIRouter(prefix="/api/rooms", tags=["rooms"])


def _error_response(exc: RoomEngineError, code: int = status.HTTP_400_BAD_REQUEST) -> JSONResponse:
    """Return error JSON including optional missing_platform so UI can render a Verify Now link."""
    body = {"detail": str(exc)}
    if exc.missing_platform:
        body["missing_platform"] = exc.missing_platform
    return JSONResponse(status_code=code, content=body)


def serialize_room(room: Room, db: Session, platform_error: str | None = None) -> dict:
    """Serialize a Room, its joined players, problems, and per-player problem statuses."""
    cell_rows = db.query(RoomPlayerProblem).filter(RoomPlayerProblem.room_id == room.id).all()
    cell_map = {(c.room_problem_id, c.user_id): c for c in cell_rows}

    ordered_players = sorted(
        room.players,
        key=lambda p: (
            p.final_rank if p.final_rank is not None else 999,
            1 if p.gave_up else 0,
            -p.total_solved,
            p.total_solve_seconds,
            p.joined_at,
        ),
    )

    new_badges = []
    if room.status == "FINISHED":
        rows = db.query(UserBadge).filter(UserBadge.room_id == room.id).order_by(UserBadge.id.asc()).all()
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
        "id": room.id,
        "code": room.code,
        "host_id": room.host_id,
        "host_username": room.host.username if room.host else None,
        "mode": room.mode,
        "max_players": room.max_players,
        "is_public": room.is_public,
        "platform": room.platform,
        "problem_count": room.problem_count,
        "cf_count": room.cf_count,
        "lc_count": room.lc_count,
        "cf_min_rating": room.cf_min_rating,
        "cf_max_rating": room.cf_max_rating,
        "cf_increasing_difficulty": room.cf_increasing_difficulty,
        "cf_min_year": room.cf_min_year,
        "lc_difficulties": json.loads(room.lc_difficulties_json or "[]"),
        "include_tags": json.loads(room.include_tags_json or "[]"),
        "exclude_tags": json.loads(room.exclude_tags_json or "[]"),
        "duration_minutes": room.duration_minutes,
        "no_time_limit": room.no_time_limit,
        "max_rerolls": SOLO_MAX_REROLLS if room.mode == "SOLO" else MAX_REROLLS_PER_PLAYER,
        "is_rated": room.is_rated,
        "status": room.status,
        "cancel_reason": room.cancel_reason,
        "invited_user_id": room.invited_user_id,
        "invited_username": room.invited_user.username if room.invited_user else None,
        "invite_expires_at": room.invite_expires_at,
        "expires_at": room.expires_at,
        "ready_deadline": room.ready_deadline,
        "start_time": room.start_time,
        "end_time": room.end_time,
        "completed_at": room.completed_at,
        "created_at": room.created_at,
        "platform_error": platform_error,
        "new_badges": new_badges,
        "new_personal_bests": json.loads(room.new_personal_bests_json or "[]"),
        "players": [
            {
                "user": to_public_user_out(rp.user).model_dump(),
                "is_host": rp.user_id == room.host_id,
                "is_ready": rp.is_ready,
                "rerolls_used": rp.rerolls_used,
                "gave_up": rp.gave_up,
                "total_solved": rp.total_solved,
                "total_solve_seconds": rp.total_solve_seconds,
                "final_rank": rp.final_rank,
                "rating_before": rp.rating_before,
                "rating_after": rp.rating_after,
                "joined_at": rp.joined_at,
            }
            for rp in ordered_players
        ],
        "problems": [
            {
                "id": prob.id,
                "position": prob.position,
                "platform": prob.platform,
                "problem_key": prob.problem_key,
                "title": prob.title,
                "difficulty_label": prob.difficulty_label,
                "url": prob.url,
                "statuses": {
                    str(rp.user_id): {
                        "status": cell_map[(prob.id, rp.user_id)].status if (prob.id, rp.user_id) in cell_map else "not_tried",
                        "solve_seconds": cell_map[(prob.id, rp.user_id)].solve_seconds if (prob.id, rp.user_id) in cell_map else None,
                    }
                    for rp in ordered_players
                },
            }
            for prob in room.problems
        ],
    }
    digest_source = {k: v for k, v in data.items() if k != "version"}
    data["version"] = hashlib.sha256(
        json.dumps(digest_source, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()[:16]
    return data


def _serialize_room_poll(
    room: Room,
    db: Session,
    *,
    platform_error: str | None = None,
    version: str | None = None,
    known_status: str | None = None,
) -> dict:
    """Return minimal delta payload when polling unchanged or live scoreboards, reducing server load."""
    data = serialize_room(room, db, platform_error=platform_error)
    current_version = data["version"]
    if version and version == current_version:
        return {"unchanged": True, "version": current_version}

    if version and known_status in ("LIVE", "FINALIZING") and room.status == known_status:
        return {
            "unchanged": False,
            "delta": True,
            "version": current_version,
            "status": room.status,
            "platform_error": platform_error,
            "players": [
                {
                    "user_id": p["user"]["id"],
                    "gave_up": p["gave_up"],
                    "total_solved": p["total_solved"],
                    "total_solve_seconds": p["total_solve_seconds"],
                    "final_rank": p["final_rank"],
                }
                for p in data["players"]
            ],
            "problem_statuses": {
                str(prob["id"]): prob["statuses"] for prob in data["problems"]
            },
        }

    return data


@router.get("/solo/defaults")
def get_solo_defaults(
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Return smart Solo Practice defaults & explanations tailored to the logged-in user's profile."""
    return practice_service.get_solo_smart_defaults(db, user)


@router.delete("/upsolve/{item_id}")
def delete_upsolve_item(
    item_id: int,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Manually remove an item from the logged-in user's Upsolve List."""
    item = db.query(UpsolveItem).filter(UpsolveItem.id == item_id, UpsolveItem.user_id == user.id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Upsolve item not found.")
    db.delete(item)
    db.commit()
    return {"message": "Removed from Upsolve List."}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_room(
    payload: CreateRoomRequest,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Create a DUEL, BATTLE, or SOLO room and return its 6-char join code."""
    try:
        room = room_engine.create_room(
            db,
            user,
            mode=payload.mode,
            max_players=payload.max_players,
            is_public=payload.is_public,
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
            no_time_limit=payload.no_time_limit,
            is_rated=payload.is_rated,
            invited_username=payload.invited_username,
        )
    except RoomEngineError as exc:
        return _error_response(exc)
    return serialize_room(room, db)


@router.get("/open")
def list_open_rooms(
    _: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    """List public WAITING multiplayer rooms open for anyone with required handles to join."""
    room_engine.expire_stale_rooms(db)
    rooms = (
        db.query(Room)
        .filter(Room.is_public == True, Room.status == "WAITING", Room.mode != "SOLO")  # noqa: E712
        .order_by(Room.created_at.desc())
        .limit(40)
        .all()
    )
    return [serialize_room(r, db) for r in rooms]


@router.get("/live")
def list_live_rooms(
    _: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    """List active multiplayer rooms available to spectate (never shows SOLO practice)."""
    room_engine.expire_stale_rooms(db)
    rooms = (
        db.query(Room)
        .filter(Room.status.in_(["READY_CHECK", "LIVE", "FINALIZING"]), Room.mode != "SOLO")
        .order_by(Room.created_at.desc())
        .limit(30)
        .all()
    )
    return [serialize_room(r, db) for r in rooms]


@router.get("/my")
def list_my_rooms(
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """List the user's active room, incoming Duel Room invites, and recent finished rooms."""
    room_engine.expire_stale_rooms(db)
    my_rooms = (
        db.query(Room)
        .join(RoomPlayer, RoomPlayer.room_id == Room.id)
        .filter(RoomPlayer.user_id == user.id)
        .order_by(Room.created_at.desc())
        .limit(30)
        .all()
    )
    incoming_invites = (
        db.query(Room)
        .filter(Room.invited_user_id == user.id, Room.status == "WAITING")
        .order_by(Room.created_at.desc())
        .all()
    )

    active = [serialize_room(r, db) for r in my_rooms if r.status in ("WAITING", "READY_CHECK", "LIVE", "FINALIZING")]
    finished = [serialize_room(r, db) for r in my_rooms if r.status in ("FINISHED", "CANCELLED")]
    invites = [
        serialize_room(r, db)
        for r in incoming_invites
        if not any(p.user_id == user.id for p in r.players)
    ]
    return {"active": active, "incoming_invites": invites, "history": finished}


@router.post("/join")
def join_room(
    payload: JoinRoomRequest,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Join a room using its 6-character code (case-insensitive)."""
    try:
        room = room_engine.join_room_by_code(db, user, payload.code)
    except RoomEngineError as exc:
        return _error_response(exc)
    return serialize_room(room, db)


@router.get("/{code}")
def get_room_detail(
    code: str,
    version: str | None = Query(default=None),
    known_status: str | None = Query(default=None),
    _: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Fetch room state (lobby or live) and run check-on-request progress updates."""
    room = db.query(Room).filter(Room.code == code.strip().upper()).first()
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found.")

    platform_error = room_engine.check_room_progress(db, room)
    return _serialize_room_poll(
        room,
        db,
        platform_error=platform_error,
        version=version,
        known_status=known_status,
    )


@router.post("/{code}/players/{username}/refresh")
def refresh_room_player(
    code: str,
    username: str,
    _: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Quick single-player CF/LC check (limited to once per 20 seconds per player)."""
    room = db.query(Room).filter(Room.code == code.strip().upper()).first()
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found.")
    try:
        updated, err = room_engine.refresh_single_player(db, room, username)
    except RoomEngineError as exc:
        return _error_response(exc)
    return serialize_room(updated, db, platform_error=err)


@router.put("/{code}/settings")
def update_settings(
    code: str,
    payload: UpdateRoomSettingsRequest,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Update room settings in WAITING lobby (host only)."""
    room = db.query(Room).filter(Room.code == code.strip().upper()).first()
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found.")
    try:
        updated = room_engine.update_room_settings(
            db,
            room,
            user,
            is_public=payload.is_public,
            max_players=payload.max_players,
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
    except RoomEngineError as exc:
        return _error_response(exc)
    return serialize_room(updated, db)


@router.post("/{code}/leave")
def leave_room(
    code: str,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Leave a WAITING or READY_CHECK room."""
    room = db.query(Room).filter(Room.code == code.strip().upper()).first()
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found.")
    try:
        updated = room_engine.leave_room(db, room, user)
    except RoomEngineError as exc:
        return _error_response(exc)
    return serialize_room(updated, db)


@router.post("/{code}/kick/{username}")
def kick_player(
    code: str,
    username: str,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Host removes a player from a WAITING lobby."""
    room = db.query(Room).filter(Room.code == code.strip().upper()).first()
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found.")
    try:
        updated = room_engine.kick_player(db, room, user, username)
    except RoomEngineError as exc:
        return _error_response(exc)
    return serialize_room(updated, db)


@router.post("/{code}/start")
def start_room(
    code: str,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Host starts the room: selects problems unsolved by all players and enters READY_CHECK."""
    room = db.query(Room).filter(Room.code == code.strip().upper()).first()
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found.")
    try:
        updated = room_engine.start_room_ready_check(db, room, actor=user)
    except RoomEngineError as exc:
        return _error_response(exc)
    return serialize_room(updated, db)


@router.post("/{code}/ready")
def ready_room(
    code: str,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Mark yourself Ready during READY_CHECK."""
    room = db.query(Room).filter(Room.code == code.strip().upper()).first()
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found.")
    try:
        updated = room_engine.mark_player_ready(db, room, user)
    except RoomEngineError as exc:
        return _error_response(exc)
    return serialize_room(updated, db)


@router.post("/{code}/reroll")
def reroll_room(
    code: str,
    payload: RoomRerollRequest,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Re-roll a LeetCode problem during READY_CHECK (max 2 per player)."""
    room = db.query(Room).filter(Room.code == code.strip().upper()).first()
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found.")
    try:
        updated = room_engine.reroll_room_leetcode_problem(db, room, user, payload.room_problem_id)
    except RoomEngineError as exc:
        return _error_response(exc)
    return serialize_room(updated, db)


@router.post("/{code}/give-up")
def give_up_room(
    code: str,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Give up during a LIVE room match."""
    room = db.query(Room).filter(Room.code == code.strip().upper()).first()
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found.")
    try:
        updated = room_engine.give_up_room(db, room, user)
    except RoomEngineError as exc:
        return _error_response(exc)
    return serialize_room(updated, db)


@router.post("/{code}/decline-invite")
def decline_room_invite(
    code: str,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Invited player declines a Duel Room invite, notifying the host."""
    room = db.query(Room).filter(Room.code == code.strip().upper()).first()
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found.")
    if room.invited_user_id != user.id or room.status != "WAITING":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No active invite for you on this room.")

    room.status = "CANCELLED"
    room.cancel_reason = f"@{user.username} declined the invitation"
    db.add(
        Notification(
            user_id=room.host_id,
            kind="invite_declined",
            title=f"@{user.username} declined your Duel Room invite",
            body=f"Room {room.code} was cancelled.",
            link=f"/room/{room.code}",
        )
    )
    db.commit()
    return serialize_room(room, db)


@router.post("/{code}/rematch", status_code=status.HTTP_201_CREATED)
def rematch_room(
    code: str,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Send a Duel Room rematch invite to the same opponent with identical match settings."""
    room = db.query(Room).filter(Room.code == code.strip().upper()).first()
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found.")
    try:
        new_room = room_engine.create_room_rematch(db, room, user)
    except RoomEngineError as exc:
        return _error_response(exc)
    return serialize_room(new_room, db)
