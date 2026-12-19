"""Room game engine: 6-char codes, lobby management, multi-player problem exclusion, ready check, ICPC scoring, pairwise Elo."""

from datetime import timedelta, timezone
import json
import random
import secrets

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import utcnow
from app.models import (
    CodeforcesProblem,
    Duel,
    DuelRatingHistory,
    LeetCodeProblem,
    MatchmakingQueue,
    Notification,
    Room,
    RoomPlayer,
    RoomPlayerProblem,
    RoomProblem,
    User,
)
from app.services import codeforces_service, leetcode_service, live_sync_service, practice_service
from app.services.codeforces_service import CodeforcesAPIError
from app.services.leetcode_service import LeetCodeAPIError

# Alphabet omits confusing characters (0, O, 1, I).
ROOM_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
ROOM_LOBBY_EXPIRY_MINUTES = 30
INVITE_EXPIRY_MINUTES = 10
READY_CHECK_MINUTES = 3
LIVE_CHECK_INTERVAL_SECONDS = 10
CF_FALLBACK_INTERVAL_SECONDS = 30
QUICK_REFRESH_COOLDOWN_SECONDS = 20
FINALIZE_SYNC_PLAYER_LIMIT = 4
FINALIZE_BATCH_SIZE = 2
POST_END_API_GRACE_MINUTES = 30
MAX_REROLLS_PER_PLAYER = 2
SOLO_MAX_REROLLS = 3
VALID_LC_DIFFS = {"Easy", "Medium", "Hard"}


class RoomEngineError(Exception):
    """Raised when room validation, join, start, or state update fails."""

    def __init__(self, message: str, missing_platform: str | None = None) -> None:
        super().__init__(message)
        self.missing_platform = missing_platform


def _utc_epoch(dt) -> int:
    return int(dt.replace(tzinfo=timezone.utc).timestamp())


def generate_room_code(db: Session) -> str:
    """Generate a unique 6-character uppercase room code avoiding confusing 0/O/1/I."""
    for _ in range(25):
        code = "".join(secrets.choice(ROOM_CODE_ALPHABET) for _ in range(6))
        if not db.query(Room.id).filter(Room.code == code).first():
            return code
    raise RoomEngineError("Could not allocate a unique room code. Please try again.")


def user_has_active_game(db: Session, user_id: int) -> bool:
    """Return True if user is currently in any active Room, legacy Duel, or MatchmakingQueue."""
    active_room = (
        db.query(Room.id)
        .join(RoomPlayer, RoomPlayer.room_id == Room.id)
        .filter(
            RoomPlayer.user_id == user_id,
            Room.status.in_(["WAITING", "READY_CHECK", "LIVE", "FINALIZING"]),
        )
        .first()
    )
    if active_room is not None:
        return True

    active_duel = (
        db.query(Duel.id)
        .filter(
            Duel.status.in_(["ready_check", "active", "finalizing"]),
            or_(Duel.challenger_id == user_id, Duel.opponent_id == user_id),
        )
        .first()
    )
    return active_duel is not None


def check_required_handles(user: User, platform: str) -> None:
    """Raise RoomEngineError with missing_platform if user lacks verified handles for platform."""
    need_cf = platform in ("codeforces", "mix") and not user.cf_handle
    need_lc = platform in ("leetcode", "mix") and not user.lc_username
    if need_cf and need_lc:
        raise RoomEngineError(
            "You need verified Codeforces and LeetCode handles for Mix mode.",
            missing_platform="both",
        )
    if need_cf:
        raise RoomEngineError(
            "You need a verified Codeforces handle to join this game.",
            missing_platform="codeforces",
        )
    if need_lc:
        raise RoomEngineError(
            "You need a verified LeetCode username to join this game.",
            missing_platform="leetcode",
        )


def _validate_room_settings(
    *,
    mode: str,
    max_players: int,
    platform: str,
    problem_count: int,
    cf_count: int,
    lc_count: int,
    cf_min_rating: int | None,
    cf_max_rating: int | None,
    cf_increasing_difficulty: bool,
    cf_min_year: int | None,
    lc_difficulties: list[str],
    duration_minutes: int,
    no_time_limit: bool = False,
) -> tuple[int, int, int | None, int | None, bool, int | None, list[str]]:
    if mode not in ("DUEL", "BATTLE", "QUICK_MATCH", "SOLO"):
        raise RoomEngineError("Mode must be DUEL, BATTLE, QUICK_MATCH, or SOLO.")
    if mode == "SOLO":
        max_players = 1
    elif mode in ("DUEL", "QUICK_MATCH") and max_players != 2:
        max_players = 2
    if mode == "BATTLE" and (max_players < 3 or max_players > 10):
        raise RoomEngineError("Battle Room max players must be between 3 and 10.")

    if no_time_limit and mode != "SOLO":
        raise RoomEngineError("No time limit is only supported in Solo Practice.")

    if platform not in ("codeforces", "leetcode", "mix"):
        raise RoomEngineError("Platform must be codeforces, leetcode, or mix.")
    if not isinstance(problem_count, int) or problem_count < 1 or problem_count > 6:
        raise RoomEngineError("Number of problems must be a whole number between 1 and 6.")
    if not no_time_limit:
        if not isinstance(duration_minutes, int) or duration_minutes < 10 or duration_minutes > 180:
            raise RoomEngineError("Duration must be a whole number between 10 and 180 minutes.")

    if platform == "codeforces":
        cf_count, lc_count = problem_count, 0
    elif platform == "leetcode":
        cf_count, lc_count = 0, problem_count
    else:
        if problem_count < 2:
            raise RoomEngineError("Mix requires at least 2 problems (choose 2 to 6).")
        if cf_count < 1 or lc_count < 1 or (cf_count + lc_count) != problem_count:
            raise RoomEngineError("For Mix, CF + LC counts must each be >= 1 and sum to total.")

    if cf_count > 0:
        min_r = 800 if cf_min_rating is None else cf_min_rating
        max_r = 1600 if cf_max_rating is None else cf_max_rating
        if min_r < 800 or max_r > 3500 or min_r > max_r or min_r % 100 != 0 or max_r % 100 != 0:
            raise RoomEngineError("Codeforces rating range must be 800-3500 in steps of 100, with min <= max.")
        cf_min_rating, cf_max_rating = min_r, max_r
    else:
        cf_min_rating, cf_max_rating = None, None
        cf_increasing_difficulty = False
        cf_min_year = None

    if lc_count > 0:
        if not lc_difficulties:
            lc_difficulties = (["Easy", "Medium", "Hard"] * 2)[:lc_count]
        if len(lc_difficulties) != lc_count or any(d not in VALID_LC_DIFFS for d in lc_difficulties):
            raise RoomEngineError("Provide Easy, Medium, or Hard difficulty for each LeetCode problem.")
    else:
        lc_difficulties = []

    return cf_count, lc_count, cf_min_rating, cf_max_rating, cf_increasing_difficulty, cf_min_year, lc_difficulties


