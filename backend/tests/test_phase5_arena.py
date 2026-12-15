"""Phase 5 tests: Arena student discovery filters, open challenges, live duels, and notifications."""

from app.models import CodeforcesProfileCache, CodeforcesProblem, User
from app.services import codeforces_service


def _signup_verify(client, captured_otps, db_session, email, username, branch="IT", year=2025, cf_handle=None, cf_rating=None):
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": f"Student {username}",
            "username": username,
            "email": email,
            "password": "Password1",
            "branch": branch,
            "admission_year": year,
        },
    )
    assert reg.status_code == 201
    otp = [o["code"] for o in captured_otps if o["email"] == email][-1]
    client.post("/api/auth/verify-otp", json={"email": email, "otp": otp})
    u = db_session.query(User).filter(User.username == username).first()
    if cf_handle:
        u.cf_handle = cf_handle
        db_session.commit()
        db_session.add(CodeforcesProfileCache(user_id=u.id, handle=cf_handle, rating=cf_rating))
        db_session.commit()
    return u


def test_discover_open_challenge_and_notifications(client, captured_otps, db_session, monkeypatch):
    _signup_verify(client, captured_otps, db_session, "iit2025001@iiita.ac.in", "arjun1", branch="IT", year=2025, cf_handle="cf_arjun", cf_rating=1450)
    client.post("/api/auth/logout")
    _signup_verify(client, captured_otps, db_session, "iec2024002@iiita.ac.in", "riya2", branch="ECE", year=2024, cf_handle="cf_riya", cf_rating=1150)

    # Filter by branch=IT and cf_min=1300 finds arjun1
    disc = client.get("/api/users/discover?branch=IT&cf_min=1300").json()
    assert len(disc) == 1
    assert disc[0]["username"] == "arjun1"

    # Seed CF problem and post an Open Challenge
    db_session.add(CodeforcesProblem(contest_id=500, problem_index="A", name="ArenaProb", rating=1200, tags_json='["greedy"]', contest_year=2024))
    db_session.commit()
    monkeypatch.setattr(codeforces_service, "ensure_cf_problemset_cached", lambda db, force=False: None)
    monkeypatch.setattr(codeforces_service, "get_cf_solved_and_attempted", lambda h: (set(), set()))

    open_res = client.post(
        "/api/duels",
        json={"is_open": True, "platform": "codeforces", "problem_count": 1, "cf_min_rating": 1200, "cf_max_rating": 1400, "duration_minutes": 30},
    )
    assert open_res.status_code == 201
    duel_id = open_res.json()["id"]

    # Appears on Open Challenges board
    open_list = client.get("/api/duels/open").json()
    assert len(open_list) == 1
    assert open_list[0]["id"] == duel_id

    # arjun1 accepts open challenge -> appears on Live Now, riya2 gets notification
    client.post("/api/auth/login", json={"email": "iit2025001@iiita.ac.in", "password": "Password1"})
    acc = client.post(f"/api/duels/{duel_id}/accept")
    assert acc.status_code == 200
    assert len(client.get("/api/duels/live").json()) == 1

    client.post("/api/auth/login", json={"email": "iec2024002@iiita.ac.in", "password": "Password1"})
    notifs = client.get("/api/notifications").json()
    assert notifs["unread_count"] >= 1
    assert client.post("/api/notifications/read-all").status_code == 200
    assert client.get("/api/notifications").json()["unread_count"] == 0
