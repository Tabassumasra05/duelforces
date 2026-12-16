"""Core Duel Engine: validation, problem selection, ready check, re-roll, check-on-request scoring, and Elo."""

from datetime import timedelta, timezone
import json
import random

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import utcnow
from app.models import (
    CodeforcesProblem,
    Duel,
    DuelProblem,
    DuelRatingHistory,
    LeetCodeProblem,
    Notification,
    User,
)
from app.services import badges_service, codeforces_service, leetcode_service, live_sync_service
from app.services.codeforces_service import CodeforcesAPIError
from app.services.leetcode_service import LeetCodeAPIError

INVITE_EXPIRY_MINUTES = 10
READY_CHECK_MINUTES = 3
DUEL_CHECK_INTERVAL_SECONDS = 10
CF_FALLBACK_INTERVAL_SECONDS = 30
QUICK_REFRESH_COOLDOWN_SECONDS = 20
FINALIZE_SYNC_PLAYER_LIMIT = 4
FINALIZE_BATCH_SIZE = 2
POST_END_API_GRACE_MINUTES = 30
MAX_PENDING_OUTGOING = 5
MAX_REROLLS_PER_PLAYER = 2
VALID_LC_DIFFS = {"Easy", "Medium", "Hard"}


class DuelEngineError(Exception):
    """Raised when duel validation, problem selection, or state transition fails."""


def _utc_epoch(dt) -> int:
    """Convert naive UTC datetime to integer Unix epoch seconds."""
    return int(dt.replace(tzinfo=timezone.utc).timestamp())


def expire_stale_duels(db: Session) -> None:
    """Check-on-request cleanup for expired invitations and timed-out ready checks."""
    now = utcnow()
    db.query(Duel).filter(
        Duel.status == "pending",
        Duel.invite_expires_at < now,
    ).update({"status": "expired"}, synchronize_session=False)

    db.query(Duel).filter(
        Duel.status == "ready_check",
        Duel.ready_deadline < now,
    ).update(
        {
            "status": "cancelled",
            "cancel_reason": "Ready check timed out (3 minutes)",
        },
        synchronize_session=False,
    )
    db.commit()


def user_has_active_duel(db: Session, user_id: int) -> bool:
    """Return True if the player is currently in an active duel or room."""
    from app.models import Room, RoomPlayer
    in_room = (
        db.query(Room.id)
        .join(RoomPlayer, RoomPlayer.room_id == Room.id)
        .filter(RoomPlayer.user_id == user_id, Room.status.in_(["WAITING", "READY_CHECK", "LIVE", "FINALIZING"]))
        .first()
        is not None
    )
    if in_room:
        return True
    return (
        db.query(Duel)
        .filter(
            Duel.status.in_(["ready_check", "active", "finalizing"]),
            or_(Duel.challenger_id == user_id, Duel.opponent_id == user_id),
        )
        .first()
        is not None
    )


def count_pending_outgoing(db: Session, user_id: int) -> int:
    """Count active (non-expired) outgoing pending invitations created by user."""
    return (
        db.query(Duel)
        .filter(
            Duel.challenger_id == user_id,
            Duel.status == "pending",
            Duel.invite_expires_at >= utcnow(),
        )
        .count()
    )


def validate_player_platforms(user: User, platform: str) -> None:
    """Ensure a student has verified all platform handles required by the duel."""
    if platform in ("codeforces", "mix") and not user.cf_handle:
        raise DuelEngineError(f"@{user.username} must link a verified Codeforces handle first.")
    if platform in ("leetcode", "mix") and not user.lc_username:
        raise DuelEngineError(f"@{user.username} must link a verified LeetCode username first.")


