"""Tests for immediate 1v1 win detection, Battle keep-running rule, room rematch, and badge deduplication."""

from datetime import timedelta, timezone
from pathlib import Path
import tempfile

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.database import Base, utcnow
from app.models import CodeforcesProblem, Room, User, UserBadge
from app.schema_sync import ensure_schema_synced
from app.security import hash_secret
from app.services import badges_service, codeforces_service


def _mk_user(db_session, email, username, cf_handle):
    u = User(
        email=email,
        username=username,
        full_name=username,
        password_hash=hash_secret("Password1"),
        cf_handle=cf_handle,
    )
    db_session.add(u)
    db_session.commit()
    db_session.refresh(u)
    return u


def test_1v1_duel_room_ends_immediately_on_all_solved_and_supports_rematch(client, db_session, monkeypatch):
    p1 = _mk_user(db_session, "d1@example.com", "win1", "cf_win1")
    p2 = _mk_user(db_session, "d2@example.com", "win2", "cf_win2")

    db_session.add_all([
        CodeforcesProblem(contest_id=810, problem_index="A", name="P1", rating=1200, tags_json='["math"]', contest_year=2025),
        CodeforcesProblem(contest_id=811, problem_index="A", name="P2", rating=1200, tags_json='["math"]', contest_year=2025),
    ])
    db_session.commit()

    monkeypatch.setattr(codeforces_service, "ensure_cf_problemset_cached", lambda db, force=False: None)
    monkeypatch.setattr(codeforces_service, "get_cf_solved_and_attempted", lambda h: (set(), set()))

    client.post("/api/auth/login", json={"identifier": "win1", "password": "Password1"})
    code = client.post(
        "/api/rooms",
        json={"mode": "DUEL", "platform": "codeforces", "problem_count": 2, "cf_min_rating": 1200, "cf_max_rating": 1200, "duration_minutes": 30, "is_rated": True},
    ).json()["code"]

    client.post("/api/auth/login", json={"identifier": "win2", "password": "Password1"})
    assert client.post("/api/rooms/join", json={"code": code}).status_code == 200
    client.post("/api/auth/login", json={"identifier": "win1", "password": "Password1"})
    assert client.post(f"/api/rooms/{code}/start").status_code == 200
    assert client.post(f"/api/rooms/{code}/ready").status_code == 200
    client.post("/api/auth/login", json={"identifier": "win2", "password": "Password1"})
    assert client.post(f"/api/rooms/{code}/ready").status_code == 200

    room = db_session.query(Room).filter(Room.code == code).first()
    room.start_time = utcnow() - timedelta(minutes=2)
    room.end_time = utcnow() + timedelta(minutes=28)  # Lots of time left!
    db_session.commit()

    start_ts = int(room.start_time.replace(tzinfo=timezone.utc).timestamp())
    p_keys = [tuple(p.problem_key.split(":")) for p in room.problems]

    # win1 solves BOTH problems; win2 solved 0 -> match ends IMMEDIATELY without waiting 28 minutes!
    def fake_recent(count=1000):
        return [
            {"id": 7001, "problem": {"contestId": int(p_keys[0][0]), "index": p_keys[0][1]}, "author": {"members": [{"handle": "cf_win1"}]}, "verdict": "OK", "creationTimeSeconds": start_ts + 30},
            {"id": 7002, "problem": {"contestId": int(p_keys[1][0]), "index": p_keys[1][1]}, "author": {"members": [{"handle": "cf_win1"}]}, "verdict": "OK", "creationTimeSeconds": start_ts + 75},
        ]

    def fake_user_status(handle, count=10000):
        if handle == "cf_win1":
            return [
                {"id": 7001, "problem": {"contestId": int(p_keys[0][0]), "index": p_keys[0][1]}, "verdict": "OK", "creationTimeSeconds": start_ts + 30},
                {"id": 7002, "problem": {"contestId": int(p_keys[1][0]), "index": p_keys[1][1]}, "verdict": "OK", "creationTimeSeconds": start_ts + 75},
            ]
        return []

    monkeypatch.setattr(codeforces_service, "fetch_recent_status", fake_recent)
    monkeypatch.setattr(codeforces_service, "fetch_user_status", fake_user_status)

    res = client.get(f"/api/rooms/{code}").json()
    assert res["status"] == "FINISHED"
    db_session.refresh(p1)
    db_session.refresh(p2)
    assert p1.duel_rating == 1216
    assert p2.duel_rating == 1184

    # Rematch sends a new DUEL room invite to win2 with same settings.
    client.post("/api/auth/login", json={"identifier": "win1", "password": "Password1"})
    rematch = client.post(f"/api/rooms/{code}/rematch")
    assert rematch.status_code == 201, rematch.text
    rdata = rematch.json()
    assert rdata["mode"] == "DUEL"
    assert rdata["problem_count"] == 2
    assert rdata["invited_username"] == "win2"


