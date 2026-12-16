"""Phase 1 tests: open signup (no OTP), disposable email blocking, IP limit, username/email login, reset link, admin."""

from datetime import timedelta

from app.database import utcnow
from app.models import PasswordResetToken, RateLimitEvent


def _signup(client, email="alice@gmail.com", username="alice05", password="Password1", institute="MIT", country="USA"):
    resp = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "email": email,
            "password": password,
            "confirm_password": password,
            "institute": institute,
            "country": country,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["user"]


def test_open_signup_immediate_login_and_disposable_blocked(client):
    # Any normal email works and logs in immediately without OTP
    user = _signup(client, email="coder@gmail.com", username="coder_one", institute="Stanford", country="USA")
    assert user["username"] == "coder_one"
    assert user["institute"] == "Stanford"
    assert user["country"] == "USA"
    assert client.get("/api/auth/me").status_code == 200

    # Disposable email domains are blocked
    bad = client.post(
        "/api/auth/register",
        json={
            "username": "spammer",
            "email": "fake@mailinator.com",
            "password": "Password1",
            "confirm_password": "Password1",
        },
    )
    assert bad.status_code == 400
    assert "disposable" in bad.json()["detail"].lower()


def test_signup_rate_limit_5_per_ip_per_hour(client):
    for i in range(5):
        r = client.post(
            "/api/auth/register",
            json={
                "username": f"user_{i}",
                "email": f"u{i}@gmail.com",
                "password": "Password1",
                "confirm_password": "Password1",
            },
        )
        assert r.status_code == 201

    sixth = client.post(
        "/api/auth/register",
        json={
            "username": "user_5",
            "email": "u5@gmail.com",
            "password": "Password1",
            "confirm_password": "Password1",
        },
    )
    assert sixth.status_code == 429


def test_password_strength_and_confirm_mismatch(client):
    mismatch = client.post(
        "/api/auth/register",
        json={
            "username": "mismatch1",
            "email": "mm@gmail.com",
            "password": "Password1",
            "confirm_password": "Password2",
        },
    )
    assert mismatch.status_code == 400

    for bad_pw in ["short1", "onlyletters", "12345678", "a" * 73 + "1"]:
        resp = client.post(
            "/api/auth/register",
            json={
                "username": "testuser1",
                "email": "ok@gmail.com",
                "password": bad_pw,
                "confirm_password": bad_pw,
            },
        )
        assert resp.status_code == 400


def test_login_with_username_or_email_remember_me_and_rate_limit(client):
    _signup(client, email="bob@yahoo.com", username="bob_coder")
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401

    # Login with username + remember_me=True
    r1 = client.post("/api/auth/login", json={"identifier": "bob_coder", "password": "Password1", "remember_me": True})
    assert r1.status_code == 200
    assert "max-age=2592000" in r1.headers.get("set-cookie", "").lower()

    client.post("/api/auth/logout")
    # Login with email + remember_me=False (1 day)
    r2 = client.post("/api/auth/login", json={"identifier": "bob@yahoo.com", "password": "Password1", "remember_me": False})
    assert r2.status_code == 200
    assert "max-age=86400" in r2.headers.get("set-cookie", "").lower()

    client.post("/api/auth/logout")
    for _ in range(5):
        bad = client.post("/api/auth/login", json={"identifier": "bob_coder", "password": "WrongPassword1"})
        assert bad.status_code == 401
    locked = client.post("/api/auth/login", json={"identifier": "bob_coder", "password": "Password1"})
    assert locked.status_code == 429


def test_password_reset_link_one_time_and_expiry(client, captured_reset_links, db_session):
    _signup(client, email="resetme@gmail.com", username="resetme")
    client.post("/api/auth/logout")

    fp = client.post("/api/auth/forgot-password", json={"email": "resetme@gmail.com"})
    assert fp.status_code == 200
    assert len(captured_reset_links) == 1
    raw_token = captured_reset_links[0]["link"].split("token=")[1]

    # Expired token rejected
    row = db_session.query(PasswordResetToken).first()
    row.expires_at = utcnow() - timedelta(minutes=1)
    db_session.commit()
    exp = client.post(
        "/api/auth/reset-password",
        json={"token": raw_token, "new_password": "NewPassword2", "confirm_password": "NewPassword2"},
    )
    assert exp.status_code == 400
    assert "expired" in exp.json()["detail"].lower()

    # Clear cooldown and request fresh token -> works once, second use fails
    db_session.query(RateLimitEvent).delete()
    db_session.commit()
    client.post("/api/auth/forgot-password", json={"email": "resetme@gmail.com"})
    fresh_token = captured_reset_links[-1]["link"].split("token=")[1]

    ok = client.post(
        "/api/auth/reset-password",
        json={"token": fresh_token, "new_password": "NewPassword2", "confirm_password": "NewPassword2"},
    )
    assert ok.status_code == 200

    reused = client.post(
        "/api/auth/reset-password",
        json={"token": fresh_token, "new_password": "NewPassword3", "confirm_password": "NewPassword3"},
    )
    assert reused.status_code == 400

    assert client.post("/api/auth/login", json={"identifier": "resetme", "password": "NewPassword2"}).status_code == 200


def test_privacy_report_and_admin_ban(client):
    _signup(client, email="admin@iiita.ac.in", username="adminuser")
    client.post("/api/auth/logout")

    _signup(client, email="student99@gmail.com", username="student99")
    pub = client.get("/api/users/adminuser")
    assert pub.status_code == 200
    data = pub.json()
    assert "email" not in data
    assert "password_hash" not in data

    assert client.post("/api/users/adminuser/report", json={"reason": "Suspected cheating"}).status_code == 201
    assert client.get("/api/admin/users").status_code == 403

    client.post("/api/auth/login", json={"identifier": "adminuser", "password": "Password1"})
    users = client.get("/api/admin/users").json()
    target = [u for u in users if u["username"] == "student99"][0]
    ban_res = client.post(f"/api/admin/users/{target['id']}/ban")
    assert ban_res.status_code == 200
    assert ban_res.json()["is_banned"] is True

    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"identifier": "student99", "password": "Password1"}).status_code == 403