def create_duel_challenge(
    db: Session,
    challenger: User,
    *,
    opponent_username: str | None,
    is_open: bool,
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
) -> Duel:
    """Validate duel settings & user limits, then create a pending invitation or open challenge."""
    expire_stale_duels(db)

    if platform not in ("codeforces", "leetcode", "mix"):
        raise DuelEngineError("Platform must be 'codeforces', 'leetcode', or 'mix'.")
    if not isinstance(problem_count, int) or problem_count < 1 or problem_count > 6:
        raise DuelEngineError("Number of problems must be a whole number between 1 and 6.")
    if not isinstance(duration_minutes, int) or duration_minutes < 10 or duration_minutes > 180:
        raise DuelEngineError("Duration must be a whole number between 10 and 180 minutes.")

    if user_has_active_duel(db, challenger.id):
        raise DuelEngineError("You already have an active duel. Finish it before starting another.")
    if count_pending_outgoing(db, challenger.id) >= MAX_PENDING_OUTGOING:
        raise DuelEngineError("You can have at most 5 pending outgoing challenges at once.")

    validate_player_platforms(challenger, platform)

    # Normalize platform problem split
    if platform == "codeforces":
        cf_count, lc_count = problem_count, 0
    elif platform == "leetcode":
        cf_count, lc_count = 0, problem_count
    else:
        if problem_count < 2:
            raise DuelEngineError("Mix duels require at least 2 problems (choose 2 to 6).")
        if cf_count < 1 or lc_count < 1 or (cf_count + lc_count) != problem_count:
            raise DuelEngineError("For Mix duels, CF + LC problem counts must each be >= 1 and sum to total.")

    if cf_count > 0:
        min_r = 800 if cf_min_rating is None else cf_min_rating
        max_r = 1600 if cf_max_rating is None else cf_max_rating
        if min_r < 800 or max_r > 3500 or min_r > max_r or min_r % 100 != 0 or max_r % 100 != 0:
            raise DuelEngineError("Codeforces rating range must be 800-3500 in steps of 100, with min <= max.")
        cf_min_rating, cf_max_rating = min_r, max_r
    else:
        cf_min_rating, cf_max_rating = None, None
        cf_increasing_difficulty = False
        cf_min_year = None

    if lc_count > 0:
        if not lc_difficulties:
            # Sensible default if omitted
            lc_difficulties = (["Easy", "Medium", "Hard"] * 2)[:lc_count]
        if len(lc_difficulties) != lc_count or any(d not in VALID_LC_DIFFS for d in lc_difficulties):
            raise DuelEngineError("Provide Easy, Medium, or Hard difficulty for each LeetCode problem.")
    else:
        lc_difficulties = []

    opponent: User | None = None
    if not is_open:
        if not opponent_username or not opponent_username.strip():
            raise DuelEngineError("Choose an opponent or create an Open challenge.")
        opponent = (
            db.query(User)
            .filter(User.username == opponent_username.strip().lower(), User.is_verified == True)  # noqa: E712
            .first()
        )
        if not opponent:
            raise DuelEngineError("Opponent not found.")
        if opponent.id == challenger.id:
            raise DuelEngineError("You cannot challenge yourself.")
        if opponent.is_banned:
            raise DuelEngineError("This student is currently banned and cannot duel.")
        validate_player_platforms(opponent, platform)

    now = utcnow()
    duel = Duel(
        challenger_id=challenger.id,
        opponent_id=opponent.id if opponent else None,
        is_open=is_open,
        platform=platform,
        problem_count=problem_count,
        cf_count=cf_count,
        lc_count=lc_count,
        cf_min_rating=cf_min_rating,
        cf_max_rating=cf_max_rating,
        cf_increasing_difficulty=cf_increasing_difficulty,
        cf_min_year=cf_min_year,
        lc_difficulties_json=json.dumps(lc_difficulties),
        include_tags_json=json.dumps([t.strip().lower() for t in include_tags if t.strip()]),
        exclude_tags_json=json.dumps([t.strip().lower() for t in exclude_tags if t.strip()]),
        duration_minutes=duration_minutes,
        is_rated=is_rated,
        status="pending",
        invite_expires_at=now + timedelta(minutes=INVITE_EXPIRY_MINUTES),
    )
    db.add(duel)
    db.commit()
    db.refresh(duel)
    if opponent is not None:
        db.add(
            Notification(
                user_id=opponent.id,
                kind="invite",
                title=f"Duel Challenge from @{challenger.username}",
                body=f"{platform.upper()} • {problem_count} problem(s) • {duration_minutes}m",
                link=f"/duels/{duel.id}",
            )
        )
        db.commit()
    return duel


def _matches_tags(tags_list: list[str], include_tags: list[str], exclude_tags: list[str]) -> bool:
    """Check whether a problem's tags satisfy include/exclude tag filters."""
    lowered = {t.lower() for t in tags_list}
    if exclude_tags and any(t in lowered for t in exclude_tags):
        return False
    if include_tags and not any(t in lowered for t in include_tags):
        return False
    return True