def expire_stale_rooms(db: Session) -> None:
    """Check-on-request expiration for 30m idle lobbies, 10m invites, and 3m ready checks."""
    now = utcnow()

    # 1. Expire WAITING lobbies and unstarted SOLO review rooms not started within 30 minutes.
    db.query(Room).filter(
        ((Room.status == "WAITING") | ((Room.mode == "SOLO") & (Room.status == "READY_CHECK"))),
        Room.expires_at < now,
    ).update(
        {"status": "CANCELLED", "cancel_reason": "Room expired after 30 minutes without starting"},
        synchronize_session=False,
    )

    # 2. Expire direct Duel Room invitations after 10 minutes if opponent never joined.
    expired_invites = (
        db.query(Room)
        .filter(
            Room.status == "WAITING",
            Room.invited_user_id.isnot(None),
            Room.invite_expires_at.isnot(None),
            Room.invite_expires_at < now,
        )
        .all()
    )
    for r in expired_invites:
        if len(r.players) < 2:
            r.status = "CANCELLED"
            r.cancel_reason = "Invitation expired after 10 minutes"

    # 3. Resolve multiplayer READY_CHECK rooms past 3-minute deadline: remove unready players, start if enough remain.
    timed_out_ready = (
        db.query(Room)
        .filter(
            Room.mode != "SOLO",
            Room.status == "READY_CHECK",
            Room.ready_deadline.isnot(None),
            Room.ready_deadline < now,
        )
        .all()
    )
    for room in timed_out_ready:
        ready_players = [p for p in room.players if p.is_ready]
        unready_players = [p for p in room.players if not p.is_ready]
        for up in unready_players:
            db.query(RoomPlayerProblem).filter(
                RoomPlayerProblem.room_id == room.id,
                RoomPlayerProblem.user_id == up.user_id,
            ).delete(synchronize_session=False)
            db.delete(up)
        db.flush()

        min_needed = 2 if room.mode in ("DUEL", "QUICK_MATCH") else 3
        if len(ready_players) >= min_needed:
            ready_players.sort(key=lambda p: p.joined_at)
            if not any(p.user_id == room.host_id for p in ready_players):
                room.host_id = ready_players[0].user_id
            room.status = "LIVE"
            room.start_time = now
            room.end_time = now + timedelta(minutes=room.duration_minutes)
        else:
            room.status = "CANCELLED"
            room.cancel_reason = "Not enough players pressed Ready within 3 minutes"

    db.commit()


def create_room(
    db: Session,
    host: User,
    *,
    mode: str,
    max_players: int,
    is_public: bool,
    platform: str,
    problem_count: int,
    cf_count: int,
    lc_count: int,
    cf_min_rating: int | None,
    cf_max_rating: int | None,
    cf_increasing_difficulty: bool,
    cf_min_year: int | None,
    lc_difficulties: list[str],
    include_tags: list[str] | None,
    exclude_tags: list[str],
    duration_minutes: int | None,
    no_time_limit: bool = False,
    is_rated: bool = True,
    invited_username: str | None = None,
) -> Room:
    """Create a DUEL, BATTLE, or SOLO room (SOLO picks problems right away for pre-start review)."""
    expire_stale_rooms(db)
    if user_has_active_game(db, host.id):
        raise RoomEngineError("You are already in an active room or match. Finish or leave it first.")

    check_required_handles(host, platform)

    resolved_include_tags = list(include_tags or [])
    if mode == "SOLO":
        defaults = practice_service.get_solo_smart_defaults(db, host)
        if cf_min_rating is None:
            cf_min_rating = defaults["cf_min_rating"]
        if cf_max_rating is None:
            cf_max_rating = (
                defaults["cf_increasing_max_rating"]
                if cf_increasing_difficulty
                else defaults["cf_max_rating"]
            )
        if include_tags is None:
            resolved_include_tags = defaults["include_tags"]
        if platform in ("leetcode", "mix") and not lc_difficulties:
            needed_lc = lc_count if platform == "mix" and lc_count > 0 else problem_count
            lc_difficulties = defaults["lc_difficulties"][:needed_lc]
        if no_time_limit:
            duration_minutes = 0
        elif duration_minutes is None:
            duration_minutes = defaults["duration_minutes"]
        max_players = 1
        is_public = False
        is_rated = False
    else:
        if duration_minutes is None:
            duration_minutes = 30

    (
        cf_count,
        lc_count,
        cf_min_rating,
        cf_max_rating,
        cf_increasing_difficulty,
        cf_min_year,
        lc_difficulties,
    ) = _validate_room_settings(
        mode=mode,
        max_players=max_players,
        platform=platform,
        problem_count=problem_count,
        cf_count=cf_count,
        lc_count=lc_count,
        cf_min_rating=cf_min_rating,
        cf_max_rating=cf_max_rating,
        cf_increasing_difficulty=cf_increasing_difficulty,
        cf_min_year=cf_min_year,
        lc_difficulties=lc_difficulties,
        duration_minutes=duration_minutes,
        no_time_limit=no_time_limit,
    )

    invited_user: User | None = None
    if invited_username and invited_username.strip():
        if mode != "DUEL":
            raise RoomEngineError("Direct invitations are only supported for Duel Rooms.")
        invited_user = (
            db.query(User)
            .filter(User.username == invited_username.strip().lower(), User.is_verified == True)  # noqa: E712
            .first()
        )
        if not invited_user:
            raise RoomEngineError("Invited player not found.")
        if invited_user.id == host.id:
            raise RoomEngineError("You cannot invite yourself.")
        if invited_user.is_banned:
            raise RoomEngineError("This player is banned.")
        check_required_handles(invited_user, platform)

    now = utcnow()
    room = Room(
        code=generate_room_code(db),
        host_id=host.id,
        mode=mode,
        max_players=1 if mode == "SOLO" else (2 if mode == "DUEL" else max_players),
        is_public=False if (invited_user or mode == "SOLO") else is_public,
        platform=platform,
        problem_count=problem_count,
        cf_count=cf_count,
        lc_count=lc_count,
        cf_min_rating=cf_min_rating,
        cf_max_rating=cf_max_rating,
        cf_increasing_difficulty=cf_increasing_difficulty,
        cf_min_year=cf_min_year,
        lc_difficulties_json=json.dumps(lc_difficulties),
        include_tags_json=json.dumps([t.strip().lower() for t in resolved_include_tags if t.strip()]),
        exclude_tags_json=json.dumps([t.strip().lower() for t in exclude_tags if t.strip()]),
        duration_minutes=duration_minutes,
        no_time_limit=no_time_limit,
        is_rated=False if mode == "SOLO" else is_rated,
        status="WAITING",
        invited_user_id=invited_user.id if invited_user else None,
        invite_expires_at=(now + timedelta(minutes=INVITE_EXPIRY_MINUTES)) if invited_user else None,
        expires_at=now + timedelta(minutes=ROOM_LOBBY_EXPIRY_MINUTES),
    )
    db.add(room)
    db.flush()

    db.add(RoomPlayer(room_id=room.id, user_id=host.id))
    # Remove from matchmaking queue if they were queued.
    db.query(MatchmakingQueue).filter(MatchmakingQueue.user_id == host.id).delete()

    if invited_user is not None:
        db.add(
            Notification(
                user_id=invited_user.id,
                kind="invite",
                title=f"Duel Room Invite from @{host.username}",
                body=f"Room {room.code} • {platform.upper()} • {problem_count} problem(s) • {duration_minutes}m",
                link=f"/room/{room.code}",
            )
        )

    db.commit()
    db.refresh(room)

    # For SOLO practice, select problems right away so player can review/re-roll before starting timer.
    if mode == "SOLO":
        try:
            _select_problems_and_enter_ready_check(db, room)
        except Exception:
            db.delete(room)
            db.commit()
            raise

    return room


