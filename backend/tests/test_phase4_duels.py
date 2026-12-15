"""Phase 4 tests: Duel creation, selection, ready check, re-roll, timestamp scoring, Mix, Elo, and limits."""

from datetime import timedelta, timezone
import json

from app.database import utcnow
from app.models import CodeforcesProblem, Duel, LeetCodeProblem, User
from app.services import codeforces_service, leetcode_service


def _create_verified_player(client, captured_otps, db_session, email, username, cf_handle=None, lc_username=None):
    reg = client.post(
        "/api/auth/register",
        json={"full_name": username, "username": username, "email": email, "password": "Password1"},
    )
    assert reg.status_code == 201, reg.text
    otp = [o["code"] for o in captured_otps if o["email"] == email][-1]
    client.post("/api/auth/verify-otp", json={"email": email, "otp": otp})
    u = db_session.query(User).filter(User.username == username).first()
    u.cf_handle = cf_handle
    u.lc_username = lc_username
    db_session.commit()
    return u


def _seed_cf_problems(db_session):
    problems = [
        CodeforcesProblem(contest_id=100, problem_index="A", name="OldSolved", rating=1200, tags_json='["dp"]', contest_year=2020),
        CodeforcesProblem(contest_id=101, problem_index="A", name="OldAttempted", rating=1200, tags_json='["dp"]', contest_year=2023),
        CodeforcesProblem(contest_id=102, problem_index="A", name="ExcludedTag", rating=1200, tags_json='["geometry"]', contest_year=2024),
        CodeforcesProblem(contest_id=103, problem_index="A", name="TooOldYear", rating=1200, tags_json='["dp"]', contest_year=2021),
        CodeforcesProblem(contest_id=200, problem_index="B", name="ValidCF1", rating=1200, tags_json='["dp"]', contest_year=2024),
        CodeforcesProblem(contest_id=201, problem_index="C", name="ValidCF2", rating=1400, tags_json='["dp"]', contest_year=2025),
    ]
    db_session.add_all(problems)
    db_session.commit()


def _seed_lc_problems(db_session):
    problems = [
        LeetCodeProblem(slug="solved-recent", title="Solved Recent", difficulty="Easy", tags_json='["Array"]', is_paid_only=False),
        LeetCodeProblem(slug="paid-only", title="Paid Only", difficulty="Easy", tags_json='["Array"]', is_paid_only=True),
        LeetCodeProblem(slug="lc-easy-1", title="LC Easy 1", difficulty="Easy", tags_json='["Array"]', is_paid_only=False),
        LeetCodeProblem(slug="lc-easy-2", title="LC Easy 2", difficulty="Easy", tags_json='["Array"]', is_paid_only=False),
        LeetCodeProblem(slug="lc-easy-3", title="LC Easy 3", difficulty="Easy", tags_json='["Array"]', is_paid_only=False),
        LeetCodeProblem(slug="lc-easy-4", title="LC Easy 4", difficulty="Easy", tags_json='["Array"]', is_paid_only=False),
        LeetCodeProblem(slug="lc-med-1", title="LC Med 1", difficulty="Medium", tags_json='["DP"]', is_paid_only=False),
    ]
    db_session.add_all(problems)
    db_session.commit()


def test_duration_validation_and_limits_and_expiry(client, captured_otps, db_session):
    _create_verified_player(client, captured_otps, db_session, "iit2025001@iiita.ac.in", "player1", cf_handle="cf_p1")
    client.post("/api/auth/logout")
    _create_verified_player(client, captured_otps, db_session, "iit2025002@iiita.ac.in", "player2", cf_handle="cf_p2")

    # Invalid durations (9, 181, 30.5)
    for bad_dur in [9, 181]:
        r = client.post(
            "/api/duels",
            json={"opponent_username": "player1", "platform": "codeforces", "problem_count": 1, "duration_minutes": bad_dur},
        )
        assert r.status_code == 400
    r_float = client.post(
        "/api/duels",
        json={"opponent_username": "player1", "platform": "codeforces", "problem_count": 1, "duration_minutes": 15.5},
    )
    assert r_float.status_code == 422

    # Max 5 pending outgoing invitations
    duel_ids = []
    for _ in range(5):
        ok = client.post(
            "/api/duels",
            json={"opponent_username": "player1", "platform": "codeforces", "problem_count": 1, "duration_minutes": 25},
        )
        assert ok.status_code == 201
        duel_ids.append(ok.json()["id"])

    sixth = client.post(
        "/api/duels",
        json={"opponent_username": "player1", "platform": "codeforces", "problem_count": 1, "duration_minutes": 25},
    )
    assert sixth.status_code == 400
    assert "5 pending" in sixth.json()["detail"]

    # Expire one invitation after 10 minutes
    d0 = db_session.query(Duel).filter(Duel.id == duel_ids[0]).first()
    d0.invite_expires_at = utcnow() - timedelta(minutes=1)
    db_session.commit()

    client.post("/api/auth/login", json={"email": "iit2025001@iiita.ac.in", "password": "Password1"})
    exp_accept = client.post(f"/api/duels/{duel_ids[0]}/accept")
    assert exp_accept.status_code == 400
    assert "expired" in exp_accept.json()["detail"].lower()