def _pick_cf_problems(
    db: Session,
    duel: Duel,
    challenger: User,
    opponent: User,
    include_tags: list[str],
    exclude_tags: list[str],
) -> list[dict]:
    """Select unsolved & unattempted Codeforces problems matching rating/tags/freshness."""
    try:
        codeforces_service.ensure_cf_problemset_cached(db)
        c_solved, c_attempted = codeforces_service.get_cf_solved_and_attempted(challenger.cf_handle)
        o_solved, o_attempted = codeforces_service.get_cf_solved_and_attempted(opponent.cf_handle)
    except CodeforcesAPIError as exc:
        raise DuelEngineError(f"Could not fetch Codeforces history to select problems: {exc}") from exc

    excluded = c_solved | c_attempted | o_solved | o_attempted

    query = db.query(CodeforcesProblem).filter(
        CodeforcesProblem.rating >= duel.cf_min_rating,
        CodeforcesProblem.rating <= duel.cf_max_rating,
    )
    if duel.cf_min_year is not None:
        query = query.filter(CodeforcesProblem.contest_year.isnot(None), CodeforcesProblem.contest_year > duel.cf_min_year)

    candidates = []
    for p in query.all():
        if (p.contest_id, p.problem_index) in excluded:
            continue
        tags = json.loads(p.tags_json or "[]")
        if not _matches_tags(tags, include_tags, exclude_tags):
            continue
        candidates.append(p)

    if len(candidates) < duel.cf_count:
        raise DuelEngineError(
            f"Only {len(candidates)} matching unsolved Codeforces problem(s) found, need {duel.cf_count}. "
            "Try widening the rating range, removing tags, or lowering the contest year filter."
        )

    if duel.cf_increasing_difficulty and duel.cf_count > 1:
        min_r = duel.cf_min_rating or 800
        max_r = duel.cf_max_rating or 3500
        picked = codeforces_service.pick_cf_increasing_spread(candidates, duel.cf_count, min_r, max_r)
    else:
        picked = random.sample(candidates, duel.cf_count)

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


def _pick_lc_problems(
    db: Session,
    lc_difficulties: list[str],
    include_tags: list[str],
    exclude_tags: list[str],
    challenger: User,
    opponent: User,
    already_picked_slugs: set[str] | None = None,
) -> list[dict]:
    """Select non-paid LeetCode problems excluding both players' recent accepted submissions."""
    try:
        leetcode_service.ensure_lc_problemset_cached(db)
        c_recent = leetcode_service.fetch_lc_recent_ac_slugs(challenger.lc_username)
        o_recent = leetcode_service.fetch_lc_recent_ac_slugs(opponent.lc_username)
    except LeetCodeAPIError as exc:
        raise DuelEngineError(f"Could not fetch LeetCode data to select problems: {exc}") from exc

    excluded_slugs = (
        {item["slug"] for item in c_recent}
        | {item["slug"] for item in o_recent}
        | (already_picked_slugs or set())
    )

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
            raise DuelEngineError(
                f"Not enough matching non-paid LeetCode {diff} problems found. "
                "Try adjusting difficulties or tag filters."
            )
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


def accept_duel(db: Session, duel: Duel, acceptor: User) -> Duel:
    """Accept a direct or open duel, select common unsolved problems, and enter READY_CHECK."""
    expire_stale_duels(db)
    db.refresh(duel)

    if duel.status != "pending":
        raise DuelEngineError(f"This challenge is no longer pending (status: {duel.status}).")
    if utcnow() > duel.invite_expires_at:
        duel.status = "expired"
        db.commit()
        raise DuelEngineError("This challenge has expired.")

    if duel.challenger_id == acceptor.id:
        raise DuelEngineError("You cannot accept your own challenge.")
    if not duel.is_open and duel.opponent_id != acceptor.id:
        raise DuelEngineError("This challenge was sent to another student.")

    challenger = db.query(User).filter(User.id == duel.challenger_id).first()
    if not challenger or challenger.is_banned:
        raise DuelEngineError("Challenger account is unavailable.")

    if user_has_active_duel(db, challenger.id):
        raise DuelEngineError("Challenger is already in another active duel.")
    if user_has_active_duel(db, acceptor.id):
        raise DuelEngineError("You already have an active duel.")

    validate_player_platforms(challenger, duel.platform)
    validate_player_platforms(acceptor, duel.platform)

    include_tags = json.loads(duel.include_tags_json or "[]")
    exclude_tags = json.loads(duel.exclude_tags_json or "[]")
    lc_diffs = json.loads(duel.lc_difficulties_json or "[]")

    selected: list[dict] = []
    if duel.cf_count > 0:
        selected.extend(_pick_cf_problems(db, duel, challenger, acceptor, include_tags, exclude_tags))
    if duel.lc_count > 0:
        selected.extend(_pick_lc_problems(db, lc_diffs, include_tags, exclude_tags, challenger, acceptor))

    duel.opponent_id = acceptor.id
    duel.status = "ready_check"
    duel.ready_deadline = utcnow() + timedelta(minutes=READY_CHECK_MINUTES)
    duel.challenger_ready = False
    duel.opponent_ready = False

    # Replace any stale problem rows if retrying, then persist selected problems.
    db.query(DuelProblem).filter(DuelProblem.duel_id == duel.id).delete()
    for pos, item in enumerate(selected):
        db.add(
            DuelProblem(
                duel_id=duel.id,
                position=pos,
                platform=item["platform"],
                problem_key=item["problem_key"],
                title=item["title"],
                difficulty_label=item["difficulty_label"],
                url=item["url"],
            )
        )

    db.commit()
    db.refresh(duel)
    db.add(
        Notification(
            user_id=challenger.id,
            kind="duel_ready",
            title=f"@{acceptor.username} accepted Duel #{duel.id}",
            body="Problems selected! Press Ready within 3 minutes to start the timer.",
            link=f"/duels/{duel.id}",
        )
    )
    db.commit()
    return duel


