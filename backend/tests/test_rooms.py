"""Phase 2 (v2) tests: Room codes, join/leave/kick/host transfer, handle checks, 30m expiry, multi-player selection, ready timeout."""

from datetime import timedelta

from app.database import utcnow
from app.models import CodeforcesProblem, Room, User
from app.services import codeforces_service, room_engine


def _signup_user(client, db_session, email, username, cf_handle=None, lc_username=None):
    res = client.post(
        "/api/auth/register",
        json={"full_name": username, "username": username, "email": email, "password": "Password1", "confirm_password": "Password1"},
    )
    assert res.status_code == 201, res.text
    u = db_session.query(User).filter(User.username == username).first()
    u.cf_handle = cf_handle
    u.lc_username = lc_username
    db_session.commit()
    return u


def test_room_code_format_join_kick_host_transfer_and_handle_check(client, db_session):
    _signup_user(client, db_session, "u1@example.com", "host1", cf_handle="cf_host1")
    client.post("/api/auth/logout")
    _signup_user(client, db_session, "u2@example.com", "guest2", cf_handle=None)  # no CF handle!
    client.post("/api/auth/logout")
    _signup_user(client, db_session, "u3@example.com", "guest3", cf_handle="cf_guest3")

    client.post("/api/auth/login", json={"identifier": "host1", "password": "Password1"})
    created = client.post(
        "/api/rooms",
        json={"mode": "BATTLE", "max_players": 5, "is_public": True, "platform": "codeforces", "problem_count": 1, "duration_minutes": 30},
    )
    assert created.status_code == 201, created.text
    room = created.json()
    code = room["code"]
    assert len(code) == 6
    assert all(ch in room_engine.ROOM_CODE_ALPHABET for ch in code)
    assert not any(bad in code for bad in ("0", "O", "1", "I"))

    # Appears in Open Rooms because is_public=True
    assert any(r["code"] == code for r in client.get("/api/rooms/open").json())

    # guest2 lacks CF handle -> rejected with missing_platform="codeforces"
    client.post("/api/auth/login", json={"identifier": "guest2", "password": "Password1"})
    no_handle = client.post("/api/rooms/join", json={"code": code.lower()})
    assert no_handle.status_code == 400
    assert no_handle.json()["missing_platform"] == "codeforces"

    # guest3 has CF handle -> joins with lowercase code
    client.post("/api/auth/login", json={"identifier": "guest3", "password": "Password1"})
    joined = client.post("/api/rooms/join", json={"code": code.lower()})
    assert joined.status_code == 200
    assert len(joined.json()["players"]) == 2

    # guest3 cannot join a second active room
    second = client.post("/api/rooms", json={"mode": "DUEL", "platform": "codeforces", "problem_count": 1, "duration_minutes": 30})
    assert second.status_code == 400

    # Host kicks guest3, guest3 rejoins, then host leaves -> host passes to guest3!
    client.post("/api/auth/login", json={"identifier": "host1", "password": "Password1"})
    kicked = client.post(f"/api/rooms/{code}/kick/guest3")
    assert kicked.status_code == 200
    assert len(kicked.json()["players"]) == 1

    client.post("/api/auth/login", json={"identifier": "guest3", "password": "Password1"})
    assert client.post("/api/rooms/join", json={"code": code}).status_code == 200

    client.post("/api/auth/login", json={"identifier": "host1", "password": "Password1"})
    left = client.post(f"/api/rooms/{code}/leave")
    assert left.status_code == 200
    assert left.json()["host_username"] == "guest3"

    # Last player leaves -> room cancelled
    client.post("/api/auth/login", json={"identifier": "guest3", "password": "Password1"})
    empty_leave = client.post(f"/api/rooms/{code}/leave")
    assert empty_leave.json()["status"] == "CANCELLED"