def join_room_by_code(db: Session, user: User, raw_code: str) -> Room:
    """Join an existing WAITING room by its 6-character code (case-insensitive)."""
    expire_stale_rooms(db)
    code = raw_code.strip().upper()
    room = db.query(Room).filter(Room.code == code).first()
    if not room:
        raise RoomEngineError(f"Room '{code}' not found.")

    # Already inside this room -> idempotent success.
    if any(p.user_id == user.id for p in room.players):
        return room

    if room.status != "WAITING":
        raise RoomEngineError(f"Room {code} is no longer accepting players (status: {room.status}).")
    if len(room.players) >= room.max_players:
        raise RoomEngineError(f"Room {code} is already full.")
    if user_has_active_game(db, user.id):
        raise RoomEngineError("You are already in another active room or match.")

    check_required_handles(user, room.platform)

    db.add(RoomPlayer(room_id=room.id, user_id=user.id))
    db.query(MatchmakingQueue).filter(MatchmakingQueue.user_id == user.id).delete()
    db.commit()
    db.refresh(room)
    return room


def leave_room(db: Session, room: Room, user: User) -> Room:
    """Leave a room; if host leaves, transfer host to next player or cancel if empty."""
    expire_stale_rooms(db)
    db.refresh(room)

    rp = next((p for p in room.players if p.user_id == user.id), None)
    if not rp:
        raise RoomEngineError("You are not in this room.")
    if room.status not in ("WAITING", "READY_CHECK"):
        raise RoomEngineError("Cannot leave a live or finished game. Use Give Up instead.")

    db.query(RoomPlayerProblem).filter(
        RoomPlayerProblem.room_id == room.id,
        RoomPlayerProblem.user_id == user.id,
    ).delete(synchronize_session=False)
    db.delete(rp)
    db.flush()
    db.refresh(room)

    remaining = sorted(room.players, key=lambda p: p.joined_at)
    if not remaining:
        room.status = "CANCELLED"
        room.cancel_reason = "All players left the room"
    else:
        if room.host_id == user.id:
            room.host_id = remaining[0].user_id
        # If in READY_CHECK and too few players remain, cancel cleanly.
        min_needed = 2 if room.mode in ("DUEL", "QUICK_MATCH") else 3
        if room.status == "READY_CHECK" and len(remaining) < min_needed:
            room.status = "CANCELLED"
            room.cancel_reason = "Not enough players remained in Ready Check"

    db.commit()
    db.refresh(room)
    return room


def kick_player(db: Session, room: Room, host: User, target_username: str) -> Room:
    """Allow host to remove a player from a WAITING lobby."""
    expire_stale_rooms(db)
    db.refresh(room)

    if room.host_id != host.id:
        raise RoomEngineError("Only the host can kick players.")
    if room.status != "WAITING":
        raise RoomEngineError("Players can only be kicked while waiting in the lobby.")

    target = next((p for p in room.players if p.user.username == target_username.strip().lower()), None)
    if not target:
        raise RoomEngineError("Player is not in this room.")
    if target.user_id == host.id:
        raise RoomEngineError("Host cannot kick themselves.")

    db.delete(target)
    db.commit()
    db.refresh(room)
    return room


def update_room_settings(
    db: Session,
    room: Room,
    host: User,
    *,
    is_public: bool,
    platform: str,
    problem_count: int,
    cf_count: int,
    lc_count: int,
    cf_min_rating: int | None,
    cf_max_rating: int | None,
    cf_increasing_difficulty: bool,
    cf_min_year: int | None,
    lc_difficulties: list[str],
    include_tags: list[str],
    exclude_tags: list[str],
    duration_minutes: int,
    is_rated: bool,
    max_players: int | None = None,
) -> Room:
    """Allow host to update room settings while WAITING."""
    expire_stale_rooms(db)
    db.refresh(room)

    if room.host_id != host.id:
        raise RoomEngineError("Only the host can change room settings.")
    if room.status != "WAITING":
        raise RoomEngineError("Settings can only be changed while waiting in the lobby.")

    target_max = room.max_players if max_players is None else max_players
    if room.mode == "BATTLE" and target_max < len(room.players):
        raise RoomEngineError("Max players cannot be less than currently joined players.")

    (
        cf_count,
        lc_count,
        cf_min_rating,
        cf_max_rating,
        cf_increasing_difficulty,
        cf_min_year,
        lc_difficulties,
    ) = _validate_room_settings(
        mode=room.mode,
        max_players=target_max,
        platform=platform,
        problem_count=problem_count,
        cf_count=cf_count,
        lc_count=lc_count,
        cf_min_rating=cf_min_rating,
        cf_max_rating=cf_max_rating,
        cf_increasing_difficulty=cf_increasing_difficulty,
        cf_min_year=cf_min_year,
        lc_difficulties=lc_difficulties,
        duration_minutes=duration_minutes,
    )

    # Ensure every currently joined player still meets the new platform handle requirements.
    for rp in room.players:
        check_required_handles(rp.user, platform)

    room.is_public = is_public
    room.max_players = 2 if room.mode == "DUEL" else target_max
    room.platform = platform
    room.problem_count = problem_count
    room.cf_count = cf_count
    room.lc_count = lc_count
    room.cf_min_rating = cf_min_rating
    room.cf_max_rating = cf_max_rating
    room.cf_increasing_difficulty = cf_increasing_difficulty
    room.cf_min_year = cf_min_year
    room.lc_difficulties_json = json.dumps(lc_difficulties)
    room.include_tags_json = json.dumps([t.strip().lower() for t in include_tags if t.strip()])
    room.exclude_tags_json = json.dumps([t.strip().lower() for t in exclude_tags if t.strip()])
    room.duration_minutes = duration_minutes
    room.is_rated = is_rated
    db.commit()
    db.refresh(room)
    return room