def mark_player_ready(db: Session, duel: Duel, user: User) -> Duel:
    """Mark a player ready during READY_CHECK; starts the duel timer when both are ready."""
    expire_stale_duels(db)
    db.refresh(duel)

    if duel.status != "ready_check":
        raise DuelEngineError(f"Duel is not in ready check (status: {duel.status}).")
    if user.id not in (duel.challenger_id, duel.opponent_id):
        raise DuelEngineError("Only duel participants can press Ready.")

    if user.id == duel.challenger_id:
        duel.challenger_ready = True
    else:
        duel.opponent_ready = True

    if duel.challenger_ready and duel.opponent_ready:
        now = utcnow()
        duel.status = "active"
        duel.start_time = now
        duel.end_time = now + timedelta(minutes=duel.duration_minutes)

    db.commit()
    db.refresh(duel)
    return duel


def reroll_leetcode_problem(db: Session, duel: Duel, user: User, duel_problem_id: int) -> Duel:
    """Allow a participant to re-roll a LeetCode problem during READY_CHECK (max 2 per player)."""
    expire_stale_duels(db)
    db.refresh(duel)

    if duel.status != "ready_check":
        raise DuelEngineError("Problems can only be re-rolled during the Ready Check phase.")
    if user.id not in (duel.challenger_id, duel.opponent_id):
        raise DuelEngineError("Only duel participants can re-roll problems.")

    is_challenger = user.id == duel.challenger_id
    used_rerolls = duel.challenger_rerolls if is_challenger else duel.opponent_rerolls
    if used_rerolls >= MAX_REROLLS_PER_PLAYER:
        raise DuelEngineError("You have used all 2 LeetCode re-rolls for this duel.")

    dp = db.query(DuelProblem).filter(DuelProblem.id == duel_problem_id, DuelProblem.duel_id == duel.id).first()
    if not dp:
        raise DuelEngineError("Problem not found in this duel.")
    if dp.platform != "leetcode":
        raise DuelEngineError("Only LeetCode problems can be re-rolled.")

    challenger = db.query(User).filter(User.id == duel.challenger_id).first()
    opponent = db.query(User).filter(User.id == duel.opponent_id).first()
    include_tags = json.loads(duel.include_tags_json or "[]")
    exclude_tags = json.loads(duel.exclude_tags_json or "[]")
    existing_lc_slugs = {p.problem_key for p in duel.problems if p.platform == "leetcode"}

    replacement = _pick_lc_problems(
        db,
        [dp.difficulty_label],
        include_tags,
        exclude_tags,
        challenger,
        opponent,
        already_picked_slugs=existing_lc_slugs,
    )[0]

    dp.problem_key = replacement["problem_key"]
    dp.title = replacement["title"]
    dp.difficulty_label = replacement["difficulty_label"]
    dp.url = replacement["url"]

    if is_challenger:
        duel.challenger_rerolls += 1
    else:
        duel.opponent_rerolls += 1

    # Reset ready flags so the other player reviews the new problem before timer starts.
    duel.challenger_ready = False
    duel.opponent_ready = False
    db.commit()
    db.refresh(duel)
    return duel


