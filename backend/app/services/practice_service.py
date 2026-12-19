"""Solo Practice helpers: smart profile defaults, weak topics, upsolve list, personal bests, and stats."""

from collections import defaultdict
from datetime import date, timedelta
import json
import random

from sqlalchemy.orm import Session

from app.database import utcnow
from app.models import (
    CodeforcesProblem,
    CodeforcesProfileCache,
    LeetCodeProblem,
    LeetCodeProfileCache,
    PersonalBest,
    Room,
    RoomPlayer,
    RoomPlayerProblem,
    RoomProblem,
    UpsolveItem,
    User,
)

COMMON_CF_MIX_TOPICS = [
    "greedy",
    "math",
    "implementation",
    "binary search",
    "two pointers",
    "sortings",
    "strings",
]


def suggest_solo_duration(
    platform: str,
    problem_count: int,
    cf_min_rating: int,
    lc_difficulties: list[str],
) -> tuple[int, str]:
    """Suggest total minutes (~20-30m per problem near rating/difficulty) clamped to [10, 180]."""
    if platform == "codeforces":
        per_prob = 20 if cf_min_rating <= 1200 else (25 if cf_min_rating <= 1700 else 30)
    elif platform == "leetcode":
        diff_mins = {"Easy": 15, "Medium": 25, "Hard": 35}
        chosen = lc_difficulties[:problem_count] or ["Medium"] * problem_count
        raw = sum(diff_mins.get(d, 25) for d in chosen)
        rounded = max(10, min(180, round(raw / 5) * 5))
        return rounded, f"{rounded}m suggested from problem difficulties"
    else:
        per_prob = 25

    raw = problem_count * per_prob
    rounded = max(10, min(180, round(raw / 5) * 5))
    return rounded, f"{rounded}m (~{per_prob}m per problem)"


def get_solo_smart_defaults(db: Session, user: User) -> dict:
    """Compute profile-tailored Solo Practice defaults and concise explanations for the UI."""
    cf_cache = db.query(CodeforcesProfileCache).filter(CodeforcesProfileCache.user_id == user.id).first()
    lc_cache = db.query(LeetCodeProfileCache).filter(LeetCodeProfileCache.user_id == user.id).first()

    # 1. Codeforces rating range: [current rounded to 100, +200] (or 800-1000 if unrated/new)
    if cf_cache and cf_cache.rating:
        base = max(800, min(3300, round(cf_cache.rating / 100) * 100))
        cf_min = base
        cf_max = min(3500, base + 200)
        cf_inc_max = min(3500, base + 300)
        cf_rating_reason = f"Rating {cf_min}-{cf_max} based on your CF rating {cf_cache.rating}"
        cf_inc_reason = f"Increasing {cf_min}-{cf_inc_max} from your CF rating {cf_cache.rating}"
    else:
        cf_min, cf_max, cf_inc_max = 800, 1000, 1100
        cf_rating_reason = "Rating 800-1000 for unrated or new CF profile"
        cf_inc_reason = "Increasing 800-1100 for unrated or new CF profile"

    # 2. Topics: mix weak topics + normal random topic (or empty when history is sparse)
    weak_tags = json.loads(cf_cache.weak_tags_json or "[]") if cf_cache else []
    weak_only = weak_tags[:3]
    if weak_only:
        pool = [t for t in COMMON_CF_MIX_TOPICS if t not in weak_only]
        extra = [random.choice(pool)] if pool else []
        recommended_topics = weak_only[:2] + extra
        topics_reason = f"Weak topics: {', '.join(weak_only)} (+ mixed practice)"
        weak_topics_reason = f"Weak topics: {', '.join(weak_only)}"
    else:
        recommended_topics = []
        topics_reason = "No topic filter (not enough Codeforces history yet)"
        weak_topics_reason = "No weak topics detected yet — leaving topics unfiltered"

    # 3. LeetCode difficulties tailored to solved breakdown
    if not lc_cache or lc_cache.total_solved < 20:
        lc_diffs = ["Easy", "Medium", "Easy", "Easy", "Medium", "Easy"]
        lc_reason = "Easy/Medium mix for getting started on LeetCode"
    elif lc_cache.hard_solved >= 25 or (lc_cache.medium_solved >= 50 and lc_cache.hard_solved >= 15):
        lc_diffs = ["Medium", "Hard", "Medium", "Hard", "Medium", "Hard"]
        lc_reason = f"Medium/Hard based on {lc_cache.medium_solved}M / {lc_cache.hard_solved}H solved"
    elif lc_cache.medium_solved >= 20 or lc_cache.medium_solved >= max(1, lc_cache.easy_solved) * 0.5:
        lc_diffs = ["Medium", "Medium", "Hard", "Medium", "Medium", "Hard"]
        lc_reason = f"Medium/Hard mix based on {lc_cache.medium_solved} Medium solved"
    else:
        lc_diffs = ["Easy", "Medium", "Medium", "Easy", "Medium", "Easy"]
        lc_reason = f"Easy/Medium mix based on {lc_cache.easy_solved} Easy solved"

    # 4. Suggested platform & default count
    has_cf = bool(user.cf_handle)
    has_lc = bool(user.lc_username)
    default_platform = "codeforces" if has_cf else ("leetcode" if has_lc else "codeforces")
    default_count = 2 if (has_cf or has_lc) else 1
    duration_minutes, duration_reason = suggest_solo_duration(default_platform, default_count, cf_min, lc_diffs)

    return {
        "platform": default_platform,
        "problem_count": default_count,
        "cf_min_rating": cf_min,
        "cf_max_rating": cf_max,
        "cf_increasing_max_rating": cf_inc_max,
        "cf_increasing_difficulty": False,
        "include_tags": recommended_topics,
        "weak_topics": weak_only,
        "lc_difficulties": lc_diffs,
        "duration_minutes": duration_minutes,
        "reasons": {
            "cf_rating": cf_rating_reason,
            "cf_increasing": cf_inc_reason,
            "topics": topics_reason,
            "weak_topics": weak_topics_reason,
            "lc_difficulties": lc_reason,
            "duration": duration_reason,
        },
    }


