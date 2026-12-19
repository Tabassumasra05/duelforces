"""Leaderboard endpoints: Coding Activity (CF + LC solved) and Duel Elo (min 3 rated games, mode & platform filters)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_active_user
from app.models import CodeforcesProfileCache, Duel, LeetCodeProfileCache, Room, User

router = APIRouter(prefix="/api/leaderboards", tags=["leaderboards"])


@router.get("/coding")
def coding_activity_leaderboard(
    institute: str = Query(default=""),
    country: str = Query(default=""),
    sort_by: str = Query(default="combined"),
    order: str = Query(default="desc"),
    viewer: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Rank verified players by combined solved count (CF unique solved + LC solved)."""
    query = db.query(User).filter(User.is_verified == True, User.is_banned == False)  # noqa: E712
    if institute.strip():
        query = query.filter(User.institute.ilike(f"%{institute.strip()}%"))
    if country.strip():
        query = query.filter(User.country.ilike(f"%{country.strip()}%"))
    users = query.all()

    uids = [u.id for u in users]
    cf_map = {
        c.user_id: c
        for c in db.query(CodeforcesProfileCache).filter(CodeforcesProfileCache.user_id.in_(uids)).all()
    } if uids else {}
    lc_map = {
        c.user_id: c
        for c in db.query(LeetCodeProfileCache).filter(LeetCodeProfileCache.user_id.in_(uids)).all()
    } if uids else {}

    rows = []
    for u in users:
        cf_c = cf_map.get(u.id)
        lc_c = lc_map.get(u.id)
        cf_solved = cf_c.unique_solved_count if cf_c else 0
        cf_rating = cf_c.rating if cf_c else None
        lc_solved = lc_c.total_solved if lc_c else 0
        lc_contest_rating = round(lc_c.contest_rating, 1) if (lc_c and lc_c.contest_rating is not None) else None
        combined = cf_solved + lc_solved

        rows.append(
            {
                "user_id": u.id,
                "username": u.username,
                "full_name": u.full_name,
                "institute": u.institute,
                "country": u.country,
                "cf_solved": cf_solved,
                "cf_rating": cf_rating,
                "lc_solved": lc_solved,
                "lc_contest_rating": lc_contest_rating,
                "combined_solved": combined,
                "is_me": u.id == viewer.id,
            }
        )

    sort_key_map = {
        "combined": lambda r: (r["combined_solved"], r["cf_rating"] or 0),
        "cf_solved": lambda r: r["cf_solved"],
        "cf_rating": lambda r: r["cf_rating"] or -1,
        "lc_solved": lambda r: r["lc_solved"],
        "lc_contest_rating": lambda r: r["lc_contest_rating"] or -1,
    }
    key_fn = sort_key_map.get(sort_by, sort_key_map["combined"])
    rows.sort(key=key_fn, reverse=(order.lower() != "asc"))

    for idx, row in enumerate(rows, start=1):
        row["rank"] = idx
    return rows


@router.get("/duel")
def duel_leaderboard(
    institute: str = Query(default=""),
    country: str = Query(default=""),
    platform: str = Query(default="all"),
    mode: str = Query(default="all"),  # all, quick_match, duel, battle
    viewer: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Rank verified players by Duel Elo (min 3 completed rated games across rooms & duels)."""
    query = db.query(User).filter(User.is_verified == True, User.is_banned == False)  # noqa: E712
    if institute.strip():
        query = query.filter(User.institute.ilike(f"%{institute.strip()}%"))
    if country.strip():
        query = query.filter(User.country.ilike(f"%{country.strip()}%"))
    users = query.all()
    user_map = {u.id: u for u in users}

    rated_counts: dict[int, int] = {uid: 0 for uid in user_map}
    mode_stats: dict[int, dict[str, int]] = {
        uid: {"played": 0, "wins": 0, "losses": 0, "draws": 0} for uid in user_map
    }
    mode_norm = mode.strip().lower()

    # 1. Legacy 1v1 Duels (count as mode="duel")
    for d in db.query(Duel).filter(Duel.status == "completed").all():
        for uid in (d.challenger_id, d.opponent_id):
            if uid not in user_map:
                continue
            if d.is_rated:
                rated_counts[uid] += 1
            if platform != "all" and d.platform != platform:
                continue
            if mode_norm not in ("all", "duel"):
                continue
            st = mode_stats[uid]
            st["played"] += 1
            if d.is_draw:
                st["draws"] += 1
            elif d.winner_id == uid:
                st["wins"] += 1
            else:
                st["losses"] += 1

    # 2. Rooms (DUEL, BATTLE, QUICK_MATCH — never count SOLO practice)
    for room in db.query(Room).filter(Room.status == "FINISHED", Room.mode != "SOLO").all():
        rank_ones = sum(1 for p in room.players if p.final_rank == 1)
        is_top_tie = rank_ones > 1
        r_mode = room.mode.lower()
        for rp in room.players:
            if rp.user_id not in user_map:
                continue
            if room.is_rated:
                rated_counts[rp.user_id] += 1
            if platform != "all" and room.platform != platform:
                continue
            if mode_norm != "all" and r_mode != mode_norm:
                continue
            st = mode_stats[rp.user_id]
            st["played"] += 1
            if is_top_tie and rp.final_rank == 1:
                st["draws"] += 1
            elif rp.final_rank == 1:
                st["wins"] += 1
            else:
                st["losses"] += 1

    rows = []
    for u in users:
        if rated_counts.get(u.id, 0) < 3:
            continue
        st = mode_stats[u.id]
        played = st["played"]
        win_rate = round((st["wins"] / played) * 100, 1) if played else 0.0
        rows.append(
            {
                "user_id": u.id,
                "username": u.username,
                "full_name": u.full_name,
                "institute": u.institute,
                "country": u.country,
                "played": played,
                "wins": st["wins"],
                "losses": st["losses"],
                "draws": st["draws"],
                "win_rate": win_rate,
                "duel_rating": u.duel_rating,
                "best_streak": u.best_streak,
                "rated_duels": rated_counts[u.id],
                "is_me": u.id == viewer.id,
            }
        )

    rows.sort(key=lambda r: (r["duel_rating"], r["wins"]), reverse=True)
    for idx, row in enumerate(rows, start=1):
        row["rank"] = idx
    return rows
