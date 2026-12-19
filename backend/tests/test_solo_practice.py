"""Tests for Solo Practice mode: smart defaults, problem exclusion, 3-reroll limit, ending rules, streaks, badges, upsolve list, and personal bests."""

from datetime import timedelta, timezone
import json

from app.database import utcnow
from app.models import (
    CodeforcesProblem,
    CodeforcesProfileCache,
    DuelRatingHistory,
    LeetCodeProblem,
    LeetCodeProfileCache,
    PersonalBest,
    Room,
    RoomPlayer,
    RoomProblem,
    UpsolveItem,
    User,
    UserBadge,
)
from app.security import hash_secret
from app.services import badges_service, codeforces_service, leetcode_service, practice_service, room_engine


def _create_user(db_session, username: str, email: str, cf_handle: str | None = None, lc_username: str | None = None) -> User:
    u = User(
        email=email,
        username=username,
        full_name=username,
        password_hash=hash_secret("Password1"),
        cf_handle=cf_handle,
        lc_username=lc_username,
    )
    db_session.add(u)
    db_session.commit()
    db_session.refresh(u)
    return u


def _seed_cf_problems(db_session, items):
    for cid, idx, rating, tags in items:
        if not db_session.query(CodeforcesProblem).filter_by(contest_id=cid, problem_index=idx).first():
            db_session.add(
                CodeforcesProblem(
                    contest_id=cid,
                    problem_index=idx,
                    name=f"CF {cid}{idx}",
                    rating=rating,
                    tags_json=json.dumps(tags),
                    contest_year=2025,
                )
            )
    db_session.commit()


def _seed_lc_problems(db_session, items):
    for slug, diff, tags in items:
        if not db_session.query(LeetCodeProblem).filter_by(slug=slug).first():
            db_session.add(
                LeetCodeProblem(
                    slug=slug,
                    title=slug.replace("-", " ").title(),
                    difficulty=diff,
                    tags_json=json.dumps(tags),
                    is_paid_only=False,
                )
            )
    db_session.commit()


def test_solo_smart_defaults_from_profile(client, db_session):
    # User 1: CF rating 1444 with weak tags + sparse LC
    u1 = _create_user(db_session, "solo_cf", "solo_cf@example.com", cf_handle="cf_solo1", lc_username="lc_solo1")
    db_session.add(
        CodeforcesProfileCache(
            user_id=u1.id,
            handle="cf_solo1",
            rating=1444,
            max_rating=1520,
            weak_tags_json=json.dumps(["dp", "graphs"]),
        )
    )
    db_session.add(
        LeetCodeProfileCache(
            user_id=u1.id,
            username="lc_solo1",
            total_solved=80,
            easy_solved=20,
            medium_solved=45,
            hard_solved=15,
        )
    )
    db_session.commit()

    client.post("/api/auth/login", json={"identifier": "solo_cf", "password": "Password1"})
    resp = client.get("/api/rooms/solo/defaults")
    assert resp.status_code == 200
    data = resp.json()
    assert data["cf_min_rating"] == 1400
    assert data["cf_max_rating"] == 1600
    assert data["cf_increasing_max_rating"] == 1700
    assert "dp" in data["weak_topics"]
    assert "dp" in data["include_tags"]
    assert "1444" in data["reasons"]["cf_rating"]
    assert "dp" in data["reasons"]["topics"]
    assert data["lc_difficulties"][0] in ("Medium", "Hard")
    assert 10 <= data["duration_minutes"] <= 180

    # User 2: Unrated / brand-new profile falls back to 800-1000 and no topic filter
    _create_user(db_session, "solo_new", "solo_new@example.com")
    client.post("/api/auth/login", json={"identifier": "solo_new", "password": "Password1"})
    resp2 = client.get("/api/rooms/solo/defaults")
    assert resp2.status_code == 200
    data2 = resp2.json()
    assert data2["cf_min_rating"] == 800
    assert data2["cf_max_rating"] == 1000
    assert data2["include_tags"] == []
    assert "unrated" in data2["reasons"]["cf_rating"].lower()


