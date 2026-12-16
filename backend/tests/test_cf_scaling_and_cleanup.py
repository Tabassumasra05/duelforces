"""Tests for shared CF recentStatus poller, per-player refresh, fallback, queued finalization, delta polling, and hourly cleanup."""

from datetime import timedelta, timezone
import threading
import time

from app.database import utcnow
from app.models import (
    CodeforcesProblem,
    Duel,
    DuelRatingHistory,
    GlobalSyncState,
    MatchmakingQueue,
    Notification,
    PasswordResetToken,
    RateLimitEvent,
    Room,
    User,
    UserBadge,
)
from app.security import hash_secret
from app.services import codeforces_service, live_sync_service, room_engine


def _signup(client, db_session, email, username, cf_handle=None):
    # Create via ORM helper when tests need >5 accounts from one TestClient IP.
    existing = db_session.query(User).filter(User.username == username).first()
    if existing:
        return existing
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


def _make_live_room(client, db_session, host_uname, guest_uname, rating=1200, problem_key="100:A", extra_problems=()):
    for pk in (problem_key, *extra_problems):
        cid_str, idx_str = pk.split(":", 1)
        if not db_session.query(CodeforcesProblem).filter_by(contest_id=int(cid_str), problem_index=idx_str).first():
            db_session.add(
                CodeforcesProblem(contest_id=int(cid_str), problem_index=idx_str, name=f"P{cid_str}{idx_str}", rating=rating, tags_json='["math"]', contest_year=2025)
            )
    db_session.commit()

    prob_count = 1 + len(extra_problems)
    client.post("/api/auth/login", json={"identifier": host_uname, "password": "Password1"})
    code = client.post(
        "/api/rooms",
        json={"mode": "DUEL", "platform": "codeforces", "problem_count": prob_count, "cf_min_rating": rating, "cf_max_rating": rating, "duration_minutes": 30},
    ).json()["code"]
    client.post("/api/auth/login", json={"identifier": guest_uname, "password": "Password1"})
    assert client.post("/api/rooms/join", json={"code": code}).status_code == 200
    client.post("/api/auth/login", json={"identifier": host_uname, "password": "Password1"})
    assert client.post(f"/api/rooms/{code}/start").status_code == 200
    assert client.post(f"/api/rooms/{code}/ready").status_code == 200
    client.post("/api/auth/login", json={"identifier": guest_uname, "password": "Password1"})
    assert client.post(f"/api/rooms/{code}/ready").status_code == 200
    return code