def _problem_tags_for(db: Session, prob: RoomProblem) -> list[str]:
    if prob.platform == "codeforces" and ":" in prob.problem_key:
        cid_str, idx = prob.problem_key.split(":", 1)
        row = (
            db.query(CodeforcesProblem)
            .filter(CodeforcesProblem.contest_id == int(cid_str), CodeforcesProblem.problem_index == idx)
            .first()
        )
        return json.loads(row.tags_json or "[]") if row else []
    row = db.query(LeetCodeProblem).filter(LeetCodeProblem.slug == prob.problem_key).first()
    return json.loads(row.tags_json or "[]") if row else []


def record_solo_outcomes(db: Session, room: Room, rp: RoomPlayer) -> list[dict]:
    """Save unsolved problems to Upsolve List and update fastest Personal Bests for solved problems."""
    cells = db.query(RoomPlayerProblem).filter(
        RoomPlayerProblem.room_id == room.id,
        RoomPlayerProblem.user_id == rp.user_id,
    ).all()
    cell_by_prob_id = {c.room_problem_id: c for c in cells}

    now = utcnow()
    new_pbs: list[dict] = []

    for prob in room.problems:
        cell = cell_by_prob_id.get(prob.id)
        if not cell or cell.status != "solved":
            existing_up = (
                db.query(UpsolveItem)
                .filter(
                    UpsolveItem.user_id == rp.user_id,
                    UpsolveItem.platform == prob.platform,
                    UpsolveItem.problem_key == prob.problem_key,
                )
                .first()
            )
            if not existing_up:
                tags = _problem_tags_for(db, prob)
                db.add(
                    UpsolveItem(
                        user_id=rp.user_id,
                        source_room_id=room.id,
                        platform=prob.platform,
                        problem_key=prob.problem_key,
                        title=prob.title,
                        difficulty_label=prob.difficulty_label,
                        tags_json=json.dumps(tags),
                        url=prob.url,
                        is_solved=False,
                        added_at=now,
                    )
                )
            continue

        if cell.solve_seconds is None:
            continue

        bucket = str(prob.difficulty_label)
        pb = (
            db.query(PersonalBest)
            .filter(
                PersonalBest.user_id == rp.user_id,
                PersonalBest.platform == prob.platform,
                PersonalBest.bucket == bucket,
            )
            .first()
        )
        if pb is None:
            pb = PersonalBest(
                user_id=rp.user_id,
                platform=prob.platform,
                bucket=bucket,
                best_solve_seconds=cell.solve_seconds,
                room_code=room.code,
                problem_title=prob.title,
                achieved_at=now,
            )
            db.add(pb)
            label = f"{bucket}-rated" if prob.platform == "codeforces" else bucket
            new_pbs.append(
                {
                    "platform": prob.platform,
                    "bucket": bucket,
                    "solve_seconds": cell.solve_seconds,
                    "prev_best_seconds": None,
                    "problem_title": prob.title,
                    "message": f"New personal best for {label} problems!",
                }
            )
        elif cell.solve_seconds < pb.best_solve_seconds:
            prev_best = pb.best_solve_seconds
            pb.best_solve_seconds = cell.solve_seconds
            pb.room_code = room.code
            pb.problem_title = prob.title
            pb.achieved_at = now
            label = f"{bucket}-rated" if prob.platform == "codeforces" else bucket
            new_pbs.append(
                {
                    "platform": prob.platform,
                    "bucket": bucket,
                    "solve_seconds": cell.solve_seconds,
                    "prev_best_seconds": prev_best,
                    "problem_title": prob.title,
                    "message": f"New personal best for {label} problems!",
                }
            )

    room.new_personal_bests_json = json.dumps(new_pbs)
    db.commit()
    return new_pbs