def test_battle_room_keeps_running_after_first_finisher_until_remaining_finish_or_give_up(client, db_session, monkeypatch):
    _mk_user(db_session, "bt1@example.com", "bat_first", "cf_bf1")
    _mk_user(db_session, "bt2@example.com", "bat_second", "cf_bf2")
    _mk_user(db_session, "bt3@example.com", "bat_third", "cf_bf3")

    db_session.add_all([
        CodeforcesProblem(contest_id=820, problem_index="A", name="BP1", rating=1200, tags_json='["math"]', contest_year=2025),
        CodeforcesProblem(contest_id=821, problem_index="A", name="BP2", rating=1200, tags_json='["math"]', contest_year=2025),
    ])
    db_session.commit()

    monkeypatch.setattr(codeforces_service, "ensure_cf_problemset_cached", lambda db, force=False: None)
    monkeypatch.setattr(codeforces_service, "get_cf_solved_and_attempted", lambda h: (set(), set()))

    client.post("/api/auth/login", json={"identifier": "bat_first", "password": "Password1"})
    code = client.post(
        "/api/rooms",
        json={"mode": "BATTLE", "max_players": 4, "platform": "codeforces", "problem_count": 2, "cf_min_rating": 1200, "cf_max_rating": 1200, "duration_minutes": 30},
    ).json()["code"]

    for uname in ("bat_second", "bat_third"):
        client.post("/api/auth/login", json={"identifier": uname, "password": "Password1"})
        assert client.post("/api/rooms/join", json={"code": code}).status_code == 200

    client.post("/api/auth/login", json={"identifier": "bat_first", "password": "Password1"})
    assert client.post(f"/api/rooms/{code}/start").status_code == 200
    for uname in ("bat_first", "bat_second", "bat_third"):
        client.post("/api/auth/login", json={"identifier": uname, "password": "Password1"})
        assert client.post(f"/api/rooms/{code}/ready").status_code == 200

    room = db_session.query(Room).filter(Room.code == code).first()
    room.start_time = utcnow() - timedelta(minutes=2)
    room.end_time = utcnow() + timedelta(minutes=28)
    db_session.commit()
    start_ts = int(room.start_time.replace(tzinfo=timezone.utc).timestamp())
    p_keys = [tuple(p.problem_key.split(":")) for p in room.problems]

    # Step 1: bat_first solves BOTH problems -> Battle Room MUST KEEP RUNNING (LIVE)!
    monkeypatch.setattr(
        codeforces_service,
        "fetch_recent_status",
        lambda count=1000: [
            {"id": 8001, "problem": {"contestId": int(p_keys[0][0]), "index": p_keys[0][1]}, "author": {"members": [{"handle": "cf_bf1"}]}, "verdict": "OK", "creationTimeSeconds": start_ts + 20},
            {"id": 8002, "problem": {"contestId": int(p_keys[1][0]), "index": p_keys[1][1]}, "author": {"members": [{"handle": "cf_bf1"}]}, "verdict": "OK", "creationTimeSeconds": start_ts + 50},
        ],
    )
    monkeypatch.setattr(codeforces_service, "fetch_user_status", lambda h, count=10000: [])

    mid = client.get(f"/api/rooms/{code}").json()
    assert mid["status"] == "LIVE"
    assert next(p for p in mid["players"] if p["user"]["username"] == "bat_first")["total_solved"] == 2

    # Step 2: bat_second solves both, bat_third gives up -> Battle Room ends immediately!
    monkeypatch.setattr(
        codeforces_service,
        "fetch_recent_status",
        lambda count=1000: [
            {"id": 8003, "problem": {"contestId": int(p_keys[0][0]), "index": p_keys[0][1]}, "author": {"members": [{"handle": "cf_bf2"}]}, "verdict": "OK", "creationTimeSeconds": start_ts + 90},
            {"id": 8004, "problem": {"contestId": int(p_keys[1][0]), "index": p_keys[1][1]}, "author": {"members": [{"handle": "cf_bf2"}]}, "verdict": "OK", "creationTimeSeconds": start_ts + 110},
        ],
    )

    # Clear 10s throttle so this test poll picks up bat_second's solves before bat_third forfeits.
    from app.models import GlobalSyncState
    st = db_session.query(GlobalSyncState).filter(GlobalSyncState.key == "global").first()
    st.last_cf_recent_at = utcnow() - timedelta(seconds=20)
    db_session.commit()
    mid2 = client.get(f"/api/rooms/{code}").json()
    assert mid2["status"] == "LIVE"  # bat_third hasn't finished or given up yet!

    client.post("/api/auth/login", json={"identifier": "bat_third", "password": "Password1"})
    done = client.post(f"/api/rooms/{code}/give-up").json()
    assert done["status"] == "FINISHED"
    ranks = {p["user"]["username"]: p["final_rank"] for p in done["players"]}
    assert ranks == {"bat_first": 1, "bat_second": 2, "bat_third": 3}