def _apply_elo_and_stats(db: Session, duel: Duel) -> None:
    """Update duel W/L/D, streaks, and Elo ratings (for rated duels)."""
    challenger = db.query(User).filter(User.id == duel.challenger_id).first()
    opponent = db.query(User).filter(User.id == duel.opponent_id).first()
    if not challenger or not opponent:
        return

    c_played_before = challenger.duels_played
    o_played_before = opponent.duels_played

    challenger.duels_played += 1
    opponent.duels_played += 1

    if duel.is_draw:
        challenger.duel_draws += 1
        opponent.duel_draws += 1
        challenger.current_streak = 0
        opponent.current_streak = 0
        s_c, s_o = 0.5, 0.5
    elif duel.winner_id == challenger.id:
        challenger.duel_wins += 1
        opponent.duel_losses += 1
        challenger.current_streak += 1
        challenger.best_streak = max(challenger.best_streak, challenger.current_streak)
        opponent.current_streak = 0
        s_c, s_o = 1.0, 0.0
    else:
        opponent.duel_wins += 1
        challenger.duel_losses += 1
        opponent.current_streak += 1
        opponent.best_streak = max(opponent.best_streak, opponent.current_streak)
        challenger.current_streak = 0
        s_c, s_o = 0.0, 1.0

    r_c = challenger.duel_rating
    r_o = opponent.duel_rating
    duel.challenger_rating_before = r_c
    duel.opponent_rating_before = r_o

    if duel.is_rated:
        k_c = 32 if c_played_before < 10 else 24
        k_o = 32 if o_played_before < 10 else 24

        e_c = 1.0 / (1.0 + 10.0 ** ((r_o - r_c) / 400.0))
        e_o = 1.0 / (1.0 + 10.0 ** ((r_c - r_o) / 400.0))

        delta_c = round(k_c * (s_c - e_c))
        delta_o = round(k_o * (s_o - e_o))

        duel.challenger_rating_after = r_c + delta_c
        duel.opponent_rating_after = r_o + delta_o

        challenger.duel_rating = r_c + delta_c
        opponent.duel_rating = r_o + delta_o

        db.add(
            DuelRatingHistory(
                user_id=challenger.id,
                duel_id=duel.id,
                rating=challenger.duel_rating,
                delta=delta_c,
            )
        )
        db.add(
            DuelRatingHistory(
                user_id=opponent.id,
                duel_id=duel.id,
                rating=opponent.duel_rating,
                delta=delta_o,
            )
        )
    else:
        duel.challenger_rating_after = r_c
        duel.opponent_rating_after = r_o


def finalize_duel(db: Session, duel: Duel, forfeit_winner_id: int | None = None) -> list[str]:
    """Compute final winner from problem solve counts & timestamps, update Elo/stats, and award badges."""
    if duel.status == "completed":
        return []

    if forfeit_winner_id is not None:
        duel.winner_id = forfeit_winner_id
        duel.is_draw = False
    else:
        c_solved = sum(1 for p in duel.problems if p.challenger_status == "solved")
        o_solved = sum(1 for p in duel.problems if p.opponent_status == "solved")
        c_time = sum(p.challenger_solve_seconds or 0 for p in duel.problems if p.challenger_status == "solved")
        o_time = sum(p.opponent_solve_seconds or 0 for p in duel.problems if p.opponent_status == "solved")

        if c_solved > o_solved:
            duel.winner_id = duel.challenger_id
            duel.is_draw = False
        elif o_solved > c_solved:
            duel.winner_id = duel.opponent_id
            duel.is_draw = False
        elif c_time < o_time:
            duel.winner_id = duel.challenger_id
            duel.is_draw = False
        elif o_time < c_time:
            duel.winner_id = duel.opponent_id
            duel.is_draw = False
        else:
            duel.winner_id = None
            duel.is_draw = True

    duel.status = "completed"
    duel.completed_at = utcnow()
    _apply_elo_and_stats(db, duel)
    challenger = db.query(User).filter(User.id == duel.challenger_id).first()
    opponent = db.query(User).filter(User.id == duel.opponent_id).first()
    if challenger and opponent:
        if duel.is_draw:
            res_text = f"Duel #{duel.id} ended in a Draw."
        else:
            win_u = challenger if duel.winner_id == challenger.id else opponent
            res_text = f"@{win_u.username} won Duel #{duel.id}!"
        for uid in (challenger.id, opponent.id):
            db.add(
                Notification(
                    user_id=uid,
                    kind="duel_result",
                    title=f"Duel #{duel.id} Completed",
                    body=res_text,
                    link=f"/duels/{duel.id}",
                )
            )
    db.commit()
    db.refresh(duel)
    awarded_names: list[str] = []
    if challenger:
        awarded_names.extend(b.name for b in badges_service.evaluate_badges_for_user(db, challenger, triggering_duel=duel))
    if opponent:
        awarded_names.extend(b.name for b in badges_service.evaluate_badges_for_user(db, opponent, triggering_duel=duel))
    return awarded_names


