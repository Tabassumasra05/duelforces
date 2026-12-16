"""Phase 6 tests: Coding Activity and Duel Elo leaderboards with institute/country filters."""

from app.database import utcnow
from app.models import CodeforcesProfileCache, Duel, LeetCodeProfileCache, User


def _mk_user(client, db_session, email, username, institute="MIT", country="USA"):
    res = client.post(
        "/api/auth/register",
        json={
            "full_name": username,
            "username": username,
            "email": email,
            "password": "Password1",
            "confirm_password": "Password1",
            "institute": institute,
            "country": country,
        },
    )
    assert res.status_code == 201
    return db_session.query(User).filter(User.username == username).first()


def test_coding_and_duel_leaderboards(client, db_session):
    u1 = _mk_user(client, db_session, "c1@example.com", "coder1", "IIIT Allahabad", "India")
    client.post("/api/auth/logout")
    u2 = _mk_user(client, db_session, "c2@example.com", "coder2", "NUS", "Singapore")

    db_session.add(CodeforcesProfileCache(user_id=u1.id, handle="cf1", rating=1500, unique_solved_count=100))
    db_session.add(LeetCodeProfileCache(user_id=u1.id, username="lc1", total_solved=200, contest_rating=1800.0))
    db_session.add(CodeforcesProfileCache(user_id=u2.id, handle="cf2", rating=1300, unique_solved_count=50))
    db_session.add(LeetCodeProfileCache(user_id=u2.id, username="lc2", total_solved=300, contest_rating=1600.0))
    db_session.commit()

    coding = client.get("/api/leaderboards/coding").json()
    assert coding[0]["username"] == "coder2"
    assert coding[0]["combined_solved"] == 350
    assert coding[0]["is_me"] is True

    # Filter by country=India returns coder1
    india = client.get("/api/leaderboards/coding?country=India").json()
    assert len(india) == 1
    assert india[0]["username"] == "coder1"

    coding_cf = client.get("/api/leaderboards/coding?sort_by=cf_solved&order=desc").json()
    assert coding_cf[0]["username"] == "coder1"

    assert client.get("/api/leaderboards/duel").json() == []

    u1.duel_rating = 1245
    u1.best_streak = 2
    u2.duel_rating = 1155
    for idx, plat in enumerate(["codeforces", "codeforces", "leetcode"]):
        db_session.add(
            Duel(
                challenger_id=u1.id,
                opponent_id=u2.id,
                platform=plat,
                problem_count=1,
                duration_minutes=30,
                is_rated=True,
                status="completed",
                invite_expires_at=utcnow(),
                winner_id=u1.id if idx < 2 else u2.id,
                completed_at=utcnow(),
            )
        )
    db_session.commit()

    duel_all = client.get("/api/leaderboards/duel").json()
    assert len(duel_all) == 2
    assert duel_all[0]["username"] == "coder1"
    assert duel_all[0]["wins"] == 2

    duel_lc = client.get("/api/leaderboards/duel?platform=leetcode").json()
    assert duel_lc[0]["wins"] == 0
    assert duel_lc[1]["wins"] == 1
