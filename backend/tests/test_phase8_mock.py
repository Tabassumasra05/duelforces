"""Phase 8 tests: Mock mode end-to-end duel workflow and dev seed script."""

from app.config import settings
from app.models import Duel, User
from scripts import seed_dev


def _signup_verify(client, email, username):
    reg = client.post(
        "/api/auth/register",
        json={"full_name": username, "username": username, "email": email, "password": "Password1", "confirm_password": "Password1"},
    )
    assert reg.status_code == 201


def test_mock_mode_full_duel_and_guard(client, monkeypatch):
    _signup_verify(client, "m1@example.com", "mock1")

    # Guard: when MOCK_MODE=false, /api/dev/mock/* returns 404
    monkeypatch.setattr(settings, "mock_mode", False)
    assert client.get("/api/dev/mock/state").status_code == 404

    # Enable MOCK_MODE=true
    monkeypatch.setattr(settings, "mock_mode", True)
    assert client.get("/api/health").json()["mock_mode"] is True

    # Link CF handle using simulated COMPILATION_ERROR
    cf_start = client.post("/api/codeforces/verify/start", json={"handle": "mock_cf_1"}).json()
    prob_key = f"{cf_start['problem']['contest_id']}:{cf_start['problem']['index']}"
    assert client.post(
        "/api/dev/mock/simulate-submission",
        json={"platform": "codeforces", "handle": "mock_cf_1", "problem_key": prob_key, "verdict": "COMPILATION_ERROR"},
    ).status_code == 200
    assert client.post("/api/codeforces/verify/check").status_code == 200

    # Link LC username using simulated bio token
    lc_start = client.post("/api/leetcode/verify/start", json={"username": "mock_lc_1"}).json()
    assert client.post(
        "/api/dev/mock/simulate-lc-bio",
        json={"username": "mock_lc_1", "token": lc_start["token"]},
    ).status_code == 200
    assert client.post("/api/leetcode/verify/check").status_code == 200

    # Second user links CF in mock mode
    client.post("/api/auth/logout")
    _signup_verify(client, "m2@example.com", "mock2")
    cf2 = client.post("/api/codeforces/verify/start", json={"handle": "mock_cf_2"}).json()
    client.post(
        "/api/dev/mock/simulate-submission",
        json={
            "platform": "codeforces",
            "handle": "mock_cf_2",
            "problem_key": f"{cf2['problem']['contest_id']}:{cf2['problem']['index']}",
            "verdict": "COMPILATION_ERROR",
        },
    )
    assert client.post("/api/codeforces/verify/check").status_code == 200

    # mock2 challenges mock1 on CF 1-problem duel -> accept -> ready -> simulate solve -> completed!
    d = client.post(
        "/api/duels",
        json={
            "opponent_username": "mock1",
            "platform": "codeforces",
            "problem_count": 1,
            "cf_min_rating": 800,
            "cf_max_rating": 1800,
            "duration_minutes": 30,
            "is_rated": True,
        },
    )
    assert d.status_code == 201, d.text
    duel_id = d.json()["id"]

    client.post("/api/auth/login", json={"identifier": "mock1", "password": "Password1"})
    acc = client.post(f"/api/duels/{duel_id}/accept")
    assert acc.status_code == 200, acc.text
    duel_prob_key = acc.json()["problems"][0]["problem_key"]

    assert client.post(f"/api/duels/{duel_id}/ready").status_code == 200
    client.post("/api/auth/login", json={"identifier": "mock2", "password": "Password1"})
    assert client.post(f"/api/duels/{duel_id}/ready").json()["status"] == "active"

    client.post(
        "/api/dev/mock/simulate-submission",
        json={"platform": "codeforces", "handle": "mock_cf_1", "problem_key": duel_prob_key, "verdict": "OK"},
    )
    client.post(
        "/api/dev/mock/simulate-submission",
        json={"platform": "codeforces", "handle": "mock_cf_2", "problem_key": duel_prob_key, "verdict": "OK"},
    )

    final_duel = client.get(f"/api/duels/{duel_id}").json()
    assert final_duel["status"] == "completed"


def test_seed_dev_script_runs_cleanly(db_session):
    seed_dev.seed()
    assert db_session.query(User).count() == 10
    assert db_session.query(Duel).filter(Duel.status == "completed").count() == 9
