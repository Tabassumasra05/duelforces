"""Achievement and badge evaluation engine for duel milestones, coding volume, CF rank, and consistency."""

import json
from sqlalchemy.orm import Session

from app.models import (
    CodeforcesProfileCache,
    Duel,
    LeetCodeProfileCache,
    Notification,
    User,
    UserBadge,
)

BADGE_CATALOG = {
    "first_duel": ("First Duel", "Completed your first 1v1 duel."),
    "first_win": ("First Win", "Won your first 1v1 duel."),
    "wins_10": ("10 Duel Wins", "Won 10 coding duels."),
    "wins_50": ("50 Duel Wins", "Won 50 coding duels."),
    "streak_3": ("3-Win Streak", "Won 3 duels in a row."),
    "streak_5": ("5-Win Streak", "Won 5 duels in a row."),
    "giant_slayer": ("Giant Slayer", "Defeated an opponent rated 200+ Duel Elo higher."),
    "speed_demon": ("Speed Demon", "Solved a duel problem in under 5 minutes."),
    "clean_sweep": ("Clean Sweep", "Won a 3 or 5 problem duel solving every problem."),
    "platform_master": ("Platform Master", "Won duels on both Codeforces and LeetCode."),
    "solved_100": ("100 Solved", "Solved 100+ combined problems across CF and LeetCode."),
    "solved_250": ("250 Solved", "Solved 250+ combined problems across CF and LeetCode."),
    "solved_500": ("500 Solved", "Solved 500+ combined problems across CF and LeetCode."),
    "solved_1000": ("1000 Solved", "Solved 1000+ combined problems across CF and LeetCode."),
    "cf_pupil": ("CF Pupil", "Reached 1200+ rating on Codeforces."),
    "cf_specialist": ("CF Specialist", "Reached 1400+ rating on Codeforces."),
    "cf_expert": ("CF Expert", "Reached 1600+ rating on Codeforces."),
    "cf_cm_plus": ("CF Candidate Master+", "Reached 1900+ rating on Codeforces."),
    "consistency_7": ("7-Day Consistency", "Solved problems on 7+ different days in the last 60 days."),
    "consistency_30": ("30-Day Consistency", "Solved problems on 30+ different days in the last 60 days."),
}


def _award(
    db: Session,
    user_id: int,
    slug: str,
    existing_slugs: set[str],
    newly_awarded: list[UserBadge],
    duel_id: int | None = None,
) -> None:
    if slug in existing_slugs:
        return
    name, desc = BADGE_CATALOG[slug]
    badge = UserBadge(
        user_id=user_id,
        slug=slug,
        name=name,
        description=desc,
        duel_id=duel_id,
    )
    db.add(badge)
    db.add(
        Notification(
            user_id=user_id,
            kind="badge",
            title=f"Badge Unlocked: {name}",
            body=desc,
            link=f"/duels/{duel_id}" if duel_id else None,
        )
    )
    existing_slugs.add(slug)
    newly_awarded.append(badge)