def test_shared_recent_status_poller_updates_multiple_live_games_in_one_call(client, db_session, monkeypatch):
    _signup(client, db_session, "p1@example.com", "rp1", cf_handle="cf_rp1")
    _signup(client, db_session, "p2@example.com", "rp2", cf_handle="cf_rp2")
    _signup(client, db_session, "p3@example.com", "rp3", cf_handle="cf_rp3")
    _signup(client, db_session, "p4@example.com", "rp4", cf_handle="cf_rp4")

    monkeypatch.setattr(codeforces_service, "ensure_cf_problemset_cached", lambda db, force=False: None)
    monkeypatch.setattr(codeforces_service, "get_cf_solved_and_attempted", lambda h: (set(), set()))

    code_a = _make_live_room(client, db_session, "rp1", "rp2", rating=1200, problem_key="100:A", extra_problems=("100:B",))
    code_b = _make_live_room(client, db_session, "rp3", "rp4", rating=1300, problem_key="101:A", extra_problems=("101:B",))

    room_a = db_session.query(Room).filter(Room.code == code_a).first()
    room_b = db_session.query(Room).filter(Room.code == code_b).first()
    room_a.start_time = utcnow() - timedelta(minutes=5)
    room_a.end_time = utcnow() + timedelta(minutes=25)
    room_b.start_time = utcnow() - timedelta(minutes=5)
    room_b.end_time = utcnow() + timedelta(minutes=25)
    db_session.commit()

    ts_a = int(room_a.start_time.replace(tzinfo=timezone.utc).timestamp()) + 30
    ts_b = int(room_b.start_time.replace(tzinfo=timezone.utc).timestamp()) + 45

    recent_calls = {"count": 0}
    user_status_calls = {"count": 0}

    def fake_recent(count=1000):
        recent_calls["count"] += 1
        return [
            {
                "id": 5002,
                "problem": {"contestId": 101, "index": "A"},
                "author": {"members": [{"handle": "cf_rp3"}]},
                "verdict": "OK",
                "creationTimeSeconds": ts_b,
            },
            {
                "id": 5001,
                "problem": {"contestId": 100, "index": "A"},
                "author": {"members": [{"handle": "cf_rp1"}]},
                "verdict": "OK",
                "creationTimeSeconds": ts_a,
            },
        ]

    def fake_user_status(handle, count=10000):
        user_status_calls["count"] += 1
        return []

    monkeypatch.setattr(codeforces_service, "fetch_recent_status", fake_recent)
    monkeypatch.setattr(codeforces_service, "fetch_user_status", fake_user_status)

    # Poll room A and room B within 10s -> only ONE global recentStatus call fires, zero user.status calls!
    res_a = client.get(f"/api/rooms/{code_a}").json()
    res_b = client.get(f"/api/rooms/{code_b}").json()

    assert recent_calls["count"] == 1
    assert user_status_calls["count"] == 0
    assert any(p["user"]["username"] == "rp1" and p["total_solved"] == 1 for p in res_a["players"])
    assert any(p["user"]["username"] == "rp3" and p["total_solved"] == 1 for p in res_b["players"])

    state = db_session.query(GlobalSyncState).filter(GlobalSyncState.key == "global").first()
    assert state.last_cf_submission_id == 5002


def test_quick_player_refresh_20s_limit_and_delta_polling(client, db_session, monkeypatch):
    _signup(client, db_session, "q1@example.com", "qr1", cf_handle="cf_qr1")
    _signup(client, db_session, "q2@example.com", "qr2", cf_handle="cf_qr2")

    monkeypatch.setattr(codeforces_service, "ensure_cf_problemset_cached", lambda db, force=False: None)
    monkeypatch.setattr(codeforces_service, "get_cf_solved_and_attempted", lambda h: (set(), set()))

    code = _make_live_room(client, db_session, "qr1", "qr2", rating=1400, problem_key="102:A")
    room = db_session.query(Room).filter(Room.code == code).first()
    room.start_time = utcnow() - timedelta(minutes=5)
    room.end_time = utcnow() + timedelta(minutes=25)
    db_session.commit()

    # Keep recentStatus empty so only quick refresh spots the submission.
    monkeypatch.setattr(codeforces_service, "fetch_recent_status", lambda count=1000: [])
    called_handles = []

    def fake_user_status(handle, count=10000):
        called_handles.append((handle, count))
        return []

    monkeypatch.setattr(codeforces_service, "fetch_user_status", fake_user_status)

    # First delta poll with current version -> unchanged=true
    full = client.get(f"/api/rooms/{code}").json()
    v1 = full["version"]
    unchanged = client.get(f"/api/rooms/{code}?version={v1}&known_status=LIVE").json()
    assert unchanged == {"unchanged": True, "version": v1}

    # Immediate quick refresh for qr1 calls user.status ONLY for cf_qr1 with small count=20
    r1 = client.post(f"/api/rooms/{code}/players/qr1/refresh")
    assert r1.status_code == 200
    assert called_handles == [("cf_qr1", 20)]

    # Calling again within 20s is ignored cleanly (no second CF call)
    r2 = client.post(f"/api/rooms/{code}/players/qr1/refresh")
    assert r2.status_code == 200
    assert len(called_handles) == 1