def test_cf_selection_and_timestamp_scoring_and_elo(client, captured_otps, db_session, monkeypatch):
    _create_verified_player(client, captured_otps, db_session, "iit2025010@iiita.ac.in", "alice", cf_handle="cf_alice")
    client.post("/api/auth/logout")
    _create_verified_player(client, captured_otps, db_session, "iit2025011@iiita.ac.in", "bob", cf_handle="cf_bob")
    _seed_cf_problems(db_session)

    monkeypatch.setattr(codeforces_service, "ensure_cf_problemset_cached", lambda db, force=False: None)
    # Alice solved 100:A, Bob attempted 101:A -> neither may be picked
    def fake_hist(handle):
        if handle == "cf_alice":
            return ({(100, "A")}, {(100, "A")})
        return (set(), {(101, "A")})

    monkeypatch.setattr(codeforces_service, "get_cf_solved_and_attempted", fake_hist)

    # Bob challenges Alice: rating 1200-1400, include dp, exclude geometry, freshness > 2022 -> only 200:B and 201:C qualify
    r = client.post(
        "/api/duels",
        json={
            "opponent_username": "alice",
            "platform": "codeforces",
            "problem_count": 1,
            "cf_min_rating": 1200,
            "cf_max_rating": 1200,
            "cf_min_year": 2022,
            "include_tags": ["dp"],
            "exclude_tags": ["geometry"],
            "duration_minutes": 30,
            "is_rated": True,
        },
    )
    assert r.status_code == 201
    duel_id = r.json()["id"]

    client.post("/api/auth/login", json={"email": "iit2025010@iiita.ac.in", "password": "Password1"})
    acc = client.post(f"/api/duels/{duel_id}/accept")
    assert acc.status_code == 200, acc.text
    assert acc.json()["problems"][0]["problem_key"] == "200:B"

    # Both ready up
    assert client.post(f"/api/duels/{duel_id}/ready").status_code == 200
    client.post("/api/auth/login", json={"email": "iit2025011@iiita.ac.in", "password": "Password1"})
    ready2 = client.post(f"/api/duels/{duel_id}/ready")
    assert ready2.json()["status"] == "active"

    # Set deterministic start_time & end_time in the past to verify timestamp bounds and post-end_time rejection
    d = db_session.query(Duel).filter(Duel.id == duel_id).first()
    d.start_time = utcnow() - timedelta(minutes=35)
    d.end_time = d.start_time + timedelta(minutes=30)
    d.last_checked_at = None
    db_session.commit()

    start_ts = int(d.start_time.replace(tzinfo=timezone.utc).timestamp())
    end_ts = int(d.end_time.replace(tzinfo=timezone.utc).timestamp())

    # Alice solved at +120s; Bob solved AFTER end_time (+10s past end) -> Bob's AC must be ignored!
    def fake_status(handle, count=100):
        if handle == "cf_alice":
            return [{"problem": {"contestId": 200, "index": "B"}, "verdict": "OK", "creationTimeSeconds": start_ts + 120}]
        return [{"problem": {"contestId": 200, "index": "B"}, "verdict": "OK", "creationTimeSeconds": end_ts + 10}]

    monkeypatch.setattr(codeforces_service, "fetch_user_status", fake_status)

    res = client.get(f"/api/duels/{duel_id}")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "completed"
    alice_user = db_session.query(User).filter(User.username == "alice").first()
    bob_user = db_session.query(User).filter(User.username == "bob").first()
    assert data["winner_id"] == alice_user.id
    # Elo K=32 on equal 1200 rating -> +16 / -16
    assert alice_user.duel_rating == 1216
    assert bob_user.duel_rating == 1184


