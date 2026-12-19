"""Shared global Codeforces recentStatus poller and hourly check-on-request DB cleanup (no daemon)."""

from collections import defaultdict
from datetime import timedelta, timezone
import threading

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import utcnow
from app.models import (
    Duel,
    DuelProblem,
    GlobalSyncState,
    MatchmakingQueue,
    Notification,
    PasswordResetToken,
    RateLimitEvent,
    Room,
    RoomPlayerProblem,
    RoomProblem,
)
from app.services import codeforces_service
from app.services.codeforces_service import CodeforcesAPIError

GLOBAL_CF_RECENT_INTERVAL_SECONDS = 10
CLEANUP_INTERVAL_HOURS = 1
NOTIFICATION_RETENTION_DAYS = 30
RATE_LIMIT_RETENTION_DAYS = 1
MATCHMAKING_STALE_SECONDS = 15

# Prevent concurrent requests from hitting Codeforces problemset.recentStatus at the same time.
_global_cf_poll_lock = threading.Lock()
_cleanup_lock = threading.Lock()


def _utc_epoch(dt) -> int:
    return int(dt.replace(tzinfo=timezone.utc).timestamp())


def get_global_sync_state(db: Session) -> GlobalSyncState:
    """Return the singleton GlobalSyncState row, creating it if absent."""
    state = db.query(GlobalSyncState).filter(GlobalSyncState.key == "global").first()
    if state is None:
        state = GlobalSyncState(key="global", last_cf_submission_id=0, cf_high_traffic=False)
        db.add(state)
        db.commit()
        db.refresh(state)
    return state