def test_30s_fallback_on_high_traffic_and_final_verification_queue(client, db_session, monkeypatch):
    monkeypatch.setattr(codeforces_service, "ensure_cf_problemset_cached", lambda db, force=False: None)
    monkeypatch.setattr(codeforces_service, "get_cf_solved_and_attempted", lambda h: (set(), set()))

    # Create 3 live rooms (6 active players > FINALIZE_SYNC_PLAYER_LIMIT=4) ending at once -> queued FINALIZING!
    codes = []
    for i in range(3):
        u1 = f"fb{i}a"
        u2 = f"fb{i}b"
        _signup(client, db_session, f"{u1}@example.com", u1, cf_handle=f"cf_{u1}")
        _signup(client, db_session, f"{u2}@example.com", u2, cf_handle=f"cf_{u2}")
        codes.append(_make_live_room(client, db_session, u1, u2, rating=1500 + i * 100, problem_key=f"{200 + i}:A"))

    # Verify 30s fallback fires ONLY when recentStatus signals high traffic / error.
    fb_calls = {"count": 0}
    solve_ts = int((utcnow() - timedelta(minutes=20)).replace(tzinfo=timezone.utc).timestamp())

    def fake_recent_err(count=1000):
        raise codeforces_service.CodeforcesAPIError("Temporary CF error")

    def fake_user_status(handle, count=10000):
        fb_calls["count"] += 1
        # cf_fb0a solved inside time window -> timestamp decides winner even after queued final check!
        if handle == "cf_fb0a":
            return [
                {
                    "id": 9001,
                    "problem": {"contestId": 200, "index": "A"},
                    "verdict": "OK",
                    "creationTimeSeconds": solve_ts,
                }
            ]
        return []

    monkeypatch.setattr(codeforces_service, "fetch_recent_status", fake_recent_err)
    monkeypatch.setattr(codeforces_service, "fetch_user_status", fake_user_status)

    # Fallback fires on first LIVE poll for room 0, then stays throttled for 30s on immediate second poll.
    live_poll_1 = client.get(f"/api/rooms/{codes[0]}").json()
    assert live_poll_1["status"] == "LIVE"
    assert fb_calls["count"] == 2
    client.get(f"/api/rooms/{codes[0]}")
    assert fb_calls["count"] == 2

    # Now make all 3 rooms end simultaneously (6 queued active players > FINALIZE_SYNC_PLAYER_LIMIT=4).
    monkeypatch.setattr(codeforces_service, "fetch_recent_status", lambda count=1000: [])
    for c in codes:
        rm = db_session.query(Room).filter(Room.code == c).first()
        rm.start_time = utcnow() - timedelta(minutes=31)
        rm.end_time = utcnow() - timedelta(seconds=10)
    db_session.commit()

    # Transition all 3 rooms to FINALIZING to verify FIFO batching & "Finalizing results..." state.
    for c in codes:
        rm = db_session.query(Room).filter(Room.code == c).first()
        room_engine._enter_finalizing(db_session, rm)

    # First poll sees 6 unverified players > 4, processes batch=2, and returns FINALIZING.
    first_poll = client.get(f"/api/rooms/{codes[0]}").json()
    assert first_poll["status"] == "FINALIZING"

    # Subsequent polls drain remaining queued players and finish cleanly with timestamp winner!
    state = first_poll
    for _ in range(4):
        state = client.get(f"/api/rooms/{codes[0]}").json()
        if state["status"] == "FINISHED":
            break
    assert state["status"] == "FINISHED"
    winner = next(p for p in state["players"] if p["final_rank"] == 1)
    assert winner["user"]["username"] == "fb0a"


def test_queued_rate_limiter_serializes_concurrent_calls():
    limiter = codeforces_service._QueuedRateLimiter(min_interval=0.05, max_queue=10, max_wait_seconds=5.0)
    timestamps = []
    lock = threading.Lock()

    def worker():
        limiter.wait()
        with lock:
            timestamps.append(time.monotonic())

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(timestamps) == 4
    timestamps.sort()
    for i in range(1, len(timestamps)):
        assert timestamps[i] - timestamps[i - 1] >= 0.04


