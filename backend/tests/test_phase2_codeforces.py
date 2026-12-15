"""Phase 2 tests: avatar upload/serving, CF COMPILATION_ERROR verification, caching, and search."""

from datetime import timedelta, timezone
import io

from PIL import Image

from app.database import utcnow
from app.models import CodeforcesProfileCache, HandleVerification
from app.routers import auth as auth_router
from app.services import codeforces_service


def _signup_login(client, captured_otps, email, username):
    client.post(
        "/api/auth/register",
        json={"full_name": f"User {username}", "username": username, "email": email, "password": "Password1"},
    )
    otp = [o["code"] for o in captured_otps if o["email"] == email][-1]
    client.post("/api/auth/verify-otp", json={"email": email, "otp": otp})


def test_avatar_upload_validation_and_serve(client, captured_otps):
    _signup_login(client, captured_otps, "iit2025063@iiita.ac.in", "asra63")

    # Reject >1 MB file
    too_big = b"x" * (1024 * 1024 + 10)
    r_big = client.post("/api/users/me/avatar", files={"file": ("big.png", too_big, "image/png")})
    assert r_big.status_code == 400

    # Reject non-image bytes
    r_bad = client.post("/api/users/me/avatar", files={"file": ("bad.txt", b"not an image", "text/plain")})
    assert r_bad.status_code == 400

    # Valid PNG gets resized and served as WebP
    buf = io.BytesIO()
    Image.new("RGB", (600, 600), color=(56, 189, 248)).save(buf, format="PNG")
    r_ok = client.post("/api/users/me/avatar", files={"file": ("pic.png", buf.getvalue(), "image/png")})
    assert r_ok.status_code == 200
    assert r_ok.json()["has_avatar"] is True

    r_get = client.get("/api/users/asra63/avatar")
    assert r_get.status_code == 200
    assert r_get.headers["content-type"].startswith("image/webp")

    r_del = client.delete("/api/users/me/avatar")
    assert r_del.status_code == 200
    assert client.get("/api/users/asra63/avatar").status_code == 404


def test_cf_verification_and_caching_and_search(client, captured_otps, monkeypatch, db_session):
    _signup_login(client, captured_otps, "iit2025063@iiita.ac.in", "asra63")

    monkeypatch.setattr(
        codeforces_service,
        "fetch_user_info",
        lambda h: {"handle": "TouristIIITA", "rating": 1540, "maxRating": 1610, "rank": "specialist", "maxRank": "expert"},
    )
    monkeypatch.setattr(
        codeforces_service,
        "fetch_user_rating",
        lambda h: [{"contestId": 100, "contestName": "CF Round 100", "ratingUpdateTimeSeconds": 1700000000, "newRating": 1540}],
    )
    monkeypatch.setattr(codeforces_service, "ensure_cf_problemset_cached", lambda db, force=False: None)

    start = client.post("/api/codeforces/verify/start", json={"handle": "touristiiita"})
    assert start.status_code == 200, start.text
    prob = start.json()["problem"]
    req_ts = int(utcnow().replace(tzinfo=timezone.utc).timestamp())

    # Submission BEFORE request time should fail
    monkeypatch.setattr(
        codeforces_service,
        "fetch_user_status",
        lambda h, count=25: [
            {
                "problem": {"contestId": prob["contest_id"], "index": prob["index"]},
                "verdict": "COMPILATION_ERROR",
                "creationTimeSeconds": req_ts - 120,
            }
        ],
    )
    assert client.post("/api/codeforces/verify/check").status_code == 400

    # Submission AFTER request time with COMPILATION_ERROR succeeds
    def fake_status(h, count=10000):
        return [
            {
                "problem": {"contestId": prob["contest_id"], "index": prob["index"], "name": prob["name"], "rating": 800, "tags": ["math"]},
                "verdict": "COMPILATION_ERROR",
                "creationTimeSeconds": req_ts + 15,
            },
            {
                "problem": {"contestId": 4, "index": "A", "name": "Watermelon", "rating": 800, "tags": ["math"]},
                "verdict": "OK",
                "creationTimeSeconds": req_ts - 500,
            },
            {
                "problem": {"contestId": 4, "index": "A", "name": "Watermelon", "rating": 800, "tags": ["math"]},
                "verdict": "OK",
                "creationTimeSeconds": req_ts - 400,
            },
        ]

    monkeypatch.setattr(codeforces_service, "fetch_user_status", fake_status)
    chk = client.post("/api/codeforces/verify/check")
    assert chk.status_code == 200, chk.text
    assert chk.json()["cf_handle"] == "TouristIIITA"
    assert chk.json()["codeforces"]["unique_solved_count"] == 1

    # Manual refresh cooldown (5 min)
    r_cool = client.post("/api/codeforces/refresh/asra63")
    assert r_cool.status_code == 429

    # Backdate cache >5 min and test refresh
    db_session.query(CodeforcesProfileCache).update({"fetched_at": utcnow() - timedelta(minutes=6)})
    db_session.commit()
    assert client.post("/api/codeforces/refresh/asra63").status_code == 200

    # Search by CF handle works
    search = client.get("/api/users/search?q=TouristIIITA")
    assert search.status_code == 200
    assert len(search.json()) == 1
    assert search.json()[0]["username"] == "asra63"

    # Second student cannot claim the same CF handle
    client.post("/api/auth/logout")
    _signup_login(client, captured_otps, "iit2025064@iiita.ac.in", "other64")
    dup = client.post("/api/codeforces/verify/start", json={"handle": "touristiiita"})
    assert dup.status_code == 409

    # Original student can unlink
    client.post("/api/auth/login", json={"email": "iit2025063@iiita.ac.in", "password": "Password1"})
    assert client.delete("/api/codeforces/unlink").status_code == 200
    prof = client.get("/api/users/asra63/profile").json()
    assert prof["user"]["cf_handle"] is None

    # Expired 3-min verification fails
    client.post("/api/codeforces/verify/start", json={"handle": "touristiiita"})
    db_session.query(HandleVerification).update({"expires_at": utcnow() - timedelta(seconds=5)})
    db_session.commit()
    exp = client.post("/api/codeforces/verify/check")
    assert exp.status_code == 400
