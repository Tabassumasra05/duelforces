"""Phase 3 (v2) tests: Duel Room invites, Battle Room ICPC ranking + pairwise Elo, Quick Match, and new badges."""

from datetime import timedelta, timezone

from app.database import utcnow
from app.models import (
    CodeforcesProblem,
    MatchmakingQueue,
    Notification,
    Room,
    RoomPlayer,
    User,
    UserBadge,
)
from app.services import codeforces_service, matchmaking_service


def _mk(client, db_session, email, username, duel_rating=1200, cf_handle=None):
    res = client.post(
        "/api/auth/register",
        json={"full_name": username, "username": username, "email": email, "password": "Password1", "confirm_password": "Password1"},
    )
    assert res.status_code == 201, res.text
    u = db_session.query(User).filter(User.username == username).first()
    u.duel_rating = duel_rating
    u.cf_handle = cf_handle
    db_session.commit()
    return u


def test_duel_room_invite_and_decline_notifies_host(client, db_session):
    host = _mk(client, db_session, "h@example.com", "host_d", cf_handle="cf_h")
    client.post("/api/auth/logout")
    _mk(client, db_session, "g@example.com", "guest_d", cf_handle="cf_g")

    client.post("/api/auth/login", json={"identifier": "host_d", "password": "Password1"})
    r = client.post(
        "/api/rooms",
        json={"mode": "DUEL", "invited_username": "guest_d", "platform": "codeforces", "problem_count": 1, "duration_minutes": 30},
    )
    assert r.status_code == 201
    code = r.json()["code"]

    client.post("/api/auth/login", json={"identifier": "guest_d", "password": "Password1"})
    invites = client.get("/api/rooms/my").json()["incoming_invites"]
    assert len(invites) == 1
    assert invites[0]["code"] == code

    assert client.post(f"/api/rooms/{code}/decline-invite").status_code == 200
    assert db_session.query(Notification).filter(Notification.user_id == host.id, Notification.kind == "invite_declined").count() == 1


def test_battle_room_ranking_tiebreak_pairwise_elo_and_badges(client, db_session, monkeypatch):
    u1 = _mk(client, db_session, "u1@example.com", "bat1", duel_rating=1200, cf_handle="cf_bat1")
    client.post("/api/auth/logout")
    u2 = _mk(client, db_session, "u2@example.com", "bat2", duel_rating=1200, cf_handle="cf_bat2")
    client.post("/api/auth/logout")
    u3 = _mk(client, db_session, "u3@example.com", "bat3", duel_rating=1200, cf_handle="cf_bat3")

    db_session.add_all([
        CodeforcesProblem(contest_id=701, problem_index="A", name="B1", rating=1200, tags_json='["math"]', contest_year=2024),
        CodeforcesProblem(contest_id=702, problem_index="A", name="B2", rating=1200, tags_json='["math"]', contest_year=2024),
        CodeforcesProblem(contest_id=703, problem_index="A", name="B3", rating=1200, tags_json='["math"]', contest_year=2024),
    ])
    db_session.commit()
    monkeypatch.setattr(codeforces_service, "ensure_cf_problemset_cached", lambda db, force=False: None)
    monkeypatch.setattr(codeforces_service, "get_cf_solved_and_attempted", lambda h: (set(), set()))

    client.post("/api/auth/login", json={"identifier": "bat1", "password": "Password1"})
    code = client.post(
        "/api/rooms",
        json={"mode": "BATTLE", "max_players": 4, "platform": "codeforces", "problem_count": 3, "cf_min_rating": 1200, "cf_max_rating": 1200, "duration_minutes": 30, "is_rated": True},
    ).json()["code"]

    for uname in ("bat2", "bat3"):
        client.post("/api/auth/login", json={"identifier": uname, "password": "Password1"})
        assert client.post("/api/rooms/join", json={"code": code}).status_code == 200

    client.post("/api/auth/login", json={"identifier": "bat1", "password": "Password1"})
    assert client.post(f"/api/rooms/{code}/start").status_code == 200
    for uname in ("bat1", "bat2", "bat3"):
        client.post("/api/auth/login", json={"identifier": uname, "password": "Password1"})
        assert client.post(f"/api/rooms/{code}/ready").status_code == 200

    room = db_session.query(Room).filter(Room.code == code).first()
    room.start_time = utcnow() - timedelta(minutes=35)
    room.end_time = room.start_time + timedelta(minutes=30)
    room.last_checked_at = None
    db_session.commit()
    start_ts = int(room.start_time.replace(tzinfo=timezone.utc).timestamp())
    probs = [(int(p.problem_key.split(":")[0]), p.problem_key.split(":")[1]) for p in room.problems]

    # bat1 solves 2 fast (100s + 120s), bat2 solves 2 slower (400s + 500s), bat3 solves 0
    def fake_status(handle, count=100):
        if handle == "cf_bat1":
            return [
                {"problem": {"contestId": probs[0][0], "index": probs[0][1]}, "verdict": "OK", "creationTimeSeconds": start_ts + 100},
                {"problem": {"contestId": probs[1][0], "index": probs[1][1]}, "verdict": "OK", "creationTimeSeconds": start_ts + 120},
            ]
        if handle == "cf_bat2":
            return [
                {"problem": {"contestId": probs[0][0], "index": probs[0][1]}, "verdict": "OK", "creationTimeSeconds": start_ts + 400},
                {"problem": {"contestId": probs[1][0], "index": probs[1][1]}, "verdict": "OK", "creationTimeSeconds": start_ts + 500},
            ]
        return []

    monkeypatch.setattr(codeforces_service, "fetch_user_status", fake_status)
    res = client.get(f"/api/rooms/{code}").json()
    assert res["status"] == "FINISHED"
    ranks = {p["user"]["username"]: p["final_rank"] for p in res["players"]}
    assert ranks == {"bat1": 1, "bat2": 2, "bat3": 3}

    # Pairwise Elo on equal 1200 ratings, K=32, N=3: 1st beats 2 players (+16), 2nd splits (+0), 3rd loses to 2 (-16)
    db_session.refresh(u1)
    db_session.refresh(u2)
    db_session.refresh(u3)
    assert u1.duel_rating == 1216
    assert u2.duel_rating == 1200
    assert u3.duel_rating == 1184

    assert db_session.query(UserBadge).filter(UserBadge.user_id == u1.id, UserBadge.slug == "battle_winner").first() is not None