def test_solo_problem_exclusion_and_three_reroll_limit_cf_and_lc(client, db_session, monkeypatch):
    _create_user(db_session, "solo_mix", "solo_mix@example.com", cf_handle="cf_smix", lc_username="lc_smix")
    _seed_cf_problems(
        db_session,
        [
            (200, "A", 1200, ["greedy"]),  # solved -> must be excluded
            (200, "B", 1200, ["greedy"]),  # attempted -> must be excluded
            (201, "A", 1200, ["greedy"]),
            (202, "A", 1200, ["greedy"]),
            (203, "A", 1200, ["greedy"]),
        ],
    )
    _seed_lc_problems(
        db_session,
        [
            ("already-solved-lc", "Medium", ["Array"]),
            ("fresh-lc-1", "Medium", ["Array"]),
            ("fresh-lc-2", "Medium", ["Array"]),
            ("fresh-lc-3", "Medium", ["Array"]),
        ],
    )

    monkeypatch.setattr(codeforces_service, "ensure_cf_problemset_cached", lambda db, force=False: None)
    monkeypatch.setattr(leetcode_service, "ensure_lc_problemset_cached", lambda db, force=False: None)
    monkeypatch.setattr(codeforces_service, "get_cf_solved_and_attempted", lambda h: ({(200, "A")}, {(200, "B")}))
    monkeypatch.setattr(
        leetcode_service,
        "fetch_lc_recent_ac_slugs",
        lambda u: [{"slug": "already-solved-lc", "timestamp": 100}],
    )

    client.post("/api/auth/login", json={"identifier": "solo_mix", "password": "Password1"})
    create = client.post(
        "/api/rooms",
        json={
            "mode": "SOLO",
            "platform": "mix",
            "problem_count": 2,
            "cf_count": 1,
            "lc_count": 1,
            "cf_min_rating": 1200,
            "cf_max_rating": 1200,
            "lc_difficulties": ["Medium"],
            "include_tags": [],
            "no_time_limit": True,
        },
    )
    assert create.status_code == 201
    room = create.json()
    assert room["mode"] == "SOLO"
    assert room["status"] == "READY_CHECK"
    assert room["is_rated"] is False
    assert room["no_time_limit"] is True
    assert room["max_rerolls"] == 3

    keys = {p["problem_key"] for p in room["problems"]}
    assert "200:A" not in keys
    assert "200:B" not in keys
    assert "already-solved-lc" not in keys

    # Single active game at a time applies to SOLO too.
    dup = client.post(
        "/api/rooms",
        json={"mode": "SOLO", "platform": "codeforces", "problem_count": 1, "cf_min_rating": 1200, "cf_max_rating": 1200, "duration_minutes": 20},
    )
    assert dup.status_code == 400

    # Solo allows 3 re-rolls total across BOTH Codeforces and LeetCode problems.
    cf_prob = next(p for p in room["problems"] if p["platform"] == "codeforces")
    r1 = client.post(f"/api/rooms/{room['code']}/reroll", json={"room_problem_id": cf_prob["id"]})
    assert r1.status_code == 200

    lc_prob = next(p for p in r1.json()["problems"] if p["platform"] == "leetcode")
    r2 = client.post(f"/api/rooms/{room['code']}/reroll", json={"room_problem_id": lc_prob["id"]})
    assert r2.status_code == 200

    cf_prob2 = next(p for p in r2.json()["problems"] if p["platform"] == "codeforces")
    r3 = client.post(f"/api/rooms/{room['code']}/reroll", json={"room_problem_id": cf_prob2["id"]})
    assert r3.status_code == 200

    # 4th re-roll is blocked.
    lc_prob2 = next(p for p in r3.json()["problems"] if p["platform"] == "leetcode")
    r4 = client.post(f"/api/rooms/{room['code']}/reroll", json={"room_problem_id": lc_prob2["id"]})
    assert r4.status_code == 400
    assert "3 re-rolls" in r4.json()["detail"]

    # Clicking Start (/ready) transitions straight to LIVE with null end_time (no time limit).
    start = client.post(f"/api/rooms/{room['code']}/ready")
    assert start.status_code == 200
    live = start.json()
    assert live["status"] == "LIVE"
    assert live["end_time"] is None

    # SOLO sessions never show up in Open Rooms or Live Now.
    assert all(r["code"] != room["code"] for r in client.get("/api/rooms/open").json())
    assert all(r["code"] != room["code"] for r in client.get("/api/rooms/live").json())