def give_up_duel(db: Session, duel: Duel, user: User) -> Duel:
    """Allow an active participant to forfeit; opponent wins immediately."""
    if duel.status != "active":
        raise DuelEngineError("You can only give up during an active duel.")
    if user.id not in (duel.challenger_id, duel.opponent_id):
        raise DuelEngineError("Only duel participants can give up.")

    winner_id = duel.opponent_id if user.id == duel.challenger_id else duel.challenger_id
    duel.cancel_reason = f"@{user.username} gave up"
    finalize_duel(db, duel, forfeit_winner_id=winner_id)
    return duel


def _apply_submissions_to_duel(
    db: Session,
    duel: Duel,
    cf_subs: dict[int, list[dict]] | None = None,
    lc_acs: dict[int, list[dict]] | None = None,
) -> None:
    """Apply fetched CF/LC submissions to DuelProblem rows using exact platform timestamps."""
    start_ts = _utc_epoch(duel.start_time)
    end_ts = _utc_epoch(duel.end_time)

    targets = [("challenger", duel.challenger_id), ("opponent", duel.opponent_id)]
    for dp in duel.problems:
        for role_prefix, uid in targets:
            if not uid:
                continue
            status_attr = f"{role_prefix}_status"
            secs_attr = f"{role_prefix}_solve_seconds"
            if dp.platform == "codeforces" and cf_subs is not None and uid in cf_subs:
                cid_str, idx_str = dp.problem_key.split(":", 1)
                cid = int(cid_str)
                earliest_ac: int | None = None
                has_attempt = False
                for sub in cf_subs[uid]:
                    ts = int(sub.get("creationTimeSeconds") or 0)
                    if ts < start_ts or ts > end_ts:
                        continue
                    prob = sub.get("problem") or {}
                    if prob.get("contestId") == cid and str(prob.get("index")) == idx_str:
                        if sub.get("verdict") == "OK":
                            if earliest_ac is None or ts < earliest_ac:
                                earliest_ac = ts
                        elif sub.get("verdict") not in (None, "TESTING"):
                            has_attempt = True
                if earliest_ac is not None:
                    solve_secs = max(0, earliest_ac - start_ts)
                    cur_secs = getattr(dp, secs_attr)
                    if getattr(dp, status_attr) != "solved" or cur_secs is None or solve_secs < cur_secs:
                        setattr(dp, status_attr, "solved")
                        setattr(dp, secs_attr, solve_secs)
                elif has_attempt and getattr(dp, status_attr) != "solved":
                    setattr(dp, status_attr, "attempted")
            elif dp.platform == "leetcode" and lc_acs is not None and uid in lc_acs:
                earliest_ac = None
                for item in lc_acs[uid]:
                    ts = int(item.get("timestamp") or 0)
                    if ts < start_ts or ts > end_ts:
                        continue
                    if item.get("slug") == dp.problem_key:
                        if earliest_ac is None or ts < earliest_ac:
                            earliest_ac = ts
                if earliest_ac is not None:
                    solve_secs = max(0, earliest_ac - start_ts)
                    cur_secs = getattr(dp, secs_attr)
                    if getattr(dp, status_attr) != "solved" or cur_secs is None or solve_secs < cur_secs:
                        setattr(dp, status_attr, "solved")
                        setattr(dp, secs_attr, solve_secs)

    db.commit()
    db.refresh(duel)


def _verify_duel_player_direct(db: Session, duel: Duel, player: User, cf_count: int = 20) -> None:
    has_cf = any(p.platform == "codeforces" for p in duel.problems)
    has_lc = any(p.platform == "leetcode" for p in duel.problems)
    cf_subs: dict[int, list[dict]] | None = None
    lc_acs: dict[int, list[dict]] | None = None
    if has_cf and player.cf_handle:
        cf_subs = {player.id: codeforces_service.fetch_user_status(player.cf_handle, count=cf_count)}
    if has_lc and player.lc_username:
        lc_acs = {player.id: leetcode_service.fetch_lc_recent_ac_slugs(player.lc_username)}
    _apply_submissions_to_duel(db, duel, cf_subs=cf_subs, lc_acs=lc_acs)