def _matches_tags(tags_list: list[str], include_tags: list[str], exclude_tags: list[str]) -> bool:
    lowered = {t.lower() for t in tags_list}
    if exclude_tags and any(t in lowered for t in exclude_tags):
        return False
    if include_tags and not any(t in lowered for t in include_tags):
        return False
    return True


def _pick_cf_for_players(
    db: Session,
    room: Room,
    players: list[User],
    include_tags: list[str],
    exclude_tags: list[str],
    count_override: int | None = None,
    already_picked_cf: set[tuple[int, str]] | None = None,
    rating_bounds_override: tuple[int, int] | None = None,
) -> list[dict]:
    """Select CF problems unsolved and unattempted by ANY player in the room (main problemset only)."""
    try:
        codeforces_service.ensure_cf_problemset_cached(db)
        excluded: set[tuple[int, str]] = set(already_picked_cf or set())
        for u in players:
            solved, attempted = codeforces_service.get_cf_solved_and_attempted(u.cf_handle)
            excluded |= solved | attempted
    except CodeforcesAPIError as exc:
        raise RoomEngineError(f"Could not fetch Codeforces history: {exc}") from exc

    min_r_filter, max_r_filter = rating_bounds_override or (room.cf_min_rating, room.cf_max_rating)
    needed_count = count_override if count_override is not None else room.cf_count

    query = db.query(CodeforcesProblem).filter(
        CodeforcesProblem.rating >= min_r_filter,
        CodeforcesProblem.rating <= max_r_filter,
    )
    if room.cf_min_year is not None:
        query = query.filter(CodeforcesProblem.contest_year.isnot(None), CodeforcesProblem.contest_year > room.cf_min_year)

    candidates = []
    for p in query.all():
        if (p.contest_id, p.problem_index) in excluded:
            continue
        tags = json.loads(p.tags_json or "[]")
        if not _matches_tags(tags, include_tags, exclude_tags):
            continue
        candidates.append(p)

    if len(candidates) < needed_count:
        raise RoomEngineError(
            f"Only {len(candidates)} matching unsolved Codeforces problem(s) found for all players, need {needed_count}. "
            "Try widening the rating range or removing tags."
        )

    if room.cf_increasing_difficulty and needed_count > 1:
        min_r = min_r_filter or 800
        max_r = max_r_filter or 3500
        picked = codeforces_service.pick_cf_increasing_spread(candidates, needed_count, min_r, max_r)
    else:
        picked = random.sample(candidates, needed_count)

    return [
        {
            "platform": "codeforces",
            "problem_key": f"{p.contest_id}:{p.problem_index}",
            "title": p.name,
            "difficulty_label": str(p.rating or "Unrated"),
            "url": f"https://codeforces.com/problemset/problem/{p.contest_id}/{p.problem_index}",
        }
        for p in picked
    ]


def _pick_lc_for_players(
    db: Session,
    lc_difficulties: list[str],
    include_tags: list[str],
    exclude_tags: list[str],
    players: list[User],
    already_picked_slugs: set[str] | None = None,
) -> list[dict]:
    """Select non-paid LeetCode problems excluding recent ACs of ANY player in the room."""
    try:
        leetcode_service.ensure_lc_problemset_cached(db)
        excluded_slugs: set[str] = set(already_picked_slugs or set())
        for u in players:
            for item in leetcode_service.fetch_lc_recent_ac_slugs(u.lc_username):
                excluded_slugs.add(item["slug"])
    except LeetCodeAPIError as exc:
        raise RoomEngineError(f"Could not fetch LeetCode history: {exc}") from exc

    all_free = db.query(LeetCodeProblem).filter(LeetCodeProblem.is_paid_only == False).all()  # noqa: E712
    picked_rows = []
    for diff in lc_difficulties:
        pool = []
        for p in all_free:
            if p.difficulty != diff or p.slug in excluded_slugs:
                continue
            tags = json.loads(p.tags_json or "[]")
            if not _matches_tags(tags, include_tags, exclude_tags):
                continue
            pool.append(p)
        if not pool:
            raise RoomEngineError(f"Not enough matching non-paid LeetCode {diff} problems found for all players.")
        choice = random.choice(pool)
        excluded_slugs.add(choice.slug)
        picked_rows.append(choice)

    return [
        {
            "platform": "leetcode",
            "problem_key": p.slug,
            "title": p.title,
            "difficulty_label": p.difficulty,
            "url": f"https://leetcode.com/problems/{p.slug}/",
        }
        for p in picked_rows
    ]


def _select_problems_and_enter_ready_check(db: Session, room: Room) -> Room:
    """Shared problem-selection helper used when starting a multiplayer room or creating SOLO practice."""
    players = [rp.user for rp in room.players]
    for u in players:
        check_required_handles(u, room.platform)

    include_tags = json.loads(room.include_tags_json or "[]")
    exclude_tags = json.loads(room.exclude_tags_json or "[]")
    lc_diffs = json.loads(room.lc_difficulties_json or "[]")

    selected: list[dict] = []
    if room.cf_count > 0:
        selected.extend(_pick_cf_for_players(db, room, players, include_tags, exclude_tags))
    if room.lc_count > 0:
        selected.extend(_pick_lc_for_players(db, lc_diffs, include_tags, exclude_tags, players))

    db.query(RoomPlayerProblem).filter(RoomPlayerProblem.room_id == room.id).delete(synchronize_session=False)
    db.query(RoomProblem).filter(RoomProblem.room_id == room.id).delete(synchronize_session=False)
    db.flush()

    for pos, item in enumerate(selected):
        rp_prob = RoomProblem(
            room_id=room.id,
            position=pos,
            platform=item["platform"],
            problem_key=item["problem_key"],
            title=item["title"],
            difficulty_label=item["difficulty_label"],
            url=item["url"],
        )
        db.add(rp_prob)
        db.flush()
        for rp in room.players:
            db.add(
                RoomPlayerProblem(
                    room_id=room.id,
                    room_problem_id=rp_prob.id,
                    user_id=rp.user_id,
                    status="not_tried",
                )
            )

    for rp in room.players:
        rp.is_ready = False

    room.status = "READY_CHECK"
    room.ready_deadline = None if room.mode == "SOLO" else (utcnow() + timedelta(minutes=READY_CHECK_MINUTES))
    db.commit()
    db.refresh(room)
    return room


