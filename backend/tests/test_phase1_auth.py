"""Phase 1 tests: IIITA domain restriction, OTP lifecycle, rate limits, auth cookies, and admin."""

from datetime import timedelta

from app.database import utcnow
from app.models import OtpCode, RateLimitEvent, User


def _register_and_verify(client, captured_otps, email="iit2025063@iiita.ac.in", username="asra05", password="Password1"):
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Asra Tabassum",
            "username": username,
            "email": email,
            "password": password,
        },
    )
    assert resp.status_code == 201, resp.text
    otp = [o["code"] for o in captured_otps if o["email"] == email][-1]
    vresp = client.post("/api/auth/verify-otp", json={"email": email, "otp": otp})
    assert vresp.status_code == 200, vresp.text
    return vresp.json()["user"]


def test_only_iiita_email_allowed(client, captured_otps):
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Outsider",
            "username": "outsider1",
            "email": "student@gmail.com",
            "password": "Password1",
        },
    )
    assert resp.status_code == 400
    assert "@iiita.ac.in" in resp.json()["detail"]


def test_password_strength_rules(client):
    for bad_pw in ["short1", "onlyletters", "12345678", "a" * 73 + "1"]:
        resp = client.post(
            "/api/auth/register",
            json={
                "full_name": "Test User",
                "username": "testuser1",
                "email": "iit2025001@iiita.ac.in",
                "password": bad_pw,
            },
        )
        assert resp.status_code == 400


def test_email_autofill_branch_and_year(client, captured_otps):
    user = _register_and_verify(client, captured_otps, email="iit2025063@iiita.ac.in", username="student63")
    assert user["branch"] == "IT"
    assert user["admission_year"] == 2025
    assert user["academic_year"] in (1, 2, 3, 4)


def test_otp_expiry_and_max_attempts(client, captured_otps, db_session):
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Student One",
            "username": "student1",
            "email": "iec2024010@iiita.ac.in",
            "password": "Password1",
        },
    )
    assert resp.status_code == 201

    # 5 wrong attempts invalidate the OTP.
    for _ in range(5):
        bad = client.post("/api/auth/verify-otp", json={"email": "iec2024010@iiita.ac.in", "otp": "000000"})
        assert bad.status_code == 400

    # Even the real OTP no longer works once max attempts reached.
    real_otp = captured_otps[-1]["code"]
    after = client.post("/api/auth/verify-otp", json={"email": "iec2024010@iiita.ac.in", "otp": real_otp})
    assert after.status_code == 400

    # Resend cooldown blocks immediate resend (<60s).
    cooldown = client.post("/api/auth/resend-otp", json={"email": "iec2024010@iiita.ac.in", "purpose": "register"})
    assert cooldown.status_code == 429

    # Backdate rate limit event to simulate 61s passing, then resend works.
    db_session.query(RateLimitEvent).update({"created_at": utcnow() - timedelta(seconds=61)})
    db_session.commit()

    resend = client.post("/api/auth/resend-otp", json={"email": "iec2024010@iiita.ac.in", "purpose": "register"})
    assert resend.status_code == 200

    # Expire the newest OTP and check expiry rejection.
    newest = db_session.query(OtpCode).order_by(OtpCode.id.desc()).first()
    newest.expires_at = utcnow() - timedelta(minutes=1)
    db_session.commit()

    expired_resp = client.post(
        "/api/auth/verify-otp",
        json={"email": "iec2024010@iiita.ac.in", "otp": captured_otps[-1]["code"]},
    )
    assert expired_resp.status_code == 400
    assert "expired" in expired_resp.json()["detail"].lower()


def test_login_rate_limit_and_logout_and_forgot_password(client, captured_otps, db_session):
    _register_and_verify(client, captured_otps, email="iit2025011@iiita.ac.in", username="user11")
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401

    for _ in range(5):
        r = client.post("/api/auth/login", json={"email": "iit2025011@iiita.ac.in", "password": "WrongPassword1"})
        assert r.status_code == 401

    locked = client.post("/api/auth/login", json={"email": "iit2025011@iiita.ac.in", "password": "Password1"})
    assert locked.status_code == 429

    # Forgot password flow
    db_session.query(RateLimitEvent).update({"created_at": utcnow() - timedelta(minutes=2)})
    db_session.commit()
    fp = client.post("/api/auth/forgot-password", json={"email": "iit2025011@iiita.ac.in"})
    assert fp.status_code == 200
    reset_otp = captured_otps[-1]["code"]
    rp = client.post(
        "/api/auth/reset-password",
        json={"email": "iit2025011@iiita.ac.in", "otp": reset_otp, "new_password": "NewPassword2"},
    )
    assert rp.status_code == 200

    ok = client.post("/api/auth/login", json={"email": "iit2025011@iiita.ac.in", "password": "NewPassword2"})
    assert ok.status_code == 200


def test_privacy_report_and_admin_ban(client, captured_otps, db_session):
    _register_and_verify(client, captured_otps, email="admin@iiita.ac.in", username="adminuser")
    client.post("/api/auth/logout")

    # Second user registers and checks public profile doesn't leak email/password_hash
    _register_and_verify(client, captured_otps, email="iit2025099@iiita.ac.in", username="student99")
    pub = client.get("/api/users/adminuser")
    assert pub.status_code == 200
    data = pub.json()
    assert "email" not in data
    assert "password_hash" not in data

    # Report adminuser (or another user)
    rep = client.post("/api/users/adminuser/report", json={"reason": "Suspected cheating in duel"})
    assert rep.status_code == 201

    # Non-admin cannot open admin endpoints
    assert client.get("/api/admin/users").status_code == 403

    # Log in as admin and ban student99
    client.post("/api/auth/login", json={"email": "admin@iiita.ac.in", "password": "Password1"})
    users = client.get("/api/admin/users").json()
    target = [u for u in users if u["username"] == "student99"][0]
    ban_res = client.post(f"/api/admin/users/{target['id']}/ban")
    assert ban_res.status_code == 200
    assert ban_res.json()["is_banned"] is True

    reports = client.get("/api/admin/reports").json()
    assert len(reports) == 1
    assert reports[0]["reported_username"] == "adminuser"

    # Banned user cannot log in
    client.post("/api/auth/logout")
    banned_login = client.post("/api/auth/login", json={"email": "iit2025099@iiita.ac.in", "password": "Password1"})
    assert banned_login.status_code == 403
