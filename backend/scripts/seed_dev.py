"""Dev-only seed script: creates 10 demo users across institutes & ratings, finished Rooms (Quick Match, Duel, Battle), and badges.

Usage (from backend/):
    .venv\\Scripts\\python.exe scripts\\seed_dev.py
"""

from datetime import timedelta
import json
from pathlib import Path
import sys

# Ensure backend/ is on sys.path when executed directly as a script.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import Base, SessionLocal, engine, utcnow  # noqa: E402
from app.models import (  # noqa: E402
    CodeforcesProblem,
    CodeforcesProfileCache,
    LeetCodeProblem,
    LeetCodeProfileCache,
    Room,
    RoomPlayer,
    RoomPlayerProblem,
    RoomProblem,
    User,
)
from app.security import hash_secret  # noqa: E402
from app.services import badges_service, mock_provider, room_engine  # noqa: E402

DEMO_USERS = [
    ("asra@example.com", "asra63", "Asra Tabassum", "IIIT Allahabad", "India", "asra_cf", "asra_lc", 1320),
    ("aarav@example.com", "aarav12", "Aarav Sharma", "IIIT Allahabad", "India", "aarav_cf", "aarav_lc", 1240),
    ("diya@example.com", "diya19", "Diya Verma", "NIT Trichy", "India", "diya_cf", "diya_lc", 1180),
    ("kabir@example.com", "kabir08", "Kabir Nair", "IIT Bombay", "India", "kabir_cf", "kabir_lc", 1410),
    ("meera@example.com", "meera41", "Meera Iyer", "BITS Pilani", "India", "meera_cf", "meera_lc", 1360),
    ("rohan@example.com", "rohan27", "Rohan Kulkarni", "IIIT Hyderabad", "India", "rohan_cf", "rohan_lc", 1120),
    ("tanya@example.com", "tanya05", "Tanya Gupta", "DTU", "India", "tanya_cf", "tanya_lc", 1260),
    ("liam@example.com", "liam99", "Liam Chen", "NUS", "Singapore", "liam_cf", "liam_lc", 1490),
    ("sophia@example.com", "sophia14", "Sophia Kim", "MIT", "USA", "sophia_cf", "sophia_lc", 1290),
    ("admin@iiita.ac.in", "admin", "DuelForces Admin", "IIIT Allahabad", "India", "admin_cf", "admin_lc", 1200),
]