def evaluate_badges_for_user(
    db: Session,
    user: User,
    triggering_duel: Duel | None = None,
    triggering_room=None,
) -> list[UserBadge]:
    """Check all badge criteria for a user and persist any newly unlocked badges."""
    existing_slugs = {
        b.slug for b in db.query(UserBadge).filter(UserBadge.user_id == user.id).all()
    }
    newly_awarded: list[UserBadge] = []
    duel_id = triggering_duel.id if triggering_duel else None

    # 1. Duel count, wins, streaks
    if user.duels_played >= 1:
        _award(db, user.id, "first_duel", existing_slugs, newly_awarded, duel_id)
    if user.duel_wins >= 1:
        _award(db, user.id, "first_win", existing_slugs, newly_awarded, duel_id)
    if user.duel_wins >= 10:
        _award(db, user.id, "wins_10", existing_slugs, newly_awarded, duel_id)
    if user.duel_wins >= 50:
        _award(db, user.id, "wins_50", existing_slugs, newly_awarded, duel_id)
    if user.best_streak >= 3:
        _award(db, user.id, "streak_3", existing_slugs, newly_awarded, duel_id)
    if user.best_streak >= 5:
        _award(db, user.id, "streak_5", existing_slugs, newly_awarded, duel_id)

    # 2. Platform Master (won on both CF and LC)
    won_platforms = {
        d.platform
        for d in db.query(Duel).filter(Duel.status == "completed", Duel.winner_id == user.id).all()
    }
    if "codeforces" in won_platforms and "leetcode" in won_platforms:
        _award(db, user.id, "platform_master", existing_slugs, newly_awarded, duel_id)

    # 3. Triggering-duel specific badges: Giant Slayer, Speed Demon, Clean Sweep
    if triggering_duel and triggering_duel.status == "completed":
        is_challenger = triggering_duel.challenger_id == user.id
        role = "challenger" if is_challenger else "opponent"

        # Speed Demon: any problem solved in < 300 seconds
        for p in triggering_duel.problems:
            st = getattr(p, f"{role}_status")
            sec = getattr(p, f"{role}_solve_seconds")
            if st == "solved" and sec is not None and sec < 300:
                _award(db, user.id, "speed_demon", existing_slugs, newly_awarded, duel_id)
                break

        if triggering_duel.winner_id == user.id:
            # Giant Slayer: beat someone 200+ duel rating higher before the match
            my_before = (
                triggering_duel.challenger_rating_before
                if is_challenger
                else triggering_duel.opponent_rating_before
            )
            opp_before = (
                triggering_duel.opponent_rating_before
                if is_challenger
                else triggering_duel.challenger_rating_before
            )
            if my_before is not None and opp_before is not None and (opp_before - my_before) >= 200:
                _award(db, user.id, "giant_slayer", existing_slugs, newly_awarded, duel_id)

            # Clean Sweep: win a 3 or 5 problem duel solving every problem
            if triggering_duel.problem_count in (3, 5):
                solved_cnt = sum(1 for p in triggering_duel.problems if getattr(p, f"{role}_status") == "solved")
                if solved_cnt == triggering_duel.problem_count:
                    _award(db, user.id, "clean_sweep", existing_slugs, newly_awarded, duel_id)

    # 4. Combined solved, CF rank, and 60-day consistency
    cf_cache = db.query(CodeforcesProfileCache).filter(CodeforcesProfileCache.user_id == user.id).first()
    lc_cache = db.query(LeetCodeProfileCache).filter(LeetCodeProfileCache.user_id == user.id).first()

    combined_solved = (cf_cache.unique_solved_count if cf_cache else 0) + (lc_cache.total_solved if lc_cache else 0)
    for threshold, slug in (
        (100, "solved_100"),
        (250, "solved_250"),
        (500, "solved_500"),
        (1000, "solved_1000"),
    ):
        if combined_solved >= threshold:
            _award(db, user.id, slug, existing_slugs, newly_awarded, duel_id)

    if cf_cache:
        peak_cf = max(cf_cache.rating or 0, cf_cache.max_rating or 0)
        for threshold, slug in (
            (1200, "cf_pupil"),
            (1400, "cf_specialist"),
            (1600, "cf_expert"),
            (1900, "cf_cm_plus"),
        ):
            if peak_cf >= threshold:
                _award(db, user.id, slug, existing_slugs, newly_awarded, duel_id)

    active_days = set()
    if cf_cache and cf_cache.active_days_60d_json:
        active_days.update(json.loads(cf_cache.active_days_60d_json))
    if lc_cache and lc_cache.active_days_60d_json:
        active_days.update(json.loads(lc_cache.active_days_60d_json))
    if len(active_days) >= 7:
        _award(db, user.id, "consistency_7", existing_slugs, newly_awarded, duel_id)
    if len(active_days) >= 30:
        _award(db, user.id, "consistency_30", existing_slugs, newly_awarded, duel_id)

    if newly_awarded:
        db.commit()
    return newly_awarded