def test_quick_match_closest_rating_widening_stale_and_rematch_guard(client, db_session, monkeypatch):
    u1 = _mk(client, db_session, "q1@example.com", "qm1", duel_rating=1200, cf_handle="cf_q1")
    client.post("/api/auth/logout")
    u2 = _mk(client, db_session, "q2@example.com", "qm2", duel_rating=1340, cf_handle="cf_q2")
    client.post("/api/auth/logout")
    u3 = _mk(client, db_session, "q3@example.com", "qm3", duel_rating=1240, cf_handle="cf_q3")

    db_session.add(CodeforcesProblem(contest_id=801, problem_index="A", name="QM1", rating=1200, tags_json='["math"]', contest_year=2024))
    db_session.commit()
    monkeypatch.setattr(codeforces_service, "ensure_cf_problemset_cached", lambda db, force=False: None)
    monkeypatch.setattr(codeforces_service, "get_cf_solved_and_attempted", lambda h: (set(), set()))

    # qm1 (1200) & qm2 (1340) are 140 apart -> initially outside ±100 window
    client.post("/api/auth/login", json={"identifier": "qm1", "password": "Password1"})
    j1 = client.post("/api/matchmaking/join", json={"platform": "codeforces"}).json()
    assert j1["status"] == "searching"

    client.post("/api/auth/login", json={"identifier": "qm2", "password": "Password1"})
    j2 = client.post("/api/matchmaking/join", json={"platform": "codeforces"}).json()
    assert j2["status"] == "searching"

    # qm3 (1240) joins -> within ±100 of qm1 (diff=40) AND closer than qm2 -> matches qm1!
    client.post("/api/auth/login", json={"identifier": "qm3", "password": "Password1"})
    j3 = client.post("/api/matchmaking/join", json={"platform": "codeforces"}).json()
    assert j3["status"] == "matched"
    code = j3["room_code"]

    # Finish that quick match to test first_quick_match badge & profile mode stats
    room = db_session.query(Room).filter(Room.code == code).first()
    assert room.mode == "QUICK_MATCH"
    client.post("/api/auth/login", json={"identifier": "qm1", "password": "Password1"})
    assert client.post("/api/matchmaking/poll").json()["room_code"] == code
    client.post(f"/api/rooms/{code}/ready")
    client.post("/api/auth/login", json={"identifier": "qm3", "password": "Password1"})
    client.post(f"/api/rooms/{code}/ready")
    client.post(f"/api/rooms/{code}/give-up")
    assert db_session.query(UserBadge).filter(UserBadge.user_id == u1.id, UserBadge.slug == "first_quick_match").first() is not None

    # Stale queue cleanup (> 15s without poll) removes qm2
    q2_row = db_session.query(MatchmakingQueue).filter(MatchmakingQueue.user_id == u2.id).first()
    assert q2_row is not None
    q2_row.last_polled_at = utcnow() - timedelta(seconds=20)
    db_session.commit()
    matchmaking_service.cleanup_stale_queue(db_session)
    assert db_session.query(MatchmakingQueue).filter(MatchmakingQueue.user_id == u2.id).first() is None

    # Test widening window: 20s -> ±150 allows 1200 vs 1340
    assert matchmaking_service.current_rating_window(utcnow() - timedelta(seconds=20)) == 150
    assert matchmaking_service.current_rating_window(utcnow() - timedelta(seconds=120)) is None

    # Repeated rematch guard: 3 consecutive quick matches between u1 and u3 within 1 hour blocks a 4th
    for _ in range(2):  # already had 1 above -> total 3
        rm = Room(
            code=f"QM{_ + 1000}",
            host_id=u1.id,
            mode="QUICK_MATCH",
            max_players=2,
            platform="codeforces",
            problem_count=1,
            cf_count=1,
            duration_minutes=30,
            is_rated=True,
            status="FINISHED",
            expires_at=utcnow(),
        )
        db_session.add(rm)
        db_session.flush()
        db_session.add(RoomPlayer(room_id=rm.id, user_id=u1.id, final_rank=1))
        db_session.add(RoomPlayer(room_id=rm.id, user_id=u3.id, final_rank=2))
    db_session.commit()
    assert matchmaking_service._blocked_repeated_rematch(db_session, u1.id, u3.id) is True