def test_lc_exclusion_reroll_limits_and_ready_timeout(client, captured_otps, db_session, monkeypatch):
    _create_verified_player(client, captured_otps, db_session, "iit2025020@iiita.ac.in", "lc1", lc_username="lc_u1")
    client.post("/api/auth/logout")
    _create_verified_player(client, captured_otps, db_session, "iit2025021@iiita.ac.in", "lc2", lc_username="lc_u2")
    _seed_lc_problems(db_session)

    monkeypatch.setattr(leetcode_service, "ensure_lc_problemset_cached", lambda db, force=False: None)
    monkeypatch.setattr(
        leetcode_service,
        "fetch_lc_recent_ac_slugs",
        lambda u: [{"slug": "solved-recent", "timestamp": 1700000000}],
    )

    c = client.post(
        "/api/duels",
        json={
            "opponent_username": "lc1",
            "platform": "leetcode",
            "problem_count": 1,
            "lc_difficulties": ["Easy"],
            "duration_minutes": 20,
            "is_rated": False,
        },
    )
    duel_id = c.json()["id"]

    client.post("/api/auth/login", json={"email": "iit2025020@iiita.ac.in", "password": "Password1"})
    acc = client.post(f"/api/duels/{duel_id}/accept").json()
    prob = acc["problems"][0]
    assert prob["problem_key"] not in ("solved-recent", "paid-only")

    # Max 2 re-rolls per player
    r1 = client.post(f"/api/duels/{duel_id}/reroll", json={"duel_problem_id": prob["id"]})
    assert r1.status_code == 200
    r2 = client.post(f"/api/duels/{duel_id}/reroll", json={"duel_problem_id": prob["id"]})
    assert r2.status_code == 200
    r3 = client.post(f"/api/duels/{duel_id}/reroll", json={"duel_problem_id": prob["id"]})
    assert r3.status_code == 400

    # Ready timeout (3 minutes) auto-cancels duel
    d = db_session.query(Duel).filter(Duel.id == duel_id).first()
    d.ready_deadline = utcnow() - timedelta(seconds=5)
    db_session.commit()
    detail = client.get(f"/api/duels/{duel_id}").json()
    assert detail["status"] == "cancelled"


def test_mix_scoring_tiebreak_and_draw(client, captured_otps, db_session, monkeypatch):
    _create_verified_player(client, captured_otps, db_session, "iit2025030@iiita.ac.in", "mix1", cf_handle="cf_m1", lc_username="lc_m1")
    client.post("/api/auth/logout")
    _create_verified_player(client, captured_otps, db_session, "iit2025031@iiita.ac.in", "mix2", cf_handle="cf_m2", lc_username="lc_m2")
    _seed_cf_problems(db_session)
    _seed_lc_problems(db_session)

    monkeypatch.setattr(codeforces_service, "ensure_cf_problemset_cached", lambda db, force=False: None)
    monkeypatch.setattr(codeforces_service, "get_cf_solved_and_attempted", lambda h: (set(), set()))
    monkeypatch.setattr(leetcode_service, "ensure_lc_problemset_cached", lambda db, force=False: None)
    monkeypatch.setattr(leetcode_service, "fetch_lc_recent_ac_slugs", lambda u: [])

    # Mix 3 problems: 1 CF + 2 LC -> tie-break by lower total time
    c = client.post(
        "/api/duels",
        json={
            "opponent_username": "mix1",
            "platform": "mix",
            "problem_count": 3,
            "cf_count": 1,
            "lc_count": 2,
            "cf_min_rating": 1200,
            "cf_max_rating": 1400,
            "lc_difficulties": ["Easy", "Medium"],
            "duration_minutes": 45,
            "is_rated": True,
        },
    )
    assert c.status_code == 201
    duel_id = c.json()["id"]

    client.post("/api/auth/login", json={"email": "iit2025030@iiita.ac.in", "password": "Password1"})
    client.post(f"/api/duels/{duel_id}/accept")
    client.post(f"/api/duels/{duel_id}/ready")
    client.post("/api/auth/login", json={"email": "iit2025031@iiita.ac.in", "password": "Password1"})
    client.post(f"/api/duels/{duel_id}/ready")

    d = db_session.query(Duel).filter(Duel.id == duel_id).first()
    d.start_time = utcnow() - timedelta(minutes=50)
    d.end_time = d.start_time + timedelta(minutes=45)
    d.last_checked_at = None
    db_session.commit()
    start_ts = int(d.start_time.replace(tzinfo=timezone.utc).timestamp())

    cf_prob = [p for p in d.problems if p.platform == "codeforces"][0]
    lc_probs = [p for p in d.problems if p.platform == "leetcode"]
    cf_cid, cf_idx = cf_prob.problem_key.split(":")

    # Both solve 1 CF + 1 LC (total 2 each), but m1 solved faster (100+200=300s vs 300+400=700s)
    monkeypatch.setattr(
        codeforces_service,
        "fetch_user_status",
        lambda h, count=100: [
            {"problem": {"contestId": int(cf_cid), "index": cf_idx}, "verdict": "OK", "creationTimeSeconds": start_ts + (100 if h == "cf_m1" else 300)}
        ],
    )
    monkeypatch.setattr(
        leetcode_service,
        "fetch_lc_recent_ac_slugs",
        lambda u: [{"slug": lc_probs[0].problem_key, "timestamp": start_ts + (200 if u == "lc_m1" else 400)}],
    )

    res = client.get(f"/api/duels/{duel_id}").json()
    assert res["status"] == "completed"
    mix1 = db_session.query(User).filter(User.username == "mix1").first()
    assert res["winner_id"] == mix1.id
    assert res["is_draw"] is False