def start_room_ready_check(db: Session, room: Room, actor: User | None = None) -> Room:
    """Select common unsolved problems for all players in the room and enter READY_CHECK."""
    expire_stale_rooms(db)
    db.refresh(room)

    if actor is not None and room.host_id != actor.id:
        raise RoomEngineError("Only the host can start the room.")
    if room.status != "WAITING":
        raise RoomEngineError(f"Room cannot be started from status {room.status}.")

    min_needed = 1 if room.mode == "SOLO" else (2 if room.mode in ("DUEL", "QUICK_MATCH") else 3)
    if len(room.players) < min_needed:
        raise RoomEngineError(f"{room.mode.title()} requires at least {min_needed} players to start.")

    return _select_problems_and_enter_ready_check(db, room)


def mark_player_ready(db: Session, room: Room, user: User) -> Room:
    """Mark a player ready during READY_CHECK; starts LIVE when all joined players are ready."""
    expire_stale_rooms(db)
    db.refresh(room)

    if room.status != "READY_CHECK":
        raise RoomEngineError(f"Room is not in Ready Check (status: {room.status}).")
    rp = next((p for p in room.players if p.user_id == user.id), None)
    if not rp:
        raise RoomEngineError("Only joined players can press Ready.")

    rp.is_ready = True
    if all(p.is_ready for p in room.players):
        now = utcnow()
        room.status = "LIVE"
        room.start_time = now
        room.end_time = None if room.no_time_limit else (now + timedelta(minutes=room.duration_minutes))

    db.commit()
    db.refresh(room)
    return room


def reroll_room_leetcode_problem(db: Session, room: Room, user: User, room_problem_id: int) -> Room:
    """Re-roll a problem before starting (SOLO: max 3 for CF & LC; multiplayer: max 2 for LC only)."""
    expire_stale_rooms(db)
    db.refresh(room)

    if room.status != "READY_CHECK":
        raise RoomEngineError("Problems can only be re-rolled before starting.")
    rp = next((p for p in room.players if p.user_id == user.id), None)
    if not rp:
        raise RoomEngineError("Only joined players can re-roll problems.")

    max_rerolls = SOLO_MAX_REROLLS if room.mode == "SOLO" else MAX_REROLLS_PER_PLAYER
    if rp.rerolls_used >= max_rerolls:
        raise RoomEngineError(f"You have used all {max_rerolls} re-rolls for this session.")

    prob = db.query(RoomProblem).filter(RoomProblem.id == room_problem_id, RoomProblem.room_id == room.id).first()
    if not prob:
        raise RoomEngineError("Problem not found in this room.")
    if room.mode != "SOLO" and prob.platform != "leetcode":
        raise RoomEngineError("Only LeetCode problems can be re-rolled in multiplayer games.")

    players = [p.user for p in room.players]
    include_tags = json.loads(room.include_tags_json or "[]")
    exclude_tags = json.loads(room.exclude_tags_json or "[]")

    if prob.platform == "codeforces":
        existing_cf_keys = {
            (int(p.problem_key.split(":", 1)[0]), p.problem_key.split(":", 1)[1])
            for p in room.problems
            if p.platform == "codeforces" and ":" in p.problem_key
        }
        replacement = _pick_cf_for_players(
            db,
            room,
            players,
            include_tags,
            exclude_tags,
            count_override=1,
            already_picked_cf=existing_cf_keys,
        )[0]
    else:
        existing_lc_slugs = {p.problem_key for p in room.problems if p.platform == "leetcode"}
        replacement = _pick_lc_for_players(
            db,
            [prob.difficulty_label],
            include_tags,
            exclude_tags,
            players,
            already_picked_slugs=existing_lc_slugs,
        )[0]

    prob.problem_key = replacement["problem_key"]
    prob.title = replacement["title"]
    prob.difficulty_label = replacement["difficulty_label"]
    prob.url = replacement["url"]

    rp.rerolls_used += 1
    for p in room.players:
        p.is_ready = False

    db.commit()
    db.refresh(room)
    return room


def _compute_rankings_and_elo(db: Session, room: Room) -> None:
    """Rank players (solved desc, solve time asc; gave_up at bottom) and apply pairwise Elo."""
    players = list(room.players)
    if not players:
        return

    # Sort: active/finished players before gave_up; more solved better; lower solve_seconds better.
    ordered = sorted(
        players,
        key=lambda p: (1 if p.gave_up else 0, -p.total_solved, p.total_solve_seconds, p.joined_at),
    )

    # Assign dense/standard competition ranks (ties get equal rank).
    for idx, rp in enumerate(ordered):
        if idx == 0:
            rp.final_rank = 1
        else:
            prev = ordered[idx - 1]
            if (rp.gave_up == prev.gave_up) and (rp.total_solved == prev.total_solved) and (rp.total_solve_seconds == prev.total_solve_seconds):
                rp.final_rank = prev.final_rank
            else:
                rp.final_rank = idx + 1

    n = len(ordered)
    pre_ratings = {rp.user_id: rp.user.duel_rating for rp in ordered}
    pre_played = {rp.user_id: rp.user.duels_played for rp in ordered}

    # First-place tie vs solo win detection
    rank_ones = [rp for rp in ordered if rp.final_rank == 1]
    is_top_tie = len(rank_ones) > 1

    for rp in ordered:
        u = rp.user
        rp.rating_before = pre_ratings[u.id]
        u.duels_played += 1

        if is_top_tie and rp.final_rank == 1:
            u.duel_draws += 1
            u.current_streak = 0
        elif rp.final_rank == 1:
            u.duel_wins += 1
            u.current_streak += 1
            u.best_streak = max(u.best_streak, u.current_streak)
        else:
            u.duel_losses += 1
            u.current_streak = 0

    if room.is_rated and n >= 2:
        # Pairwise Elo scaled by 1/(N-1); reduces cleanly to standard 1v1 Elo when N=2.
        for rp_i in ordered:
            u_i = rp_i.user
            r_i = pre_ratings[u_i.id]
            k_i = 32 if pre_played[u_i.id] < 10 else 24
            total_delta = 0.0
            for rp_j in ordered:
                if rp_j.user_id == rp_i.user_id:
                    continue
                r_j = pre_ratings[rp_j.user_id]
                e_ij = 1.0 / (1.0 + 10.0 ** ((r_j - r_i) / 400.0))
                if rp_i.final_rank < rp_j.final_rank:
                    s_ij = 1.0
                elif rp_i.final_rank == rp_j.final_rank:
                    s_ij = 0.5
                else:
                    s_ij = 0.0
                total_delta += k_i * (s_ij - e_ij) / (n - 1)

            delta = round(total_delta)
            rp_i.rating_after = r_i + delta
            u_i.duel_rating = r_i + delta
            db.add(
                DuelRatingHistory(
                    user_id=u_i.id,
                    room_id=room.id,
                    rating=u_i.duel_rating,
                    delta=delta,
                )
            )
    else:
        for rp in ordered:
            rp.rating_after = rp.rating_before