def seed() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(User).count() > 0:
            print("Database already has users. Skipping seed to avoid overwriting existing data.")
            return

        now = utcnow()
        pw_hash = hash_secret("Password1")
        users: list[User] = []

        for email, username, name, institute, country, cf_h, lc_u, rating in DEMO_USERS:
            u = User(
                email=email,
                username=username,
                full_name=name,
                password_hash=pw_hash,
                institute=institute,
                country=country,
                bio=f"Competitive programmer from {institute} ({country}).",
                is_verified=True,
                cf_handle=cf_h,
                lc_username=lc_u,
                duel_rating=rating,
                last_seen_at=now,
            )
            db.add(u)
            users.append(u)
        db.commit()
        for u in users:
            db.refresh(u)

        # Populate CF and LC problemset caches
        cf_probs, cf_years = mock_provider.mock_cf_problemset()
        for p in cf_probs:
            db.add(
                CodeforcesProblem(
                    contest_id=p["contestId"],
                    problem_index=p["index"],
                    name=p["name"],
                    rating=p["rating"],
                    tags_json=json.dumps(p["tags"]),
                    contest_year=cf_years.get(p["contestId"]),
                )
            )
        for q in mock_provider.mock_lc_problemset():
            db.add(
                LeetCodeProblem(
                    slug=q["titleSlug"],
                    title=q["title"],
                    difficulty=q["difficulty"],
                    tags_json=json.dumps([t["name"] for t in q["topicTags"]]),
                    is_paid_only=bool(q["paidOnly"]),
                )
            )
        db.commit()

        # Populate CF & LC profile caches
        for idx, u in enumerate(users):
            info = mock_provider.mock_cf_user_info(u.cf_handle)
            hist = mock_provider.mock_cf_user_rating(u.cf_handle)
            lc = mock_provider.mock_lc_user_bundle(u.lc_username)
            db.add(
                CodeforcesProfileCache(
                    user_id=u.id,
                    handle=u.cf_handle,
                    rating=info["rating"],
                    max_rating=info["maxRating"],
                    rank=info["rank"],
                    max_rank=info["maxRank"],
                    unique_solved_count=80 + idx * 30,
                    rating_history_json=json.dumps(hist),
                    solved_by_rating_json=json.dumps({"800": 25, "1000": 25, "1200": 20 + idx * 4, "1400": 10 + idx * 3}),
                    top_tags_json=json.dumps([{"tag": "greedy", "count": 40}, {"tag": "dp", "count": 25}, {"tag": "math", "count": 20}]),
                    recent_accepted_json=json.dumps([{"contestId": 1990, "index": "B", "name": "Array Craft", "rating": 1200, "creationTimeSeconds": int(now.timestamp()) - 3600, "url": "https://codeforces.com/problemset/problem/1990/B"}]),
                    active_days_60d_json=json.dumps(lc["active_days_60d"]),
                )
            )
            db.add(
                LeetCodeProfileCache(
                    user_id=u.id,
                    username=u.lc_username,
                    total_solved=lc["total_solved"] + idx * 14,
                    easy_solved=lc["easy_solved"],
                    medium_solved=lc["medium_solved"],
                    hard_solved=lc["hard_solved"] + idx * 2,
                    contest_rating=lc["contest_rating"],
                    recent_accepted_json=json.dumps(lc["recent_accepted"]),
                    active_days_60d_json=json.dumps(lc["active_days_60d"]),
                )
            )
        db.commit()

        # Seed finished Rooms across QUICK_MATCH, DUEL, and BATTLE so leaderboards & profiles are rich
        room_specs = [
            ("QUICK_MATCH", "codeforces", 1, True, [users[0], users[1]], [1, 0]),
            ("QUICK_MATCH", "leetcode", 1, True, [users[0], users[2]], [1, 0]),
            ("DUEL", "mix", 3, True, [users[0], users[3]], [3, 1]),
            ("DUEL", "codeforces", 1, True, [users[1], users[2]], [1, 0]),
            ("DUEL", "leetcode", 3, False, [users[2], users[5]], [2, 2]),
            ("BATTLE", "codeforces", 3, True, [users[0], users[1], users[2], users[3]], [3, 2, 1, 0]),
            ("BATTLE", "leetcode", 3, True, [users[3], users[4], users[5], users[6]], [3, 2, 1, 0]),
            ("BATTLE", "mix", 3, True, [users[7], users[8], users[0], users[4]], [3, 2, 1, 0]),
            ("QUICK_MATCH", "codeforces", 1, True, [users[3], users[7]], [0, 1]),
        ]

        for idx, (mode, plat, cnt, rated, players, solved_counts) in enumerate(room_specs):
            start = now - timedelta(days=9 - idx, minutes=40)
            end = start + timedelta(minutes=30)
            room = Room(
                code=f"SEED{idx + 10}"[:6],
                host_id=players[0].id,
                mode=mode,
                max_players=len(players),
                is_public=False,
                platform=plat,
                problem_count=cnt,
                cf_count=cnt if plat == "codeforces" else (cnt - 1 if plat == "mix" else 0),
                lc_count=cnt if plat == "leetcode" else (1 if plat == "mix" else 0),
                duration_minutes=30,
                is_rated=rated,
                status="LIVE",
                expires_at=start,
                start_time=start,
                end_time=end,
            )
            db.add(room)
            db.flush()

            rps = []
            for p_idx, u in enumerate(players):
                rp = RoomPlayer(
                    room_id=room.id,
                    user_id=u.id,
                    is_ready=True,
                    total_solved=solved_counts[p_idx],
                    total_solve_seconds=solved_counts[p_idx] * (200 + p_idx * 90),
                )
                db.add(rp)
                rps.append(rp)

            for prob_i in range(cnt):
                p_plat = "leetcode" if (plat == "leetcode" or (plat == "mix" and prob_i == cnt - 1)) else "codeforces"
                prob = RoomProblem(
                    room_id=room.id,
                    position=prob_i,
                    platform=p_plat,
                    problem_key=f"{1990 + prob_i}:B" if p_plat == "codeforces" else "two-sum",
                    title=f"Sample {p_plat.upper()} Problem #{prob_i + 1}",
                    difficulty_label="1200" if p_plat == "codeforces" else "Medium",
                    url="https://codeforces.com/problemset/problem/1990/B" if p_plat == "codeforces" else "https://leetcode.com/problems/two-sum/",
                )
                db.add(prob)
                db.flush()
                for p_idx, u in enumerate(players):
                    solved_here = prob_i < solved_counts[p_idx]
                    db.add(
                        RoomPlayerProblem(
                            room_id=room.id,
                            room_problem_id=prob.id,
                            user_id=u.id,
                            status="solved" if solved_here else "not_tried",
                            solve_seconds=(200 + p_idx * 90) if solved_here else None,
                        )
                    )

            db.commit()
            db.refresh(room)
            room_engine.finalize_room(db, room)

        for u in users:
            badges_service.evaluate_badges_for_user(db, u)

        print("Seeded 10 demo users (password: Password1), Quick Match / Duel / Battle rooms, caches, and badges!")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
