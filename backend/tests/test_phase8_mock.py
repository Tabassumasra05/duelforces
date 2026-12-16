"""Phase 4 (v2) tests: Mock mode across Duel Room, Battle Room, Quick Match, and 10-user seed script."""

from app.config import settings
from app.models import Room, User
from scripts import seed_dev


def _signup(client, email, username):
    reg = client.post(
        "/api/auth/register",
        json={"full_name": username, "username": username, "email": email, "password": "Password1", "confirm_password": "Password1"},
    )
    assert reg.status_code == 201, reg.text


def test_mock_mode_full_room_battle_and_guard(client, monkeypatch):
    _signup(client, "m1@example.com", "mock1")

    # Guard: when MOCK_MODE=false, /api/dev/mock/* returns 404
    monkeypatch.setattr(settings, "mock_mode", False)
    assert client.get("/api/dev/mock/state").status_code == 404

    # Enable MOCK_MODE=true
    monkeypatch.setattr(settings, "mock_mode", True)
    assert client.get("/api/health").json()["mock_mode"] is True

    # Link CF & LC in mock mode for mock1
    cf1 = client.post("/api/codeforces/verify/start", json={"handle": "mock_cf_1"}).json()
    client.post(
        "/api/dev/mock/simulate-submission",
        json={"platform": "codeforces", "handle": "mock_cf_1", "problem_key": f"{cf1['problem']['contest_id']}:{cf1['problem']['index']}", "verdict": "COMPILATION_ERROR"},
    )
    assert client.post("/api/codeforces/verify/check").status_code == 200

    lc1 = client.post("/api/leetcode/verify/start", json={"username": "mock_lc_1"}).json()
    client.post("/api/dev/mock/simulate-lc-bio", json={"username": "mock_lc_1", "token": lc1["token"]})
    assert client.post("/api/leetcode/verify/check").status_code == 200

    # Create mock2 and mock3 with CF handles
    for idx in (2, 3):
        client.post("/api/auth/logout")
        _signup(client, f"m{idx}@example.com", f"mock{idx}")
        cf = client.post("/api/codeforces/verify/start", json={"handle": f"mock_cf_{idx}"}).json()
        client.post(
            "/api/dev/mock/simulate-submission",
            json={"platform": "codeforces", "handle": f"mock_cf_{idx}", "problem_key": f"{cf['problem']['contest_id']}:{cf['problem']['index']}", "verdict": "COMPILATION_ERROR"},
        )
        assert client.post("/api/codeforces/verify/check").status_code == 200

    # mock1 creates a 3-player Battle Room, mock2 & mock3 join, start -> all ready -> mock1 solves via /dev/mock!
    client.post("/api/auth/login", json={"identifier": "mock1", "password": "Password1"})
    b_code = client.post(
        "/api/rooms",
        json={"mode": "BATTLE", "max_players": 4, "platform": "codeforces", "problem_count": 1, "cf_min_rating": 800, "cf_max_rating": 2000, "duration_minutes": 30},
    ).json()["code"]

    for uname in ("mock2", "mock3"):
        client.post("/api/auth/login", json={"identifier": uname, "password": "Password1"})
        assert client.post("/api/rooms/join", json={"code": b_code}).status_code == 200

    client.post("/api/auth/login", json={"identifier": "mock1", "password": "Password1"})
    started = client.post(f"/api/rooms/{b_code}/start").json()
    prob_key = started["problems"][0]["problem_key"]

    for uname in ("mock1", "mock2", "mock3"):
        client.post("/api/auth/login", json={"identifier": uname, "password": "Password1"})
        assert client.post(f"/api/rooms/{b_code}/ready").status_code == 200

    # Check /dev/mock/state lists our LIVE room
    mock_state = client.get("/api/dev/mock/state").json()
    assert any(r["code"] == b_code for r in mock_state["rooms"])

    # Simulate solves for all 3 players -> Battle finishes!
    for h in ("mock_cf_1", "mock_cf_2", "mock_cf_3"):
        client.post(
            "/api/dev/mock/simulate-submission",
            json={"platform": "codeforces", "handle": h, "problem_key": prob_key, "verdict": "OK"},
        )

    final_room = client.get(f"/api/rooms/{b_code}").json()
    assert final_room["status"] == "FINISHED"


def test_seed_dev_script_runs_cleanly(db_session):
    seed_dev.seed()
    assert db_session.query(User).count() == 10
    assert db_session.query(Room).filter(Room.status == "FINISHED").count() == 9