def test_quick_match_requires_same_problem_count(client, db_session, monkeypatch):
    _mk(client, db_session, "qc1@example.com", "qcnt1", duel_rating=1200, cf_handle="cf_qc1")
    client.post("/api/auth/logout")
    _mk(client, db_session, "qc2@example.com", "qcnt2", duel_rating=1200, cf_handle="cf_qc2")
    client.post("/api/auth/logout")
    _mk(client, db_session, "qc3@example.com", "qcnt3", duel_rating=1200, cf_handle="cf_qc3")

    db_session.add_all([
        CodeforcesProblem(contest_id=950, problem_index="A", name="QC1", rating=1200, tags_json='["math"]', contest_year=2025),
        CodeforcesProblem(contest_id=951, problem_index="A", name="QC2", rating=1200, tags_json='["math"]', contest_year=2025),
    ])
    db_session.commit()
    monkeypatch.setattr(codeforces_service, "ensure_cf_problemset_cached", lambda db, force=False: None)
    monkeypatch.setattr(codeforces_service, "get_cf_solved_and_attempted", lambda h: (set(), set()))

    # qcnt1 queues for 2 problems; qcnt2 queues for 1 problem -> must NOT match!
    client.post("/api/auth/login", json={"identifier": "qcnt1", "password": "Password1"})
    r1 = client.post("/api/matchmaking/join", json={"platform": "codeforces", "problem_count": 2}).json()
    assert r1["status"] == "searching"

    client.post("/api/auth/login", json={"identifier": "qcnt2", "password": "Password1"})
    r2 = client.post("/api/matchmaking/join", json={"platform": "codeforces", "problem_count": 1}).json()
    assert r2["status"] == "searching"

    # qcnt3 queues for 2 problems -> matches qcnt1 with 2 problems!
    client.post("/api/auth/login", json={"identifier": "qcnt3", "password": "Password1"})
    r3 = client.post("/api/matchmaking/join", json={"platform": "codeforces", "problem_count": 2}).json()
    assert r3["status"] == "matched"
    room = db_session.query(Room).filter(Room.code == r3["room_code"]).first()
    assert room.problem_count == 2
    assert len(room.problems) == 2
