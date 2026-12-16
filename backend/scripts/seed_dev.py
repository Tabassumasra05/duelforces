"""Dev-only seed script: creates 8 demo IIITA students, mock handles, finished duels, and badges.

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
    CodeforcesProfileCache,
    Duel,
    DuelProblem,
    LeetCodeProfileCache,
    User,
)
from app.security import hash_secret  # noqa: E402
from app.services import badges_service, codeforces_service, duel_engine, leetcode_service, mock_provider  # noqa: E402

DEMO_STUDENTS = [
    ("asra@example.com", "asra63", "Asra Tabassum", "IIIT Allahabad", "India", "asra_cf", "asra_lc"),
    ("aarav@example.com", "aarav12", "Aarav Sharma", "IIIT Allahabad", "India", "aarav_cf", "aarav_lc"),
    ("diya@example.com", "diya19", "Diya Verma", "NIT Trichy", "India", "diya_cf", "diya_lc"),
    ("kabir@example.com", "kabir08", "Kabir Nair", "IIT Bombay", "India", "kabir_cf", "kabir_lc"),
    ("meera@example.com", "meera41", "Meera Iyer", "BITS Pilani", "India", "meera_cf", "meera_lc"),
    ("rohan@example.com", "rohan27", "Rohan Kulkarni", "IIIT Hyderabad", "India", "rohan_cf", "rohan_lc"),
    ("tanya@example.com", "tanya05", "Tanya Gupta", "DTU", "India", "tanya_cf", "tanya_lc"),
    ("liam@example.com", "liam99", "Liam Chen", "NUS", "Singapore", "liam_cf", "liam_lc"),
    ("sophia@example.com", "sophia14", "Sophia Kim", "MIT", "USA", "sophia_cf", "sophia_lc"),
    ("admin@iiita.ac.in", "admin", "DuelForces Admin", "IIIT Allahabad", "India", "admin_cf", "admin_lc"),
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

        for email, username, name, institute, country, cf_h, lc_u in DEMO_STUDENTS:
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
                last_seen_at=now,
            )
            db.add(u)
            users.append(u)
        db.commit()
        for u in users:
            db.refresh(u)

        # Populate problemset caches from mock_provider directly (independent of MOCK_MODE env).
        cf_probs, cf_years = mock_provider.mock_cf_problemset()
        for p in cf_probs:
            from app.models import CodeforcesProblem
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
            from app.models import LeetCodeProblem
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

        # Populate CF and LC caches for all 8 students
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
                    unique_solved_count=80 + idx * 35,
                    rating_history_json=json.dumps(hist),
                    solved_by_rating_json=json.dumps({"800": 30, "1000": 25, "1200": 20 + idx * 5, "1400": 10 + idx * 4}),
                    top_tags_json=json.dumps([{"tag": "greedy", "count": 40}, {"tag": "dp", "count": 25}, {"tag": "math", "count": 20}]),
                    recent_accepted_json=json.dumps([{"contestId": 1990, "index": "B", "name": "Array Craft", "rating": 1200, "creationTimeSeconds": int(now.timestamp()) - 3600, "url": "https://codeforces.com/problemset/problem/1990/B"}]),
                    active_days_60d_json=json.dumps(lc["active_days_60d"]),
                )
            )
            db.add(
                LeetCodeProfileCache(
                    user_id=u.id,
                    username=u.lc_username,
                    total_solved=lc["total_solved"] + idx * 15,
                    easy_solved=lc["easy_solved"],
                    medium_solved=lc["medium_solved"],
                    hard_solved=lc["hard_solved"] + idx * 3,
                    contest_rating=lc["contest_rating"],
                    recent_accepted_json=json.dumps(lc["recent_accepted"]),
                    active_days_60d_json=json.dumps(lc["active_days_60d"]),
                )
            )
        db.commit()

        # Create finished duels across CF, LC, Mix and sizes 1, 3, 5
        finished_specs = [
            (users[0], users[1], "codeforces", 1, True, users[0].id),
            (users[0], users[2], "leetcode", 3, True, users[0].id),
            (users[0], users[3], "mix", 5, True, users[0].id),
            (users[1], users[2], "codeforces", 3, True, users[1].id),
            (users[1], users[3], "leetcode", 1, True, users[1].id),
            (users[1], users[4], "mix", 3, True, users[4].id),
            (users[2], users[4], "codeforces", 1, True, users[4].id),
            (users[2], users[5], "leetcode", 3, False, None),  # Unrated draw
            (users[4], users[5], "codeforces", 5, True, users[4].id),
        ]

        for idx, (c_u, o_u, plat, cnt, rated, win_id) in enumerate(finished_specs):
            start = now - timedelta(days=10 - idx, minutes=40)
            end = start + timedelta(minutes=30)
            d = Duel(
                challenger_id=c_u.id,
                opponent_id=o_u.id,
                platform=plat,
                problem_count=cnt,
                cf_count=cnt if plat == "codeforces" else (cnt - 1 if plat == "mix" else 0),
                lc_count=cnt if plat == "leetcode" else (1 if plat == "mix" else 0),
                duration_minutes=30,
                is_rated=rated,
                status="active",
                invite_expires_at=start,
                start_time=start,
                end_time=end,
            )
            db.add(d)
            db.commit()

            for p_i in range(cnt):
                p_plat = "leetcode" if (plat == "leetcode" or (plat == "mix" and p_i == cnt - 1)) else "codeforces"
                c_won = win_id == c_u.id
                o_won = win_id == o_u.id
                db.add(
                    DuelProblem(
                        duel_id=d.id,
                        position=p_i,
                        platform=p_plat,
                        problem_key=f"{1990 + p_i}:B" if p_plat == "codeforces" else "two-sum",
                        title=f"Sample {p_plat.upper()} Problem #{p_i + 1}",
                        difficulty_label="1200" if p_plat == "codeforces" else "Medium",
                        url="https://codeforces.com/problemset/problem/1990/B" if p_plat == "codeforces" else "https://leetcode.com/problems/two-sum/",
                        challenger_status="solved" if (c_won or win_id is None) else "not_tried",
                        challenger_solve_seconds=240 + p_i * 180 if (c_won or win_id is None) else None,
                        opponent_status="solved" if (o_won or win_id is None) else "not_tried",
                        opponent_solve_seconds=240 + p_i * 180 if (o_won or win_id is None) else None,
                    )
                )
            db.commit()
            db.refresh(d)
            duel_engine.finalize_duel(db, d)

        for u in users:
            badges_service.evaluate_badges_for_user(db, u)

        print("Seeded 8 demo students (password: Password1), finished duels, caches, and badges!")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
