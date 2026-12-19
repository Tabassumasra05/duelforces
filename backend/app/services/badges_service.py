"""Achievement and badge evaluation engine for duel, battle, quick match, coding volume, CF rank, and consistency."""

import json
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    CodeforcesProfileCache,
    Duel,
    LeetCodeProfileCache,
    Notification,
    Room,
    RoomPlayer,
    RoomPlayerProblem,
    User,
    UserBadge,
)

BADGE_CATALOG = {
    "first_duel": ("First Duel", "Completed your first coding duel."),
    "first_win": ("First Win", "Won your first coding duel."),
    "first_quick_match": ("First Quick Match", "Completed your first ranked Quick Match."),
    "battle_winner": ("Battle Winner", "Finished 1st in a Battle Room."),
    "podium_10": ("Podium x10", "Finished in the top 3 in 10 Battle Rooms."),
    "room_host_10": ("Room Host", "Hosted 10 completed games."),
    "wins_10": ("10 Duel Wins", "Won 10 coding duels."),
    "wins_50": ("50 Duel Wins", "Won 50 coding duels."),
    "streak_3": ("3-Win Streak", "Won 3 duels in a row."),
    "streak_5": ("5-Win Streak", "Won 5 duels in a row."),
    "giant_slayer": ("Giant Slayer", "Defeated an opponent rated 200+ Duel Elo higher."),
    "speed_demon": ("Speed Demon", "Solved a duel problem in under 5 minutes."),
    "clean_sweep": ("Clean Sweep", "Won a match with 3+ problems solving every problem."),
    "platform_master": ("Platform Master", "Won games on both Codeforces and LeetCode."),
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
    "first_practice": ("First Practice", "Completed your first Solo Practice session."),
    "practice_streak_7": ("Practice Streak 7", "Practiced 7 days in a row in Solo Practice."),
    "practice_streak_30": ("Practice Streak 30", "Practiced 30 days in a row in Solo Practice."),
    "practice_100": ("100 Practice Problems", "Solved 100 problems in Solo Practice sessions."),
}


def _award(
    db: Session,
    user_id: int,
    slug: str,
    existing_slugs: set[str],
    newly_awarded: list[UserBadge],
    duel_id: int | None = None,
    room_id: int | None = None,
    link: str | None = None,
) -> None:
    if slug in existing_slugs:
        return
    if db.query(UserBadge.id).filter(UserBadge.user_id == user_id, UserBadge.slug == slug).first() is not None:
        existing_slugs.add(slug)
        return

    name, desc = BADGE_CATALOG[slug]
    badge = UserBadge(
        user_id=user_id,
        slug=slug,
        name=name,
        description=desc,
        duel_id=duel_id,
        room_id=room_id,
    )
    # Use a savepoint so concurrent badge checks never crash or create duplicates.
    try:
        with db.begin_nested():
            db.add(badge)
            db.flush()
    except IntegrityError:
        existing_slugs.add(slug)
        return

    db.add(
        Notification(
            user_id=user_id,
            kind="badge",
            title=f"Badge Unlocked: {name}",
            body=desc,
            link=link,
        )
    )
    existing_slugs.add(slug)
    newly_awarded.append(badge)