def finalize_room(db: Session, room: Room) -> None:
    """Finish a LIVE room, compute rankings & Elo (or Solo Practice PBs & upsolve list), and evaluate badges."""
    if room.status == "FINISHED":
        return

    room.status = "FINISHED"
    room.completed_at = utcnow()

    if room.mode == "SOLO":
        # Solo practice is unrated: never alter Elo, duel W/L/D, or duel streaks.
        for rp in room.players:
            rp.final_rank = 1
            practice_service.record_solo_outcomes(db, room, rp)
        db.commit()
        db.refresh(room)
        from app.services import badges_service
        for rp in room.players:
            badges_service.evaluate_badges_for_user(db, rp.user, triggering_room=room)
        return

    _compute_rankings_and_elo(db, room)

    winners = [p.user.username for p in room.players if p.final_rank == 1]
    summary = (
        f"Draw between {', '.join('@' + w for w in winners)}"
        if len(winners) > 1
        else f"@{winners[0]} finished #1!" if winners else "Match finished."
    )
    for rp in room.players:
        db.add(
            Notification(
                user_id=rp.user_id,
                kind="duel_result",
                title=f"{room.mode.replace('_', ' ').title()} ({room.code}) Finished",
                body=summary,
                link=f"/room/{room.code}",
            )
        )

    db.commit()
    db.refresh(room)

    from app.services import badges_service
    for rp in room.players:
        badges_service.evaluate_badges_for_user(db, rp.user, triggering_room=room)


def _should_end_room(room: Room, active_players: list[RoomPlayer], now) -> bool:
    """1v1 ends on first full solve; BATTLE waits for all; SOLO ends when all solved or time expires."""
    if room.end_time and now >= room.end_time:
        return True
    if room.mode == "SOLO":
        rp = active_players[0] if active_players else None
        return rp is not None and rp.total_solved >= room.problem_count
    if len(active_players) <= 1:
        return True
    if room.mode in ("DUEL", "QUICK_MATCH"):
        return any(p.total_solved >= room.problem_count for p in active_players)
    return bool(active_players) and all(p.total_solved >= room.problem_count for p in active_players)


def create_room_rematch(db: Session, old_room: Room, requester: User) -> Room:
    """Send a Duel Room rematch invite OR start a fresh Solo Practice session with identical settings."""
    if old_room.status != "FINISHED":
        raise RoomEngineError("Rematch is only available after the session finishes.")

    if old_room.mode == "SOLO":
        if old_room.host_id != requester.id:
            raise RoomEngineError("Only the session owner can practice again.")
        return create_room(
            db,
            requester,
            mode="SOLO",
            max_players=1,
            is_public=False,
            platform=old_room.platform,
            problem_count=old_room.problem_count,
            cf_count=old_room.cf_count,
            lc_count=old_room.lc_count,
            cf_min_rating=old_room.cf_min_rating,
            cf_max_rating=old_room.cf_max_rating,
            cf_increasing_difficulty=old_room.cf_increasing_difficulty,
            cf_min_year=old_room.cf_min_year,
            lc_difficulties=json.loads(old_room.lc_difficulties_json or "[]"),
            include_tags=json.loads(old_room.include_tags_json or "[]"),
            exclude_tags=json.loads(old_room.exclude_tags_json or "[]"),
            duration_minutes=old_room.duration_minutes,
            no_time_limit=old_room.no_time_limit,
            is_rated=False,
        )

    if old_room.mode not in ("DUEL", "QUICK_MATCH") or len(old_room.players) != 2:
        raise RoomEngineError("Rematch is only supported for 1v1 matches.")

    in_match = any(p.user_id == requester.id for p in old_room.players)
    if not in_match:
        raise RoomEngineError("Only match participants can request a rematch.")

    other_rp = next((p for p in old_room.players if p.user_id != requester.id), None)
    if not other_rp or not other_rp.user:
        raise RoomEngineError("Original opponent not found.")

    return create_room(
        db,
        requester,
        mode="DUEL",
        max_players=2,
        is_public=False,
        platform=old_room.platform,
        problem_count=old_room.problem_count,
        cf_count=old_room.cf_count,
        lc_count=old_room.lc_count,
        cf_min_rating=old_room.cf_min_rating,
        cf_max_rating=old_room.cf_max_rating,
        cf_increasing_difficulty=old_room.cf_increasing_difficulty,
        cf_min_year=old_room.cf_min_year,
        lc_difficulties=json.loads(old_room.lc_difficulties_json or "[]"),
        include_tags=json.loads(old_room.include_tags_json or "[]"),
        exclude_tags=json.loads(old_room.exclude_tags_json or "[]"),
        duration_minutes=old_room.duration_minutes,
        is_rated=old_room.is_rated,
        invited_username=other_rp.user.username,
    )


def give_up_room(db: Session, room: Room, user: User) -> Room:
    """Forfeit from a LIVE multiplayer room, or finish early in Solo Practice (saving solved PBs & upsolves)."""
    if room.status != "LIVE":
        raise RoomEngineError("You can only finish early while a session is live.")
    rp = next((p for p in room.players if p.user_id == user.id), None)
    if not rp:
        raise RoomEngineError("Only participants can end this session.")

    if room.mode == "SOLO":
        rp.final_verified = True
        finalize_room(db, room)
        return room

    if rp.gave_up:
        raise RoomEngineError("You have already given up.")

    rp.gave_up = True
    db.commit()

    active_players = [p for p in room.players if not p.gave_up]
    if _should_end_room(room, active_players, utcnow()):
        finalize_room(db, room)
    else:
        db.refresh(room)
    return room