def mark_upsolves_solved_from_cf(db: Session, user_id: int, solved_cf_keys: set[tuple]) -> int:
    """Mark pending Codeforces UpsolveItems as solved when found in user's CF AC history."""
    pending = (
        db.query(UpsolveItem)
        .filter(
            UpsolveItem.user_id == user_id,
            UpsolveItem.platform == "codeforces",
            UpsolveItem.is_solved == False,  # noqa: E712
        )
        .all()
    )
    if not pending:
        return 0
    now = utcnow()
    count = 0
    for item in pending:
        if ":" not in item.problem_key:
            continue
        cid_str, idx = item.problem_key.split(":", 1)
        if (int(cid_str), idx) in solved_cf_keys:
            item.is_solved = True
            item.solved_at = now
            count += 1
    if count:
        db.commit()
    return count


def mark_upsolves_solved_from_lc(db: Session, user_id: int, solved_slugs: set[str]) -> int:
    """Mark pending LeetCode UpsolveItems as solved when found in user's LC AC history."""
    if not solved_slugs:
        return 0
    pending = (
        db.query(UpsolveItem)
        .filter(
            UpsolveItem.user_id == user_id,
            UpsolveItem.platform == "leetcode",
            UpsolveItem.is_solved == False,  # noqa: E712
        )
        .all()
    )
    if not pending:
        return 0
    now = utcnow()
    count = 0
    for item in pending:
        if item.problem_key in solved_slugs:
            item.is_solved = True
            item.solved_at = now
            count += 1
    if count:
        db.commit()
    return count


def sync_upsolve_from_recent_caches(db: Session, user: User) -> None:
    """Auto-complete UpsolveItems from cached recent CF/LC ACs when profile/upsolve opens."""
    cf_cache = db.query(CodeforcesProfileCache).filter(CodeforcesProfileCache.user_id == user.id).first()
    if cf_cache and cf_cache.recent_accepted_json:
        cf_keys = {
            (int(item["contestId"]), str(item["index"]))
            for item in json.loads(cf_cache.recent_accepted_json)
            if item.get("contestId") is not None and item.get("index")
        }
        if cf_keys:
            mark_upsolves_solved_from_cf(db, user.id, cf_keys)

    lc_cache = db.query(LeetCodeProfileCache).filter(LeetCodeProfileCache.user_id == user.id).first()
    if lc_cache and lc_cache.recent_accepted_json:
        lc_slugs = {
            item["slug"]
            for item in json.loads(lc_cache.recent_accepted_json)
            if item.get("slug")
        }
        if lc_slugs:
            mark_upsolves_solved_from_lc(db, user.id, lc_slugs)


def compute_practice_streaks(dates: list[date], today: date | None = None) -> tuple[int, int]:
    """Return (current_streak_days, best_streak_days) across sorted/unique practice UTC dates."""
    unique_days = sorted(set(dates))
    if not unique_days:
        return 0, 0

    best = 1
    run = 1
    for i in range(1, len(unique_days)):
        if (unique_days[i] - unique_days[i - 1]).days == 1:
            run += 1
            if run > best:
                best = run
        else:
            run = 1

    ref_today = today or utcnow().date()
    day_set = set(unique_days)
    if ref_today in day_set:
        cursor = ref_today
    elif (ref_today - timedelta(days=1)) in day_set:
        cursor = ref_today - timedelta(days=1)
    else:
        return 0, best

    current = 0
    while cursor in day_set:
        current += 1
        cursor -= timedelta(days=1)

    return current, max(best, current)