def _enter_duel_finalizing(db: Session, duel: Duel) -> None:
    if duel.status in ("finalizing", "completed", "cancelled", "declined", "expired"):
        return
    duel.status = "finalizing"
    duel.challenger_final_verified = False
    duel.opponent_final_verified = False
    db.commit()
    db.refresh(duel)


def _process_finalizing_duel_queue(db: Session, duel: Duel) -> str | None:
    """Verify both duel players once before finalizing; batch if many games are finalizing at once."""
    from app.models import Room, RoomPlayer

    db.refresh(duel)
    if duel.status != "finalizing":
        return None

    challenger = db.query(User).filter(User.id == duel.challenger_id).first()
    opponent = db.query(User).filter(User.id == duel.opponent_id).first()
    if not challenger or not opponent:
        return "Duel players missing."

    queued_room_players = (
        db.query(RoomPlayer)
        .join(Room, Room.id == RoomPlayer.room_id)
        .filter(
            Room.status == "FINALIZING",
            RoomPlayer.gave_up == False,  # noqa: E712
            RoomPlayer.final_verified == False,  # noqa: E712
        )
        .count()
    )
    queued_duels = db.query(Duel).filter(Duel.status == "finalizing").count()
    total_queued = queued_room_players + (queued_duels * 2)

    checks_needed = []
    if not duel.challenger_final_verified:
        checks_needed.append(("challenger", challenger))
    if not duel.opponent_final_verified:
        checks_needed.append(("opponent", opponent))

    batch = checks_needed if total_queued <= FINALIZE_SYNC_PLAYER_LIMIT else checks_needed[:1]
    now = utcnow()
    for role_prefix, player_obj in batch:
        try:
            _verify_duel_player_direct(db, duel, player_obj, cf_count=25)
            setattr(duel, f"{role_prefix}_final_verified", True)
            db.commit()
        except CodeforcesAPIError as exc:
            if duel.end_time and now > duel.end_time + timedelta(minutes=POST_END_API_GRACE_MINUTES):
                duel.status = "cancelled"
                duel.cancel_reason = "Platform API unreachable 30 minutes after duel end"
                db.commit()
                return None
            return f"Codeforces temporarily unavailable ({exc})"
        except LeetCodeAPIError:
            if duel.end_time and now > duel.end_time + timedelta(minutes=POST_END_API_GRACE_MINUTES):
                duel.status = "cancelled"
                duel.cancel_reason = "Platform API unreachable 30 minutes after duel end"
                db.commit()
                return None
            return "LeetCode temporarily unavailable"

    db.refresh(duel)
    if duel.challenger_final_verified and duel.opponent_final_verified:
        finalize_duel(db, duel)
    return None


def _should_end_duel(c_solved: int, o_solved: int, total: int, end_time, now) -> bool:
    """In 1v1 duels, first player to solve all problems wins immediately (or when time expires)."""
    if end_time and now >= end_time:
        return True
    return total > 0 and (c_solved >= total or o_solved >= total)


def refresh_duel_player(db: Session, duel: Duel, username: str) -> tuple[Duel, str | None]:
    """Quick single-player refresh (user.status count=20), limited to once per 20s per player."""
    expire_stale_duels(db)
    db.refresh(duel)
    if duel.status not in ("active", "finalizing") or not duel.start_time or not duel.end_time:
        raise DuelEngineError("Player refresh is only available while a duel is active.")

    challenger = db.query(User).filter(User.id == duel.challenger_id).first()
    opponent = db.query(User).filter(User.id == duel.opponent_id).first()
    target_name = username.strip().lower()
    if challenger and challenger.username.lower() == target_name:
        role_prefix, player_obj = "challenger", challenger
    elif opponent and opponent.username.lower() == target_name:
        role_prefix, player_obj = "opponent", opponent
    else:
        raise DuelEngineError("Player not found in this duel.")

    now = utcnow()
    ts_attr = f"{role_prefix}_quick_checked_at"
    last_checked = getattr(duel, ts_attr)
    if last_checked and (now - last_checked) < timedelta(seconds=QUICK_REFRESH_COOLDOWN_SECONDS):
        return duel, None

    setattr(duel, ts_attr, now)
    db.commit()

    fetch_err: str | None = None
    try:
        _verify_duel_player_direct(db, duel, player_obj, cf_count=20)
        if duel.status == "finalizing":
            setattr(duel, f"{role_prefix}_final_verified", True)
            db.commit()
    except CodeforcesAPIError as exc:
        fetch_err = f"Codeforces temporarily unavailable ({exc})"
    except LeetCodeAPIError:
        fetch_err = "LeetCode temporarily unavailable"

    c_solved = sum(1 for p in duel.problems if p.challenger_status == "solved")
    o_solved = sum(1 for p in duel.problems if p.opponent_status == "solved")
    total = len(duel.problems)
    if duel.status == "active" and _should_end_duel(c_solved, o_solved, total, duel.end_time, now):
        _enter_duel_finalizing(db, duel)
        err2 = _process_finalizing_duel_queue(db, duel)
        if err2:
            fetch_err = err2
    elif duel.status == "finalizing":
        err2 = _process_finalizing_duel_queue(db, duel)
        if err2:
            fetch_err = err2

    db.refresh(duel)
    return duel, fetch_err