def _apply_submissions_to_room_players(
    db: Session,
    room: Room,
    target_players: list[RoomPlayer],
    cf_subs: dict[int, list[dict]] | None = None,
    lc_acs: dict[int, list[dict]] | None = None,
) -> None:
    """Update RoomPlayerProblem cells & player totals from CF/LC submissions using exact timestamps."""
    start_ts = _utc_epoch(room.start_time)
    end_ts = _utc_epoch(room.end_time) if room.end_time else None
    cell_rows = db.query(RoomPlayerProblem).filter(RoomPlayerProblem.room_id == room.id).all()
    cell_map = {(c.room_problem_id, c.user_id): c for c in cell_rows}

    for prob in room.problems:
        for rp in target_players:
            cell = cell_map.get((prob.id, rp.user_id))
            if not cell:
                continue
            if prob.platform == "codeforces" and cf_subs is not None and rp.user_id in cf_subs:
                cid_str, idx_str = prob.problem_key.split(":", 1)
                cid = int(cid_str)
                earliest_ac: int | None = None
                has_attempt = False
                for sub in cf_subs[rp.user_id]:
                    ts = int(sub.get("creationTimeSeconds") or 0)
                    if ts < start_ts or (end_ts is not None and ts > end_ts):
                        continue
                    s_prob = sub.get("problem") or {}
                    if s_prob.get("contestId") == cid and str(s_prob.get("index")) == idx_str:
                        if sub.get("verdict") == "OK":
                            if earliest_ac is None or ts < earliest_ac:
                                earliest_ac = ts
                        elif sub.get("verdict") not in (None, "TESTING"):
                            has_attempt = True
                if earliest_ac is not None:
                    solve_secs = max(0, earliest_ac - start_ts)
                    if cell.status != "solved" or cell.solve_seconds is None or solve_secs < cell.solve_seconds:
                        cell.status = "solved"
                        cell.solve_seconds = solve_secs
                elif has_attempt and cell.status != "solved":
                    cell.status = "attempted"
            elif prob.platform == "leetcode" and lc_acs is not None and rp.user_id in lc_acs:
                earliest_ac = None
                for item in lc_acs[rp.user_id]:
                    ts = int(item.get("timestamp") or 0)
                    if ts < start_ts or (end_ts is not None and ts > end_ts):
                        continue
                    if item.get("slug") == prob.problem_key:
                        if earliest_ac is None or ts < earliest_ac:
                            earliest_ac = ts
                if earliest_ac is not None:
                    solve_secs = max(0, earliest_ac - start_ts)
                    if cell.status != "solved" or cell.solve_seconds is None or solve_secs < cell.solve_seconds:
                        cell.status = "solved"
                        cell.solve_seconds = solve_secs

    for rp in room.players:
        my_cells = [c for c in cell_rows if c.user_id == rp.user_id and c.status == "solved"]
        rp.total_solved = len(my_cells)
        rp.total_solve_seconds = sum(c.solve_seconds or 0 for c in my_cells)

    db.commit()
    db.refresh(room)


def _verify_single_room_player(db: Session, room: Room, rp: RoomPlayer, cf_count: int = 20) -> None:
    """Fetch only one player's recent CF/LC submissions and apply timestamp scoring to the room."""
    has_cf = any(p.platform == "codeforces" for p in room.problems)
    has_lc = any(p.platform == "leetcode" for p in room.problems)
    cf_subs: dict[int, list[dict]] | None = None
    lc_acs: dict[int, list[dict]] | None = None

    if has_cf and rp.user and rp.user.cf_handle:
        cf_subs = {rp.user_id: codeforces_service.fetch_user_status(rp.user.cf_handle, count=cf_count)}
    if has_lc and rp.user and rp.user.lc_username:
        lc_acs = {rp.user_id: leetcode_service.fetch_lc_recent_ac_slugs(rp.user.lc_username)}

    _apply_submissions_to_room_players(db, room, [rp], cf_subs=cf_subs, lc_acs=lc_acs)


def _enter_finalizing(db: Session, room: Room) -> None:
    """Transition LIVE -> FINALIZING so final per-player verification runs before scoring Elo."""
    if room.status in ("FINALIZING", "FINISHED", "CANCELLED"):
        return
    room.status = "FINALIZING"
    for rp in room.players:
        # Forfeited players do not need extra API verification.
        rp.final_verified = bool(rp.gave_up)
    db.commit()
    db.refresh(room)


def _process_finalizing_room_queue(db: Session, focus_room: Room) -> str | None:
    """Run final per-player verification before finalizing results, batching when many games end at once."""
    db.refresh(focus_room)
    if focus_room.status != "FINALIZING":
        return None

    pending_room_players = (
        db.query(RoomPlayer)
        .join(Room, Room.id == RoomPlayer.room_id)
        .filter(
            Room.status == "FINALIZING",
            RoomPlayer.gave_up == False,  # noqa: E712
            RoomPlayer.final_verified == False,  # noqa: E712
        )
        .order_by(Room.end_time.asc(), Room.id.asc(), RoomPlayer.id.asc())
        .all()
    )
    pending_duel_checks = (
        db.query(Duel)
        .filter(Duel.status == "finalizing")
        .count()
    ) * 2
    total_queued = len(pending_room_players) + pending_duel_checks

    # If queue is small, finish all unverified active players of focus_room in one shot.
    if total_queued <= FINALIZE_SYNC_PLAYER_LIMIT:
        targets = [p for p in focus_room.players if not p.gave_up and not p.final_verified]
    else:
        # Many games ended together (or large Battle Room): process FIFO batch across queued games.
        focus_targets = [p for p in pending_room_players if p.room_id == focus_room.id][:FINALIZE_BATCH_SIZE]
        other_targets = [p for p in pending_room_players if p.room_id != focus_room.id]
        targets = (other_targets[:1] + focus_targets)[:FINALIZE_BATCH_SIZE] if other_targets else focus_targets

    now = utcnow()
    touched_room_ids: set[int] = set()
    for rp in targets:
        target_room = rp.room
        try:
            _verify_single_room_player(db, target_room, rp, cf_count=25)
            rp.final_verified = True
            db.commit()
            touched_room_ids.add(target_room.id)
        except CodeforcesAPIError as exc:
            if target_room.end_time and now > target_room.end_time + timedelta(minutes=POST_END_API_GRACE_MINUTES):
                target_room.status = "CANCELLED"
                target_room.cancel_reason = "Platform API unreachable 30 minutes after end time"
                db.commit()
                return None
            return f"Codeforces temporarily unavailable ({exc})"
        except LeetCodeAPIError:
            if target_room.end_time and now > target_room.end_time + timedelta(minutes=POST_END_API_GRACE_MINUTES):
                target_room.status = "CANCELLED"
                target_room.cancel_reason = "Platform API unreachable 30 minutes after end time"
                db.commit()
                return None
            return "LeetCode temporarily unavailable"

    touched_room_ids.add(focus_room.id)
    for rid in touched_room_ids:
        r = db.query(Room).filter(Room.id == rid).first()
        if not r or r.status != "FINALIZING":
            continue
        remaining = [p for p in r.players if not p.gave_up and not p.final_verified]
        if not remaining:
            finalize_room(db, r)

    db.refresh(focus_room)
    return None