def test_solo_ending_no_elo_upsolve_autocomplete_personal_bests_and_badges(client, db_session, monkeypatch):
    u = _create_user(db_session, "solo_ace", "solo_ace@example.com", cf_handle="cf_ace", lc_username="lc_ace")
    u2 = _create_user(db_session, "other_u", "other_u@example.com")
    _seed_cf_problems(
        db_session,
        [
            (300, "A", 1400, ["dp"]),
            (300, "B", 1400, ["graphs"]),
            (301, "A", 1400, ["dp"]),
        ],
    )
    monkeypatch.setattr(codeforces_service, "ensure_cf_problemset_cached", lambda db, force=False: None)
    monkeypatch.setattr(codeforces_service, "get_cf_solved_and_attempted", lambda h: (set(), set()))

    # Prevent background shared poller from resetting our explicit live check test.
    monkeypatch.setattr(codeforces_service, "fetch_recent_status", lambda count=1000: [])
    monkeypatch.setattr(codeforces_service, "fetch_user_status", lambda h, count=50: [])

    client.post("/api/auth/login", json={"identifier": "solo_ace", "password": "Password1"})
    create = client.post(
        "/api/rooms",
        json={
            "mode": "SOLO",
            "platform": "codeforces",
            "problem_count": 2,
            "cf_min_rating": 1400,
            "cf_max_rating": 1400,
            "include_tags": [],
            "duration_minutes": 40,
        },
    )
    code1 = create.json()["code"]
    client.post(f"/api/rooms/{code1}/ready")

    room1 = db_session.query(Room).filter(Room.code == code1).first()
    room1.start_time = utcnow() - timedelta(minutes=10)
    room1.end_time = utcnow() + timedelta(minutes=30)
    db_session.commit()

    probs1 = db_session.query(RoomProblem).filter(RoomProblem.room_id == room1.id).order_by(RoomProblem.position.asc()).all()
    p1_cid, p1_idx = probs1[0].problem_key.split(":", 1)
    p2_cid, p2_idx = probs1[1].problem_key.split(":", 1)

    ts_solve_1 = int(room1.start_time.replace(tzinfo=timezone.utc).timestamp()) + 120  # 2 minutes
    monkeypatch.setattr(
        codeforces_service,
        "fetch_user_status",
        lambda h, count=50: [
            {"id": 9001, "contestId": int(p1_cid), "problem": {"contestId": int(p1_cid), "index": p1_idx}, "verdict": "OK", "creationTimeSeconds": ts_solve_1}
        ],
    )
    # Trigger per-player refresh + then "End Practice" early.
    ref_resp = client.post(f"/api/rooms/{code1}/players/solo_ace/refresh")
    assert ref_resp.status_code == 200
    assert ref_resp.json()["players"][0]["total_solved"] == 1

    end_resp = client.post(f"/api/rooms/{code1}/give-up")
    assert end_resp.status_code == 200
    finished1 = end_resp.json()
    assert finished1["status"] == "FINISHED"
    assert finished1["players"][0]["gave_up"] is False
    assert len(finished1["new_personal_bests"]) == 1
    assert "New personal best for 1400-rated problems!" in finished1["new_personal_bests"][0]["message"]

    # Check zero Elo or competitive duel impact + Practice Again rematch works.
    db_session.refresh(u)
    assert u.duel_rating == 1200
    assert db_session.query(DuelRatingHistory).filter(DuelRatingHistory.user_id == u.id).count() == 0
    badges = {b.slug for b in db_session.query(UserBadge).filter(UserBadge.user_id == u.id).all()}
    assert "first_practice" in badges
    assert client.get("/api/leaderboards/duel").json() == []

    # Unsolved problem P2 was added to Upsolve List automatically.
    ups = db_session.query(UpsolveItem).filter(UpsolveItem.user_id == u.id).all()
    assert len(ups) == 1
    assert ups[0].problem_key == probs1[1].problem_key
    assert ups[0].is_solved is False

    # Later, user solves P2 on Codeforces -> profile/sync auto-marks it solved!
    db_session.add(
        CodeforcesProfileCache(
            user_id=u.id,
            handle="cf_ace",
            rating=1400,
            recent_accepted_json=json.dumps([{"contestId": int(p2_cid), "index": p2_idx, "name": probs1[1].title, "rating": 1400, "time": utcnow().isoformat()}]),
            fetched_at=utcnow(),
        )
    )
    db_session.commit()
    prof = client.get("/api/users/solo_ace/profile").json()
    assert prof["duel_stats"]["played"] == 0
    assert prof["practice"]["total_sessions"] == 1
    assert prof["practice"]["problems_solved"] == 1
    assert prof["practice"]["current_streak"] == 1
    assert prof["practice"]["upsolve_list"][0]["is_solved"] is True

    # Manual delete works for owner, forbidden for another user.
    item_id = prof["practice"]["upsolve_list"][0]["id"]
    client.post("/api/auth/login", json={"identifier": "other_u", "password": "Password1"})
    assert client.delete(f"/api/rooms/upsolve/{item_id}").status_code == 404
    client.post("/api/auth/login", json={"identifier": "solo_ace", "password": "Password1"})
    assert client.delete(f"/api/rooms/upsolve/{item_id}").status_code == 200
    assert db_session.query(UpsolveItem).filter(UpsolveItem.id == item_id).first() is None

    # Now beat the personal best via a faster solve (45s vs 120s) using Practice Again (rematch)!
    rematch = client.post(f"/api/rooms/{code1}/rematch")
    assert rematch.status_code == 201
    code2 = rematch.json()["code"]
    assert code2 != code1
    assert rematch.json()["mode"] == "SOLO"
    assert rematch.json()["status"] == "READY_CHECK"

    client.post(f"/api/rooms/{code2}/ready")
    room2 = db_session.query(Room).filter(Room.code == code2).first()
    room2.start_time = utcnow() - timedelta(minutes=2)
    room2.end_time = utcnow() + timedelta(minutes=38)
    db_session.commit()

    probs2 = db_session.query(RoomProblem).filter(RoomProblem.room_id == room2.id).order_by(RoomProblem.position.asc()).all()
    ts_fast = int(room2.start_time.replace(tzinfo=timezone.utc).timestamp()) + 45
    monkeypatch.setattr(
        codeforces_service,
        "fetch_user_status",
        lambda h, count=50: [
            {
                "id": 9100 + idx,
                "contestId": int(p.problem_key.split(":")[0]),
                "problem": {"contestId": int(p.problem_key.split(":")[0]), "index": p.problem_key.split(":")[1]},
                "verdict": "OK",
                "creationTimeSeconds": ts_fast,
            }
            for idx, p in enumerate(probs2)
        ],
    )
    # Solving all problems in SOLO ends the practice session automatically.
    db_session.refresh(u)
    u.last_quick_checked_at = None
    db_session.commit()
    assert client.post(f"/api/rooms/{code2}/players/solo_ace/refresh").status_code == 200
    pb_row = db_session.query(PersonalBest).filter(PersonalBest.user_id == u.id, PersonalBest.bucket == "1400").first()
    assert pb_row is not None
    assert pb_row.best_solve_seconds == 45
    finished2 = client.get(f"/api/rooms/{code2}").json()
    assert finished2["status"] == "FINISHED"
    assert any("1400-rated" in m["message"] for m in finished2["new_personal_bests"])