def check_duel_progress(db: Session, duel: Duel, force: bool = False) -> str | None:
    """Check-on-request: shared 10s CF recentStatus poller, 30s CF fallback, LC check, and queued finalization."""
    expire_stale_duels(db)
    db.refresh(duel)

    if duel.status == "finalizing":
        return _process_finalizing_duel_queue(db, duel)

    if duel.status != "active" or not duel.start_time or not duel.end_time:
        return None

    challenger = db.query(User).filter(User.id == duel.challenger_id).first()
    opponent = db.query(User).filter(User.id == duel.opponent_id).first()
    if not challenger or not opponent:
        return "Duel players missing."

    now = utcnow()
    has_cf = any(p.platform == "codeforces" for p in duel.problems)
    has_lc = any(p.platform == "leetcode" for p in duel.problems)
    fetch_error: str | None = None

    if has_cf:
        recent_err, cf_high_traffic = live_sync_service.poll_global_cf_recent_submissions(db, force=force)
        db.refresh(duel)
        if recent_err:
            fetch_error = recent_err

        fallback_due = (
            duel.last_cf_fallback_at is None
            or (now - duel.last_cf_fallback_at) >= timedelta(seconds=CF_FALLBACK_INTERVAL_SECONDS)
        )
        if (cf_high_traffic or recent_err is not None) and fallback_due:
            duel.last_cf_fallback_at = now
            db.commit()
            cf_subs: dict[int, list[dict]] = {}
            try:
                if any(p.platform == "codeforces" and p.challenger_status != "solved" for p in duel.problems):
                    cf_subs[challenger.id] = codeforces_service.fetch_user_status(challenger.cf_handle, count=20)
                if any(p.platform == "codeforces" and p.opponent_status != "solved" for p in duel.problems):
                    cf_subs[opponent.id] = codeforces_service.fetch_user_status(opponent.cf_handle, count=20)
                if cf_subs:
                    _apply_submissions_to_duel(db, duel, cf_subs=cf_subs)
                fetch_error = None
            except CodeforcesAPIError as exc:
                fetch_error = f"Codeforces temporarily unavailable ({exc})"

    lc_due = (
        force
        or duel.last_checked_at is None
        or (now - duel.last_checked_at) >= timedelta(seconds=DUEL_CHECK_INTERVAL_SECONDS)
    )
    if has_lc and lc_due:
        duel.last_checked_at = now
        db.commit()
        try:
            lc_acs = {
                challenger.id: leetcode_service.fetch_lc_recent_ac_slugs(challenger.lc_username),
                opponent.id: leetcode_service.fetch_lc_recent_ac_slugs(opponent.lc_username),
            }
            _apply_submissions_to_duel(db, duel, lc_acs=lc_acs)
        except LeetCodeAPIError:
            fetch_error = "LeetCode temporarily unavailable"

    if fetch_error is not None and now > duel.end_time + timedelta(minutes=POST_END_API_GRACE_MINUTES):
        duel.status = "cancelled"
        duel.cancel_reason = "Platform API unreachable 30 minutes after duel end"
        db.commit()
        return fetch_error

    c_solved = sum(1 for p in duel.problems if p.challenger_status == "solved")
    o_solved = sum(1 for p in duel.problems if p.opponent_status == "solved")
    total = len(duel.problems)

    if _should_end_duel(c_solved, o_solved, total, duel.end_time, now):
        _enter_duel_finalizing(db, duel)
        final_err = _process_finalizing_duel_queue(db, duel)
        return final_err or fetch_error

    return fetch_error