def poll_global_cf_recent_submissions(db: Session, force: bool = False) -> tuple[str | None, bool]:
    """Poll Codeforces problemset.recentStatus(1000) at most once every 10s across ALL live matches.

    Returns (error_message_or_none, recent_window_may_miss_flag).
    """
    with _global_cf_poll_lock:
        state = get_global_sync_state(db)
        now = utcnow()

        if (
            not force
            and state.last_cf_recent_at is not None
            and (now - state.last_cf_recent_at) < timedelta(seconds=GLOBAL_CF_RECENT_INTERVAL_SECONDS)
        ):
            return state.last_cf_recent_error, bool(state.cf_high_traffic)

        live_rooms = (
            db.query(Room)
            .filter(Room.status == "LIVE", Room.cf_count > 0)
            .all()
        )
        live_duels = (
            db.query(Duel)
            .filter(Duel.status == "active", Duel.cf_count > 0)
            .all()
        )
        if not live_rooms and not live_duels:
            return None, False

        # Claim the 10s global slot before making the network request.
        state.last_cf_recent_at = now
        db.commit()

        try:
            recent_subs = codeforces_service.fetch_recent_status(count=1000)
        except CodeforcesAPIError as exc:
            err = f"Codeforces temporarily unavailable ({exc})"
            state.last_cf_recent_error = err[:250]
            state.cf_high_traffic = True
            db.commit()
            return state.last_cf_recent_error, True

        prev_last_id = int(state.last_cf_submission_id or 0)
        sub_ids = [int(s["id"]) for s in recent_subs if s.get("id") is not None]

        # Detect whether heavy Codeforces contest traffic pushed submissions out of the 1000-entry window.
        high_traffic = False
        if len(recent_subs) >= 1000 and sub_ids:
            min_seen_id = min(sub_ids)
            if prev_last_id > 0 and min_seen_id > prev_last_id + 1:
                high_traffic = True
            elif prev_last_id == 0:
                oldest_ts = min(int(s.get("creationTimeSeconds") or 0) for s in recent_subs)
                earliest_start = min(
                    [_utc_epoch(r.start_time) for r in live_rooms if r.start_time]
                    + [_utc_epoch(d.start_time) for d in live_duels if d.start_time],
                    default=oldest_ts,
                )
                if oldest_ts > earliest_start:
                    high_traffic = True

        # Build fast lookup maps across ALL live rooms and active duels keyed by (handle_lower, contestId, index).
        room_targets: dict[tuple[str, int, str], list[tuple[Room, object, RoomProblem, RoomPlayerProblem]]] = defaultdict(list)
        touched_rooms: dict[int, tuple[Room, list[RoomPlayerProblem]]] = {}

        for room in live_rooms:
            if not room.start_time or (not room.end_time and not room.no_time_limit):
                continue
            cf_probs = [p for p in room.problems if p.platform == "codeforces"]
            if not cf_probs:
                continue
            cell_rows = db.query(RoomPlayerProblem).filter(RoomPlayerProblem.room_id == room.id).all()
            cell_map = {(c.room_problem_id, c.user_id): c for c in cell_rows}
            touched_rooms[room.id] = (room, cell_rows)
            active_players = [rp for rp in room.players if not rp.gave_up and rp.user and rp.user.cf_handle]
            for prob in cf_probs:
                cid_str, idx_str = prob.problem_key.split(":", 1)
                cid = int(cid_str)
                for rp in active_players:
                    cell = cell_map.get((prob.id, rp.user_id))
                    if cell:
                        room_targets[(rp.user.cf_handle.lower(), cid, idx_str)].append((room, rp, prob, cell))

        duel_targets: dict[tuple[str, int, str], list[tuple[Duel, str, DuelProblem]]] = defaultdict(list)
        for duel in live_duels:
            if not duel.start_time or not duel.end_time:
                continue
            cf_probs = [p for p in duel.problems if p.platform == "codeforces"]
            if not cf_probs:
                continue
            players = []
            if duel.challenger and duel.challenger.cf_handle:
                players.append(("challenger", duel.challenger.cf_handle.lower()))
            if duel.opponent and duel.opponent.cf_handle:
                players.append(("opponent", duel.opponent.cf_handle.lower()))
            for dp in cf_probs:
                cid_str, idx_str = dp.problem_key.split(":", 1)
                cid = int(cid_str)
                for role_prefix, handle_lower in players:
                    duel_targets[(handle_lower, cid, idx_str)].append((duel, role_prefix, dp))

        # Single linear pass over unseen submissions only (skipping sub_id <= prev_last_id).
        max_seen_id = prev_last_id
        pending_testing_ids: list[int] = []

        for sub in recent_subs:
            raw_id = sub.get("id")
            sub_id = int(raw_id) if raw_id is not None else 0
            if raw_id is not None and sub_id <= prev_last_id:
                continue
            if sub_id > max_seen_id:
                max_seen_id = sub_id

            prob = sub.get("problem") or {}
            cid = prob.get("contestId")
            idx = prob.get("index")
            if not cid or not idx:
                continue
            cid_int = int(cid)
            idx_str = str(idx)

            members = (sub.get("author") or {}).get("members") or []
            if not members:
                continue

            verdict = sub.get("verdict")
            sub_ts = int(sub.get("creationTimeSeconds") or 0)

            for m in members:
                handle_lower = (m.get("handle") or "").lower()
                if not handle_lower:
                    continue
                lookup_key = (handle_lower, cid_int, idx_str)

                if lookup_key in room_targets and verdict in (None, "TESTING") and raw_id is not None:
                    pending_testing_ids.append(sub_id)
                if lookup_key in duel_targets and verdict in (None, "TESTING") and raw_id is not None:
                    pending_testing_ids.append(sub_id)

                if verdict in (None, "TESTING"):
                    continue

                for room, rp, _rprob, cell in room_targets.get(lookup_key, []):
                    start_ts = _utc_epoch(room.start_time)
                    end_ts = _utc_epoch(room.end_time) if room.end_time else None
                    if sub_ts < start_ts or (end_ts is not None and sub_ts > end_ts):
                        continue
                    solve_secs = max(0, sub_ts - start_ts)
                    if verdict == "OK":
                        if cell.status != "solved" or cell.solve_seconds is None or solve_secs < cell.solve_seconds:
                            cell.status = "solved"
                            cell.solve_seconds = solve_secs
                    elif cell.status != "solved":
                        cell.status = "attempted"

                for duel, role_prefix, dp in duel_targets.get(lookup_key, []):
                    start_ts = _utc_epoch(duel.start_time)
                    end_ts = _utc_epoch(duel.end_time)
                    if sub_ts < start_ts or sub_ts > end_ts:
                        continue
                    solve_secs = max(0, sub_ts - start_ts)
                    status_attr = f"{role_prefix}_status"
                    secs_attr = f"{role_prefix}_solve_seconds"
                    cur_status = getattr(dp, status_attr)
                    cur_secs = getattr(dp, secs_attr)
                    if verdict == "OK":
                        if cur_status != "solved" or cur_secs is None or solve_secs < cur_secs:
                            setattr(dp, status_attr, "solved")
                            setattr(dp, secs_attr, solve_secs)
                    elif cur_status != "solved":
                        setattr(dp, status_attr, "attempted")

        # Update totals for all live CF rooms whose cells may have changed.
        for room, cell_rows in touched_rooms.values():
            for rp in room.players:
                my_solved = [c for c in cell_rows if c.user_id == rp.user_id and c.status == "solved"]
                rp.total_solved = len(my_solved)
                rp.total_solve_seconds = sum(c.solve_seconds or 0 for c in my_solved)

        # Do not advance past an active participant's in-flight TESTING submission ID.
        safe_next_id = max_seen_id
        if pending_testing_ids:
            safe_next_id = max(prev_last_id, min(pending_testing_ids) - 1)

        state.last_cf_submission_id = safe_next_id
        state.last_cf_recent_error = None
        state.cf_high_traffic = high_traffic
        db.commit()
        return None, high_traffic


