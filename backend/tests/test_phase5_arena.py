"""Phase 5 tests: Arena student discovery filters, open challenges, live duels, and notifications."""

from app.models import CodeforcesProfileCache, CodeforcesProblem, User
from app.services import codeforces_service


def _signup_verify(client, db_session, email, username, institute="IIIT Allahabad", country="India", cf_handle=None, cf_rating=None):
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": f"Student {username}",
            "username": username,
            "email": email,
            "password": "Password1",
            "confirm_password": "Password1",
            "institute": institute,
            "country": country,
        },
    )
    assert reg.status_code == 201
    u = db_session.query(User).filter(User.username == username).first()
    if cf_handle:
        u.cf_handle = cf_handle
        db_session.commit()
        db_session.add(CodeforcesProfileCache(user_id=u.id, handle=cf_handle, rating=cf_rating))
        db_session.commit()
    return u


def test_discover_open_challenge_and_notifications(client, db_session, monkeypatch):
    _signup_verify(client, db_session, "arjun@example.com", "arjun1", institute="IIT Bombay", country="India", cf_handle="cf_arjun", cf_rating=1450)
    client.post("/api/auth/logout")
    _signup_verify(client, db_session, "riya@example.com", "riya2", institute="MIT", country="USA", cf_handle="cf_riya", cf_rating=1150)

    # Filter by institute=Bombay and cf_min=1300 finds arjun1
    disc = client.get("/api/users/discover?institute=Bombay&cf_min=1300").json()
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
    client.post("/api/auth/login", json={"identifier": "arjun1", "password": "Password1"})
    acc = client.post(f"/api/duels/{duel_id}/accept")
    assert acc.status_code == 200
    assert len(client.get("/api/duels/live").json()) == 1

    client.post("/api/auth/login", json={"identifier": "riya2", "password": "Password1"})
    notifs = client.get("/api/notifications").json()
    assert notifs["unread_count"] >= 1
    assert client.post("/api/notifications/read-all").status_code == 200
    assert client.get("/api/notifications").json()["unread_count"] == 0