def refresh_single_player(db: Session, room: Room, username: str) -> tuple[Room, str | None]:
    """Quick per-player check (user.status count=20), limited to once per 20s per player."""
    expire_stale_rooms(db)
    db.refresh(room)

    if room.status not in ("LIVE", "FINALIZING") or not room.start_time or (not room.end_time and not room.no_time_limit):
        raise RoomEngineError("Player refresh is only available while a match is live.")

    target_name = username.strip().lower()
    rp = next((p for p in room.players if p.user and p.user.username.lower() == target_name), None)
    if not rp:
        raise RoomEngineError("Player not found in this room.")
    if rp.gave_up:
        return room, None

    now = utcnow()
    if (
        rp.last_quick_checked_at is not None
        and (now - rp.last_quick_checked_at) < timedelta(seconds=QUICK_REFRESH_COOLDOWN_SECONDS)
    ):
        return room, None

    rp.last_quick_checked_at = now
    db.commit()

    fetch_err: str | None = None
    try:
        _verify_single_room_player(db, room, rp, cf_count=20)
        if room.status == "FINALIZING":
            rp.final_verified = True
            db.commit()
    except CodeforcesAPIError as exc:
        fetch_err = f"Codeforces temporarily unavailable ({exc})"
    except LeetCodeAPIError:
        fetch_err = "LeetCode temporarily unavailable"

    active_players = [p for p in room.players if not p.gave_up]
    if room.status == "LIVE" and _should_end_room(room, active_players, now):
        _enter_finalizing(db, room)
        err2 = _process_finalizing_room_queue(db, room)
        if err2:
            fetch_err = err2
    elif room.status == "FINALIZING":
        err2 = _process_finalizing_room_queue(db, room)
        if err2:
            fetch_err = err2

    db.refresh(room)
    return room, fetch_err


def check_room_progress(db: Session, room: Room, force: bool = False) -> str | None:
    """Check-on-request: shared 10s CF recentStatus poller, 30s CF fallback, LC check, and queued finalization."""
    expire_stale_rooms(db)
    db.refresh(room)

    if room.status == "FINALIZING":
        return _process_finalizing_room_queue(db, room)

    if room.status != "LIVE" or not room.start_time or (not room.end_time and not room.no_time_limit):
        return None

    now = utcnow()
    has_cf = any(p.platform == "codeforces" for p in room.problems)
    has_lc = any(p.platform == "leetcode" for p in room.problems)
    active_players = [p for p in room.players if not p.gave_up]
    fetch_error: str | None = None

    # 1. Shared global CF poller (1 call per 10s across ALL live duels and battle rooms).
    cf_high_traffic = False
    if has_cf:
        recent_err, cf_high_traffic = live_sync_service.poll_global_cf_recent_submissions(db, force=force)
        db.refresh(room)
        if recent_err:
            fetch_error = recent_err

        # 2. 30s per-player fallback only if recentStatus failed or heavy CF traffic wrapped past 1000 rows.
        fallback_due = (
            room.last_cf_fallback_at is None
            or (now - room.last_cf_fallback_at) >= timedelta(seconds=CF_FALLBACK_INTERVAL_SECONDS)
        )
        if (cf_high_traffic or recent_err is not None) and fallback_due:
            room.last_cf_fallback_at = now
            db.commit()
            cell_rows = db.query(RoomPlayerProblem).filter(RoomPlayerProblem.room_id == room.id).all()
            cf_prob_ids = {p.id for p in room.problems if p.platform == "codeforces"}
            cf_subs: dict[int, list[dict]] = {}
            try:
                for rp in active_players:
                    needs_cf = any(
                        c.user_id == rp.user_id and c.room_problem_id in cf_prob_ids and c.status != "solved"
                        for c in cell_rows
                    )
                    if needs_cf and rp.user and rp.user.cf_handle:
                        cf_subs[rp.user_id] = codeforces_service.fetch_user_status(rp.user.cf_handle, count=20)
                if cf_subs:
                    _apply_submissions_to_room_players(db, room, active_players, cf_subs=cf_subs)
                fetch_error = None
            except CodeforcesAPIError as exc:
                fetch_error = f"Codeforces temporarily unavailable ({exc})"

    # 3. LeetCode check (max once every 10s per room).
    lc_due = (
        force
        or room.last_checked_at is None
        or (now - room.last_checked_at) >= timedelta(seconds=LIVE_CHECK_INTERVAL_SECONDS)
    )
    if has_lc and lc_due:
        room.last_checked_at = now
        db.commit()
        lc_acs: dict[int, list[dict]] = {}
        try:
            for rp in active_players:
                if rp.user and rp.user.lc_username:
                    lc_acs[rp.user_id] = leetcode_service.fetch_lc_recent_ac_slugs(rp.user.lc_username)
            if lc_acs:
                _apply_submissions_to_room_players(db, room, active_players, lc_acs=lc_acs)
        except LeetCodeAPIError:
            fetch_error = "LeetCode temporarily unavailable"

    if fetch_error is not None and room.end_time and now > room.end_time + timedelta(minutes=POST_END_API_GRACE_MINUTES):
        room.status = "CANCELLED"
        room.cancel_reason = "Platform API unreachable 30 minutes after end time"
        db.commit()
        return fetch_error

    active_players = [p for p in room.players if not p.gave_up]
    if _should_end_room(room, active_players, now):
        _enter_finalizing(db, room)
        final_err = _process_finalizing_room_queue(db, room)
        return final_err or fetch_error

    return fetch_error