def test_duplicate_badges_prevented_and_cleaned_up_from_old_db(client, db_session):
    # 1. Calling evaluate_badges_for_user repeatedly never adds duplicate rows.
    u = _mk_user(db_session, "dup@example.com", "dup_user", "cf_dup")
    u.duels_played = 1
    u.duel_wins = 1
    db_session.commit()

    badges_service.evaluate_badges_for_user(db_session, u)
    badges_service.evaluate_badges_for_user(db_session, u)
    assert db_session.query(UserBadge).filter(UserBadge.user_id == u.id, UserBadge.slug == "first_duel").count() == 1

    # 2. Simulate legacy database containing duplicate UserBadge rows -> ensure_schema_synced removes duplicates safely!
    tmp_dir = Path(tempfile.mkdtemp(prefix="df_badge_"))
    eng = create_engine(f"sqlite:///{(tmp_dir / 'dup_badges.db').as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    with eng.begin() as conn:
        conn.execute(text("DROP TABLE user_badges"))
        conn.execute(text("""
            CREATE TABLE user_badges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                slug VARCHAR(64) NOT NULL,
                name VARCHAR(100) NOT NULL,
                description VARCHAR(255) NOT NULL,
                duel_id INTEGER,
                room_id INTEGER,
                earned_at DATETIME NOT NULL
            )
        """))
        ts = utcnow().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            text(
                "INSERT INTO user_badges (user_id, slug, name, description, earned_at) VALUES "
                "(1, 'first_duel', 'First Duel', 'Completed your first coding duel.', :ts),"
                "(1, 'first_duel', 'First Duel', 'Completed your first coding duel.', :ts),"
                "(1, 'first_win', 'First Win', 'Won your first coding duel.', :ts)"
            ),
            {"ts": ts},
        )

    ensure_schema_synced(eng)
    S = sessionmaker(bind=eng)
    s = S()
    try:
        rows = s.query(UserBadge).filter(UserBadge.user_id == 1).all()
        assert sorted(r.slug for r in rows) == ["first_duel", "first_win"]
    finally:
        s.close()
        eng.dispose()