def test_hourly_cleanup_removes_stale_rows_and_preserves_finished_data(db_session):
    now = utcnow()
    u1 = User(email="clean1@example.com", username="clean1", full_name="Clean 1", password_hash="x", cf_handle="cf_c1")
    u2 = User(email="clean2@example.com", username="clean2", full_name="Clean 2", password_hash="y", cf_handle="cf_c2")
    db_session.add_all([u1, u2])
    db_session.flush()

    # Transient records that SHOULD be deleted
    r_cancelled = Room(code="CAN001", host_id=u1.id, mode="DUEL", max_players=2, platform="codeforces", problem_count=1, duration_minutes=30, status="CANCELLED", expires_at=now + timedelta(minutes=10))
    r_expired = Room(code="EXP001", host_id=u1.id, mode="DUEL", max_players=2, platform="codeforces", problem_count=1, duration_minutes=30, status="WAITING", expires_at=now - timedelta(minutes=5))
    d_expired = Duel(challenger_id=u1.id, opponent_id=u2.id, platform="codeforces", problem_count=1, duration_minutes=30, status="pending", invite_expires_at=now - timedelta(minutes=1))
    d_cancelled = Duel(challenger_id=u1.id, opponent_id=u2.id, platform="codeforces", problem_count=1, duration_minutes=30, status="cancelled", invite_expires_at=now + timedelta(minutes=5))

    # Permanent records that MUST NEVER be deleted
    r_finished = Room(code="FIN001", host_id=u1.id, mode="DUEL", max_players=2, platform="codeforces", problem_count=1, duration_minutes=30, status="FINISHED", expires_at=now - timedelta(days=5), completed_at=now - timedelta(days=5))
    d_completed = Duel(challenger_id=u1.id, opponent_id=u2.id, platform="codeforces", problem_count=1, duration_minutes=30, status="completed", invite_expires_at=now - timedelta(days=5), completed_at=now - timedelta(days=5))

    db_session.add_all([r_cancelled, r_expired, r_finished, d_expired, d_cancelled, d_completed])
    db_session.flush()

    db_session.add_all([
        MatchmakingQueue(user_id=u1.id, platform="codeforces", problem_count=1, duel_rating=1200, last_polled_at=now - timedelta(seconds=30)),
        Notification(user_id=u1.id, kind="info", title="Old", body="old", created_at=now - timedelta(days=31)),
        Notification(user_id=u1.id, kind="info", title="Recent", body="recent", created_at=now - timedelta(days=2)),
        RateLimitEvent(action="login_fail", key="clean1@example.com", created_at=now - timedelta(days=2)),
        PasswordResetToken(user_id=u1.id, token_hash="used_tok", expires_at=now + timedelta(minutes=20), used=True),
        PasswordResetToken(user_id=u1.id, token_hash="exp_tok", expires_at=now - timedelta(minutes=1), used=False),
        DuelRatingHistory(user_id=u1.id, room_id=r_finished.id, rating=1216, delta=16),
        UserBadge(user_id=u1.id, slug="first_win", name="First Win", description="Won", room_id=r_finished.id),
    ])
    db_session.commit()

    summary = live_sync_service.run_periodic_cleanup(db_session)
    assert summary["rooms_deleted"] == 2
    assert summary["duels_deleted"] == 2
    assert summary["matchmaking_deleted"] == 1
    assert summary["notifications_deleted"] == 1
    assert summary["rate_limits_deleted"] == 1
    assert summary["reset_tokens_deleted"] == 2

    # Subsequent call within 1 hour is skipped automatically
    assert live_sync_service.maybe_run_hourly_cleanup(db_session) is None

    # Finished records, ratings, badges, recent notifications, and users remain intact
    assert db_session.query(Room).filter(Room.code == "FIN001").count() == 1
    assert db_session.query(Duel).filter(Duel.id == d_completed.id).count() == 1
    assert db_session.query(DuelRatingHistory).count() == 1
    assert db_session.query(UserBadge).count() == 1
    assert db_session.query(Notification).count() == 1
    assert db_session.query(User).count() == 2
