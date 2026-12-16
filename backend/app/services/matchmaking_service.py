"""Ranked 1v1 Quick Match matchmaking service with widening rating windows, problem count matching, and stale cleanup."""

from datetime import timedelta
import json

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import utcnow
from app.models import (
    CodeforcesProfileCache,
    MatchmakingQueue,
    Notification,
    Room,
    RoomPlayer,
    User,
)
from app.services import room_engine
from app.services.room_engine import RoomEngineError

QUEUE_STALE_SECONDS = 15
WINDOW_START = 100
WINDOW_STEP = 50
WINDOW_STEP_SECONDS = 15
WINDOW_MAX = 400


def current_rating_window(joined_at, now=None) -> int | None:
    """Compute widening rating tolerance: ±100 + 50 per 15s up to ±400, then None (any rating)."""
    ref = now or utcnow()
    elapsed = max(0.0, (ref - joined_at).total_seconds())
    steps = int(elapsed // WINDOW_STEP_SECONDS)
    window = WINDOW_START + steps * WINDOW_STEP
    if window > WINDOW_MAX:
        return None
    return window


def cleanup_stale_queue(db: Session) -> None:
    """Remove queued users who stopped polling for more than 15 seconds."""
    cutoff = utcnow() - timedelta(seconds=QUEUE_STALE_SECONDS)
    db.query(MatchmakingQueue).filter(MatchmakingQueue.last_polled_at < cutoff).delete(synchronize_session=False)
    db.commit()


def _blocked_repeated_rematch(db: Session, uid1: int, uid2: int) -> bool:
    """Prevent matching the exact same pair more than 3 times in a row within 1 hour."""
    cutoff = utcnow() - timedelta(hours=1)
    for primary_id, other_id in ((uid1, uid2), (uid2, uid1)):
        recent_rooms = (
            db.query(Room)
            .join(RoomPlayer, RoomPlayer.room_id == Room.id)
            .filter(
                Room.mode == "QUICK_MATCH",
                Room.created_at >= cutoff,
                RoomPlayer.user_id == primary_id,
            )
            .order_by(Room.created_at.desc(), Room.id.desc())
            .limit(3)
            .all()
        )
        if len(recent_rooms) < 3:
            continue
        if all(any(p.user_id == other_id for p in r.players) for r in recent_rooms):
            return True
    return False


def _rounded_cf_avg(db: Session, u1: User, u2: User) -> int:
    c1 = db.query(CodeforcesProfileCache).filter(CodeforcesProfileCache.user_id == u1.id).first()
    c2 = db.query(CodeforcesProfileCache).filter(CodeforcesProfileCache.user_id == u2.id).first()
    r1 = c1.rating if c1 and c1.rating else 1200
    r2 = c2.rating if c2 and c2.rating else 1200
    avg = (r1 + r2) / 2
    return max(800, min(3500, round(avg / 100) * 100))


def _create_matched_room(db: Session, u1: User, u2: User, platform: str, problem_count: int) -> Room:
    """Create a QUICK_MATCH Room for two matched players and enter READY_CHECK immediately."""
    now = utcnow()
    if platform == "codeforces":
        mid = _rounded_cf_avg(db, u1, u2)
        p_count, cf_cnt, lc_cnt = problem_count, problem_count, 0
        cf_min, cf_max = max(800, mid - 100), min(3500, mid + 100)
        lc_diffs = []
    elif platform == "leetcode":
        p_count, cf_cnt, lc_cnt = problem_count, 0, problem_count
        cf_min, cf_max = None, None
        lc_diffs = ["Medium"] * problem_count
    else:
        mid = _rounded_cf_avg(db, u1, u2)
        p_count = problem_count
        cf_cnt = 1 if problem_count == 2 else 2
        lc_cnt = 1
        cf_min, cf_max = max(800, mid - 100), min(3500, mid + 100)
        lc_diffs = ["Medium"]

    room = Room(
        code=room_engine.generate_room_code(db),
        host_id=u1.id,
        mode="QUICK_MATCH",
        max_players=2,
        is_public=False,
        platform=platform,
        problem_count=p_count,
        cf_count=cf_cnt,
        lc_count=lc_cnt,
        cf_min_rating=cf_min,
        cf_max_rating=cf_max,
        lc_difficulties_json=json.dumps(lc_diffs),
        include_tags_json="[]",
        exclude_tags_json="[]",
        duration_minutes=30,
        is_rated=True,
        status="WAITING",
        expires_at=now + timedelta(minutes=30),
    )
    db.add(room)
    db.flush()
    db.add(RoomPlayer(room_id=room.id, user_id=u1.id))
    db.add(RoomPlayer(room_id=room.id, user_id=u2.id))
    db.commit()
    db.refresh(room)

    room_engine.start_room_ready_check(db, room, actor=None)

    for uid, opp_name in ((u1.id, u2.username), (u2.id, u1.username)):
        db.add(
            Notification(
                user_id=uid,
                kind="duel_ready",
                title=f"Quick Match Found vs @{opp_name}!",
                body=f"Room {room.code} • {platform.upper()} • {p_count} problem(s) • Press Ready within 3 minutes.",
                link=f"/room/{room.code}",
            )
        )
    db.commit()
    db.refresh(room)
    return room


def _find_best_candidate(db: Session, my_entry: MatchmakingQueue, now) -> MatchmakingQueue | None:
    my_win = current_rating_window(my_entry.joined_at, now)
    others = (
        db.query(MatchmakingQueue)
        .filter(
            MatchmakingQueue.platform == my_entry.platform,
            MatchmakingQueue.problem_count == my_entry.problem_count,
            MatchmakingQueue.user_id != my_entry.user_id,
        )
        .all()
    )

    eligible: list[tuple[int, MatchmakingQueue]] = []
    for cand in others:
        diff = abs(cand.duel_rating - my_entry.duel_rating)
        cand_win = current_rating_window(cand.joined_at, now)
        if my_win is not None and diff > my_win:
            continue
        if cand_win is not None and diff > cand_win:
            continue
        if _blocked_repeated_rematch(db, my_entry.user_id, cand.user_id):
            continue
        eligible.append((diff, cand))

    if not eligible:
        return None
    eligible.sort(key=lambda item: (item[0], item[1].joined_at))
    return eligible[0][1]


def join_or_poll_queue(
    db: Session,
    user: User,
    platform: str | None = None,
    problem_count: int | None = None,
    create_if_missing: bool = True,
) -> dict:
    """Enter Quick Match queue or poll for a match; returns matched room_code or searching status."""
    room_engine.expire_stale_rooms(db)
    cleanup_stale_queue(db)

    existing_room = (
        db.query(Room)
        .join(RoomPlayer, RoomPlayer.room_id == Room.id)
        .filter(
            RoomPlayer.user_id == user.id,
            Room.mode == "QUICK_MATCH",
            Room.status.in_(["READY_CHECK", "LIVE"]),
        )
        .order_by(Room.id.desc())
        .first()
    )
    if existing_room:
        db.query(MatchmakingQueue).filter(MatchmakingQueue.user_id == user.id).delete()
        db.commit()
        return {"status": "matched", "room_code": existing_room.code}

    now = utcnow()
    entry = db.query(MatchmakingQueue).filter(MatchmakingQueue.user_id == user.id).first()

    if not entry:
        if not create_if_missing:
            return {"status": "idle"}
        if not platform or platform not in ("codeforces", "leetcode", "mix"):
            raise RoomEngineError("Platform must be codeforces, leetcode, or mix.")
        p_cnt = 1 if problem_count is None else problem_count
        if p_cnt not in (1, 2, 3):
            raise RoomEngineError("Quick Match problem count must be 1, 2, or 3.")
        if platform == "mix" and p_cnt < 2:
            raise RoomEngineError("Mix Quick Match requires 2 or 3 problems.")
        if room_engine.user_has_active_game(db, user.id):
            raise RoomEngineError("You are already in an active room or match.")
        room_engine.check_required_handles(user, platform)

        entry = MatchmakingQueue(
            user_id=user.id,
            platform=platform,
            problem_count=p_cnt,
            duel_rating=user.duel_rating,
            joined_at=now,
            last_polled_at=now,
        )
        db.add(entry)
        db.commit()
        db.refresh(entry)
    else:
        if create_if_missing and platform:
            p_cnt = entry.problem_count if problem_count is None else problem_count
            if p_cnt not in (1, 2, 3):
                raise RoomEngineError("Quick Match problem count must be 1, 2, or 3.")
            if platform == "mix" and p_cnt < 2:
                raise RoomEngineError("Mix Quick Match requires 2 or 3 problems.")
            if entry.platform != platform or entry.problem_count != p_cnt:
                room_engine.check_required_handles(user, platform)
                entry.platform = platform
                entry.problem_count = p_cnt
                entry.joined_at = now
        entry.last_polled_at = now
        entry.duel_rating = user.duel_rating
        db.commit()

    candidate = _find_best_candidate(db, entry, now)
    if candidate:
        opp = db.query(User).filter(User.id == candidate.user_id).first()
        if opp:
            room = _create_matched_room(db, user, opp, entry.platform, entry.problem_count)
            db.query(MatchmakingQueue).filter(
                or_(MatchmakingQueue.user_id == user.id, MatchmakingQueue.user_id == opp.id)
            ).delete(synchronize_session=False)
            db.commit()
            return {"status": "matched", "room_code": room.code}

    queue_count = (
        db.query(MatchmakingQueue)
        .filter(
            MatchmakingQueue.platform == entry.platform,
            MatchmakingQueue.problem_count == entry.problem_count,
        )
        .count()
    )
    elapsed_seconds = max(0, int((now - entry.joined_at).total_seconds()))
    win = current_rating_window(entry.joined_at, now)
    return {
        "status": "searching",
        "platform": entry.platform,
        "problem_count": entry.problem_count,
        "elapsed_seconds": elapsed_seconds,
        "queue_count": queue_count,
        "rating_window": win,
    }


def cancel_queue(db: Session, user: User) -> None:
    """Remove the user from the Quick Match queue."""
    db.query(MatchmakingQueue).filter(MatchmakingQueue.user_id == user.id).delete()
    db.commit()