def test_solo_practice_streaks_badges_and_lc_upsolve(client, db_session):
    u = _create_user(db_session, "streak_u", "streak@example.com", cf_handle="cf_st", lc_username="lc_st")
    now = utcnow()
    # Seed 7 consecutive days of finished SOLO sessions totaling 100 solved problems.
    for day_offset in range(7):
        solved = 15 if day_offset < 6 else 10  # 6*15 + 10 = 100
        room = Room(
            code=f"STRK0{day_offset}",
            host_id=u.id,
            mode="SOLO",
            max_players=1,
            platform="codeforces",
            problem_count=solved,
            duration_minutes=30,
            is_rated=False,
            status="FINISHED",
            expires_at=now + timedelta(minutes=30),
            created_at=now - timedelta(days=day_offset),
            completed_at=now - timedelta(days=day_offset),
        )
        db_session.add(room)
        db_session.flush()
        db_session.add(RoomPlayer(room_id=room.id, user_id=u.id, total_solved=solved, is_ready=True, final_rank=1))

    # Seed a pending LeetCode UpsolveItem and verify sync marks it solved.
    db_session.add(
        UpsolveItem(
            user_id=u.id,
            platform="leetcode",
            problem_key="two-sum",
            title="Two Sum",
            difficulty_label="Easy",
            tags_json='["Array"]',
            url="https://leetcode.com/problems/two-sum/",
            is_solved=False,
            added_at=now,
        )
    )
    db_session.commit()

    practice_service.mark_upsolves_solved_from_lc(db_session, u.id, {"two-sum"})
    badges_service.evaluate_badges_for_user(db_session, u)
    up = db_session.query(UpsolveItem).filter(UpsolveItem.user_id == u.id, UpsolveItem.problem_key == "two-sum").first()
    assert up.is_solved is True

    client.post("/api/auth/login", json={"identifier": "streak_u", "password": "Password1"})
    prof = client.get("/api/users/streak_u/profile").json()
    assert prof["practice"]["current_streak"] == 7
    assert prof["practice"]["best_streak"] == 7
    assert prof["practice"]["problems_solved"] == 100
    slugs = {b["slug"] for b in prof["badges"]}
    assert "first_practice" in slugs
    assert "practice_streak_7" in slugs
    assert "practice_100" in slugs