def evaluate_badges_for_user(
    db: Session,
    user: User,
    triggering_duel: Duel | None = None,
    triggering_room: Room | None = None,
) -> list[UserBadge]:
    """Check all badge criteria for a user and persist any newly unlocked badges."""
    existing_slugs = {
        b.slug for b in db.query(UserBadge).filter(UserBadge.user_id == user.id).all()
    }
    newly_awarded: list[UserBadge] = []
    duel_id = triggering_duel.id if triggering_duel else None
    room_id = triggering_room.id if triggering_room else None
    link = f"/room/{triggering_room.code}" if triggering_room else (f"/duels/{duel_id}" if duel_id else None)

    # 1. Duel count, wins, streaks
    if user.duels_played >= 1:
        _award(db, user.id, "first_duel", existing_slugs, newly_awarded, duel_id, room_id, link)
    if user.duel_wins >= 1:
        _award(db, user.id, "first_win", existing_slugs, newly_awarded, duel_id, room_id, link)
    if user.duel_wins >= 10:
        _award(db, user.id, "wins_10", existing_slugs, newly_awarded, duel_id, room_id, link)
    if user.duel_wins >= 50:
        _award(db, user.id, "wins_50", existing_slugs, newly_awarded, duel_id, room_id, link)
    if user.best_streak >= 3:
        _award(db, user.id, "streak_3", existing_slugs, newly_awarded, duel_id, room_id, link)
    if user.best_streak >= 5:
        _award(db, user.id, "streak_5", existing_slugs, newly_awarded, duel_id, room_id, link)

    # 2. Room-wide competitive milestones (exclude SOLO practice from duel/host/platform awards)
    finished_rps = (
        db.query(RoomPlayer, Room)
        .join(Room, Room.id == RoomPlayer.room_id)
        .filter(RoomPlayer.user_id == user.id, Room.status == "FINISHED", Room.mode != "SOLO")
        .all()
    )
    if any(r.mode == "QUICK_MATCH" for _, r in finished_rps):
        _award(db, user.id, "first_quick_match", existing_slugs, newly_awarded, duel_id, room_id, link)

    battle_podiums = 0
    battle_wins = 0
    won_platforms = {
        d.platform
        for d in db.query(Duel).filter(Duel.status == "completed", Duel.winner_id == user.id).all()
    }
    for rp, r in finished_rps:
        if rp.final_rank == 1:
            won_platforms.add(r.platform)
        if r.mode == "BATTLE":
            if rp.final_rank == 1:
                battle_wins += 1
            if rp.final_rank is not None and rp.final_rank <= 3:
                battle_podiums += 1

    if battle_wins >= 1:
        _award(db, user.id, "battle_winner", existing_slugs, newly_awarded, duel_id, room_id, link)
    if battle_podiums >= 10:
        _award(db, user.id, "podium_10", existing_slugs, newly_awarded, duel_id, room_id, link)

    hosted_count = db.query(Room).filter(Room.host_id == user.id, Room.status == "FINISHED", Room.mode != "SOLO").count()
    if hosted_count >= 10:
        _award(db, user.id, "room_host_10", existing_slugs, newly_awarded, duel_id, room_id, link)

    if "codeforces" in won_platforms and "leetcode" in won_platforms:
        _award(db, user.id, "platform_master", existing_slugs, newly_awarded, duel_id, room_id, link)

    # 2B. Solo Practice badges
    from app.services import practice_service
    finished_solo = (
        db.query(RoomPlayer, Room)
        .join(Room, Room.id == RoomPlayer.room_id)
        .filter(RoomPlayer.user_id == user.id, Room.status == "FINISHED", Room.mode == "SOLO")
        .all()
    )
    if finished_solo:
        _award(db, user.id, "first_practice", existing_slugs, newly_awarded, duel_id, room_id, link)
        total_practice_solved = sum(rp.total_solved for rp, _ in finished_solo)
        if total_practice_solved >= 100:
            _award(db, user.id, "practice_100", existing_slugs, newly_awarded, duel_id, room_id, link)
        practice_dates = [(r.completed_at or r.created_at).date() for _, r in finished_solo]
        cur_p_streak, best_p_streak = practice_service.compute_practice_streaks(practice_dates)
        if max(cur_p_streak, best_p_streak) >= 7:
            _award(db, user.id, "practice_streak_7", existing_slugs, newly_awarded, duel_id, room_id, link)
        if max(cur_p_streak, best_p_streak) >= 30:
            _award(db, user.id, "practice_streak_30", existing_slugs, newly_awarded, duel_id, room_id, link)

    # 3A. Triggering legacy Duel badges
    if triggering_duel and triggering_duel.status == "completed":
        is_challenger = triggering_duel.challenger_id == user.id
        role = "challenger" if is_challenger else "opponent"

        for p in triggering_duel.problems:
            st = getattr(p, f"{role}_status")
            sec = getattr(p, f"{role}_solve_seconds")
            if st == "solved" and sec is not None and sec < 300:
                _award(db, user.id, "speed_demon", existing_slugs, newly_awarded, duel_id, room_id, link)
                break

        if triggering_duel.winner_id == user.id:
            my_before = triggering_duel.challenger_rating_before if is_challenger else triggering_duel.opponent_rating_before
            opp_before = triggering_duel.opponent_rating_before if is_challenger else triggering_duel.challenger_rating_before
            if my_before is not None and opp_before is not None and (opp_before - my_before) >= 200:
                _award(db, user.id, "giant_slayer", existing_slugs, newly_awarded, duel_id, room_id, link)

            if triggering_duel.problem_count >= 3:
                solved_cnt = sum(1 for p in triggering_duel.problems if getattr(p, f"{role}_status") == "solved")
                if solved_cnt == triggering_duel.problem_count:
                    _award(db, user.id, "clean_sweep", existing_slugs, newly_awarded, duel_id, room_id, link)

    # 3B. Triggering competitive Room badges (Speed Demon, Giant Slayer, Clean Sweep)
    if triggering_room and triggering_room.status == "FINISHED" and triggering_room.mode != "SOLO":
        my_rp = next((p for p in triggering_room.players if p.user_id == user.id), None)
        if my_rp:
            my_cells = (
                db.query(RoomPlayerProblem)
                .filter(
                    RoomPlayerProblem.room_id == triggering_room.id,
                    RoomPlayerProblem.user_id == user.id,
                    RoomPlayerProblem.status == "solved",
                )
                .all()
            )
            if any(c.solve_seconds is not None and c.solve_seconds < 300 for c in my_cells):
                _award(db, user.id, "speed_demon", existing_slugs, newly_awarded, duel_id, room_id, link)

            if my_rp.final_rank == 1:
                # Beat someone 200+ rating higher who ranked worse
                beat_giant = any(
                    p.user_id != user.id
                    and (p.final_rank or 999) > 1
                    and p.rating_before is not None
                    and my_rp.rating_before is not None
                    and (p.rating_before - my_rp.rating_before) >= 200
                    for p in triggering_room.players
                )
                if beat_giant:
                    _award(db, user.id, "giant_slayer", existing_slugs, newly_awarded, duel_id, room_id, link)

                if triggering_room.problem_count >= 3 and my_rp.total_solved == triggering_room.problem_count:
                    _award(db, user.id, "clean_sweep", existing_slugs, newly_awarded, duel_id, room_id, link)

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
            _award(db, user.id, slug, existing_slugs, newly_awarded, duel_id, room_id, link)

    if cf_cache:
        peak_cf = max(cf_cache.rating or 0, cf_cache.max_rating or 0)
        for threshold, slug in (
            (1200, "cf_pupil"),
            (1400, "cf_specialist"),
            (1600, "cf_expert"),
            (1900, "cf_cm_plus"),
        ):
            if peak_cf >= threshold:
                _award(db, user.id, slug, existing_slugs, newly_awarded, duel_id, room_id, link)

    active_days = set()
    if cf_cache and cf_cache.active_days_60d_json:
        active_days.update(json.loads(cf_cache.active_days_60d_json))
    if lc_cache and lc_cache.active_days_60d_json:
        active_days.update(json.loads(lc_cache.active_days_60d_json))
    if len(active_days) >= 7:
        _award(db, user.id, "consistency_7", existing_slugs, newly_awarded, duel_id, room_id, link)
    if len(active_days) >= 30:
        _award(db, user.id, "consistency_30", existing_slugs, newly_awarded, duel_id, room_id, link)

    if newly_awarded:
        db.commit()
    return newly_awarded