def get_user_practice_summary(db: Session, user: User) -> dict:
    """Aggregate Solo Practice stats, streaks, avg solve time by CF rating, PBs, history, and upsolve list."""
    finished_rows = (
        db.query(RoomPlayer, Room)
        .join(Room, Room.id == RoomPlayer.room_id)
        .filter(
            RoomPlayer.user_id == user.id,
            Room.mode == "SOLO",
            Room.status == "FINISHED",
        )
        .order_by(Room.completed_at.desc(), Room.id.desc())
        .all()
    )

    total_sessions = len(finished_rows)
    problems_solved = sum(rp.total_solved for rp, _ in finished_rows)
    practice_dates = [(r.completed_at or r.created_at).date() for _, r in finished_rows]
    current_streak, best_streak = compute_practice_streaks(practice_dates)

    # Average solve time per CF rating across solved CF problems in finished SOLO rooms.
    solo_room_ids = [r.id for _, r in finished_rows]
    rating_times: dict[str, list[int]] = defaultdict(list)
    if solo_room_ids:
        solved_cf_cells = (
            db.query(RoomPlayerProblem, RoomProblem)
            .join(RoomProblem, RoomProblem.id == RoomPlayerProblem.room_problem_id)
            .filter(
                RoomPlayerProblem.room_id.in_(solo_room_ids),
                RoomPlayerProblem.user_id == user.id,
                RoomPlayerProblem.status == "solved",
                RoomProblem.platform == "codeforces",
                RoomPlayerProblem.solve_seconds.isnot(None),
            )
            .all()
        )
        for cell, prob in solved_cf_cells:
            rating_times[str(prob.difficulty_label)].append(int(cell.solve_seconds))

    avg_by_rating = [
        {
            "rating": r_label,
            "avg_seconds": round(sum(times) / len(times)),
            "solved_count": len(times),
        }
        for r_label, times in sorted(
            rating_times.items(),
            key=lambda kv: (1, 0) if not kv[0].isdigit() else (0, int(kv[0])),
        )
    ]

    pb_rows = (
        db.query(PersonalBest)
        .filter(PersonalBest.user_id == user.id)
        .order_by(PersonalBest.platform.asc(), PersonalBest.bucket.asc())
        .all()
    )
    personal_bests = [
        {
            "platform": pb.platform,
            "bucket": pb.bucket,
            "best_solve_seconds": pb.best_solve_seconds,
            "problem_title": pb.problem_title,
            "room_code": pb.room_code,
            "achieved_at": pb.achieved_at,
        }
        for pb in pb_rows
    ]

    history = [
        {
            "room_code": room.code,
            "platform": room.platform,
            "solved": rp.total_solved,
            "problem_count": room.problem_count,
            "total_solve_seconds": rp.total_solve_seconds,
            "no_time_limit": room.no_time_limit,
            "completed_at": room.completed_at,
        }
        for rp, room in finished_rows[:30]
    ]

    upsolve_rows = (
        db.query(UpsolveItem)
        .filter(UpsolveItem.user_id == user.id)
        .order_by(UpsolveItem.is_solved.asc(), UpsolveItem.added_at.desc())
        .all()
    )
    upsolve_list = [
        {
            "id": item.id,
            "platform": item.platform,
            "problem_key": item.problem_key,
            "title": item.title,
            "difficulty_label": item.difficulty_label,
            "tags": json.loads(item.tags_json or "[]"),
            "url": item.url,
            "is_solved": item.is_solved,
            "solved_at": item.solved_at,
            "added_at": item.added_at,
        }
        for item in upsolve_rows
    ]

    return {
        "total_sessions": total_sessions,
        "problems_solved": problems_solved,
        "current_streak": current_streak,
        "best_streak": best_streak,
        "avg_solve_time_by_rating": avg_by_rating,
        "personal_bests": personal_bests,
        "history": history,
        "upsolve_list": upsolve_list,
    }