def run_periodic_cleanup(db: Session) -> dict:
    """Delete transient/expired data while preserving finished matches, Elo ratings, badges, and users."""
    now = utcnow()
    stale_mm_cutoff = now - timedelta(seconds=MATCHMAKING_STALE_SECONDS)
    notif_cutoff = now - timedelta(days=NOTIFICATION_RETENTION_DAYS)
    rl_cutoff = now - timedelta(days=RATE_LIMIT_RETENTION_DAYS)

    # 1. Expired/cancelled rooms (load ORM rows so cascade deletes RoomPlayer/RoomProblem cleanly).
    stale_rooms = (
        db.query(Room)
        .filter(
            or_(
                Room.status == "CANCELLED",
                (Room.status == "WAITING") & (Room.expires_at < now),
            )
        )
        .all()
    )
    rooms_deleted = len(stale_rooms)
    for r in stale_rooms:
        db.delete(r)

    # 2. Expired/cancelled/declined legacy invitations (never touch completed duels).
    stale_duels = (
        db.query(Duel)
        .filter(
            or_(
                Duel.status.in_(["cancelled", "declined", "expired"]),
                (Duel.status == "pending") & (Duel.invite_expires_at < now),
            )
        )
        .all()
    )
    duels_deleted = len(stale_duels)
    for d in stale_duels:
        db.delete(d)

    # 3. Stale Quick Match queue entries.
    mm_deleted = (
        db.query(MatchmakingQueue)
        .filter(MatchmakingQueue.last_polled_at < stale_mm_cutoff)
        .delete(synchronize_session=False)
    )

    # 4. Notifications older than 30 days.
    notifs_deleted = (
        db.query(Notification)
        .filter(Notification.created_at < notif_cutoff)
        .delete(synchronize_session=False)
    )

    # 5. Rate-limit / login failure logs older than 1 day.
    rl_deleted = (
        db.query(RateLimitEvent)
        .filter(RateLimitEvent.created_at < rl_cutoff)
        .delete(synchronize_session=False)
    )

    # 6. Used or expired password reset tokens.
    tokens_deleted = (
        db.query(PasswordResetToken)
        .filter(
            or_(
                PasswordResetToken.used == True,  # noqa: E712
                PasswordResetToken.expires_at < now,
            )
        )
        .delete(synchronize_session=False)
    )

    state = db.query(GlobalSyncState).filter(GlobalSyncState.key == "global").first()
    if state is None:
        state = GlobalSyncState(key="global")
        db.add(state)
    state.last_cleanup_at = now
    db.commit()

    return {
        "rooms_deleted": rooms_deleted,
        "duels_deleted": duels_deleted,
        "matchmaking_deleted": mm_deleted,
        "notifications_deleted": notifs_deleted,
        "rate_limits_deleted": rl_deleted,
        "reset_tokens_deleted": tokens_deleted,
    }


def maybe_run_hourly_cleanup(db: Session, force: bool = False) -> dict | None:
    """Run periodic cleanup at most once per hour when a request arrives."""
    with _cleanup_lock:
        state = get_global_sync_state(db)
        now = utcnow()
        if (
            not force
            and state.last_cleanup_at is not None
            and (now - state.last_cleanup_at) < timedelta(hours=CLEANUP_INTERVAL_HOURS)
        ):
            return None
        return run_periodic_cleanup(db)