def test_room_30m_expiry_multiplayer_exclusion_and_ready_timeout(client, db_session, monkeypatch):
    _signup_user(client, db_session, "b1@example.com", "bp1", cf_handle="cf_bp1")
    client.post("/api/auth/logout")
    _signup_user(client, db_session, "b2@example.com", "bp2", cf_handle="cf_bp2")
    client.post("/api/auth/logout")
    _signup_user(client, db_session, "b3@example.com", "bp3", cf_handle="cf_bp3")
    client.post("/api/auth/logout")
    _signup_user(client, db_session, "b4@example.com", "bp4", cf_handle="cf_bp4")

    # Seed CF problems: 101:A solved by bp1, 102:A attempted by bp3, 103:A unsolved by all 4
    db_session.add_all([
        CodeforcesProblem(contest_id=101, problem_index="A", name="P101", rating=1200, tags_json='["math"]', contest_year=2024),
        CodeforcesProblem(contest_id=102, problem_index="A", name="P102", rating=1200, tags_json='["math"]', contest_year=2024),
        CodeforcesProblem(contest_id=103, problem_index="A", name="P103", rating=1200, tags_json='["math"]', contest_year=2024),
    ])
    db_session.commit()
    monkeypatch.setattr(codeforces_service, "ensure_cf_problemset_cached", lambda db, force=False: None)
    monkeypatch.setattr(
        codeforces_service,
        "get_cf_solved_and_attempted",
        lambda h: ({(101, "A")}, {(101, "A")}) if h == "cf_bp1" else ((set(), {(102, "A")}) if h == "cf_bp3" else (set(), set())),
    )

    # Test 30m lobby expiry
    client.post("/api/auth/login", json={"identifier": "bp1", "password": "Password1"})
    exp_code = client.post("/api/rooms", json={"mode": "DUEL", "platform": "codeforces", "problem_count": 1, "duration_minutes": 30}).json()["code"]
    r_exp = db_session.query(Room).filter(Room.code == exp_code).first()
    r_exp.expires_at = utcnow() - timedelta(minutes=1)
    db_session.commit()
    assert client.get(f"/api/rooms/{exp_code}").json()["status"] == "CANCELLED"

    # Create 4-player Battle Room, start -> only 103:A may be picked
    b_code = client.post(
        "/api/rooms",
        json={"mode": "BATTLE", "max_players": 4, "platform": "codeforces", "problem_count": 1, "cf_min_rating": 1200, "cf_max_rating": 1200, "duration_minutes": 30},
    ).json()["code"]
    for uname in ("bp2", "bp3", "bp4"):
        client.post("/api/auth/login", json={"identifier": uname, "password": "Password1"})
        assert client.post("/api/rooms/join", json={"code": b_code}).status_code == 200

    client.post("/api/auth/login", json={"identifier": "bp1", "password": "Password1"})
    started = client.post(f"/api/rooms/{b_code}/start")
    assert started.status_code == 200, started.text
    assert started.json()["status"] == "READY_CHECK"
    assert started.json()["problems"][0]["problem_key"] == "103:A"

    # 3 players press ready, bp4 does NOT -> after 3m timeout, bp4 removed & game goes LIVE with 3 players!
    for uname in ("bp1", "bp2", "bp3"):
        client.post("/api/auth/login", json={"identifier": uname, "password": "Password1"})
        assert client.post(f"/api/rooms/{b_code}/ready").status_code == 200

    r_battle = db_session.query(Room).filter(Room.code == b_code).first()
    r_battle.ready_deadline = utcnow() - timedelta(seconds=5)
    db_session.commit()

    live_state = client.get(f"/api/rooms/{b_code}").json()
    assert live_state["status"] == "LIVE"
    assert len(live_state["players"]) == 3
    assert all(p["user"]["username"] != "bp4" for p in live_state["players"])


def test_problem_counts_1_to_6_and_even_cf_increasing_spread(client, db_session, monkeypatch):
    _signup_user(client, db_session, "s1@example.com", "spread1", cf_handle="cf_s1")
    client.post("/api/auth/logout")
    _signup_user(client, db_session, "s2@example.com", "spread2", cf_handle="cf_s2")

    # Seed CF problems at 1200, 1400, 1600, 1800
    for idx, rating in enumerate((1200, 1400, 1600, 1800)):
        db_session.add(CodeforcesProblem(contest_id=900 + idx, problem_index="A", name=f"Spread{rating}", rating=rating, tags_json='["dp"]', contest_year=2025))
    db_session.commit()
    monkeypatch.setattr(codeforces_service, "ensure_cf_problemset_cached", lambda db, force=False: None)
    monkeypatch.setattr(codeforces_service, "get_cf_solved_and_attempted", lambda h: (set(), set()))

    client.post("/api/auth/login", json={"identifier": "spread1", "password": "Password1"})
    # Problem count 0 or 7 rejected
    assert client.post("/api/rooms", json={"mode": "DUEL", "platform": "codeforces", "problem_count": 0, "duration_minutes": 30}).status_code == 400
    assert client.post("/api/rooms", json={"mode": "DUEL", "platform": "codeforces", "problem_count": 7, "duration_minutes": 30}).status_code == 400

    # 4 problems with increasing difficulty from 1200 to 1800 -> picks 1200, 1400, 1600, 1800
    code = client.post(
        "/api/rooms",
        json={
            "mode": "DUEL",
            "platform": "codeforces",
            "problem_count": 4,
            "cf_min_rating": 1200,
            "cf_max_rating": 1800,
            "cf_increasing_difficulty": True,
            "duration_minutes": 45,
        },
    ).json()["code"]

    client.post("/api/auth/login", json={"identifier": "spread2", "password": "Password1"})
    assert client.post("/api/rooms/join", json={"code": code}).status_code == 200
    client.post("/api/auth/login", json={"identifier": "spread1", "password": "Password1"})
    started = client.post(f"/api/rooms/{code}/start").json()
    diffs = [int(p["difficulty_label"]) for p in started["problems"]]
    assert diffs == [1200, 1400, 1600, 1800]
