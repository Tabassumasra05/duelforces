"""Phase 3 tests: LeetCode bio-token verification, caching, graceful fallback, and problemset cache."""

from datetime import timedelta

from app.database import utcnow
from app.models import LeetCodeProblem, LeetCodeProfileCache
from app.services import leetcode_service
from app.services.leetcode_service import LeetCodeAPIError


def _signup_login(client, captured_otps, email, username):
    client.post(
        "/api/auth/register",
        json={"full_name": f"User {username}", "username": username, "email": email, "password": "Password1"},
    )
    otp = [o["code"] for o in captured_otps if o["email"] == email][-1]
    client.post("/api/auth/verify-otp", json={"email": email, "otp": otp})


def test_lc_verification_and_graceful_fallback(client, captured_otps, monkeypatch, db_session):
    _signup_login(client, captured_otps, "iit2025063@iiita.ac.in", "asra63")

    bundle = {
        "username": "asra_lc",
        "about_me": "IIITA student",
        "total_solved": 120,
        "easy_solved": 50,
        "medium_solved": 55,
        "hard_solved": 15,
        "contest_rating": 1725.4,
        "recent_accepted": [{"title": "Two Sum", "slug": "two-sum", "timestamp": 1700000000, "url": "https://leetcode.com/problems/two-sum/"}],
        "active_days_60d": ["2026-12-10"],
    }
    monkeypatch.setattr(leetcode_service, "fetch_lc_user_bundle", lambda u: dict(bundle))

    start = client.post("/api/leetcode/verify/start", json={"username": "asra_lc"})
    assert start.status_code == 200
    token = start.json()["token"]

    # Token not yet in bio -> fails
    assert client.post("/api/leetcode/verify/check").status_code == 400

    # Add token to about_me -> succeeds
    bundle["about_me"] = f"Hello! {token}"
    chk = client.post("/api/leetcode/verify/check")
    assert chk.status_code == 200
    assert chk.json()["lc_username"] == "asra_lc"
    assert chk.json()["leetcode"]["total_solved"] == 120

    # Simulate cache > 30 mins old AND LeetCode API failure -> profile still returns 200 with cached values + lc_error
    db_session.query(LeetCodeProfileCache).update({"fetched_at": utcnow() - timedelta(minutes=35)})
    db_session.commit()

    def fail_lc(u):
        raise LeetCodeAPIError("timeout")

    monkeypatch.setattr(leetcode_service, "fetch_lc_user_bundle", fail_lc)
    prof = client.get("/api/users/asra63/profile")
    assert prof.status_code == 200
    body = prof.json()
    assert body["lc_error"] == "LeetCode data unavailable"
    assert body["leetcode"]["total_solved"] == 120

    # Duplicate LC username blocked for another user
    client.post("/api/auth/logout")
    _signup_login(client, captured_otps, "iit2025064@iiita.ac.in", "other64")
    assert client.post("/api/leetcode/verify/start", json={"username": "asra_lc"}).status_code == 409

    # Original user can unlink
    client.post("/api/auth/login", json={"email": "iit2025063@iiita.ac.in", "password": "Password1"})
    assert client.delete("/api/leetcode/unlink").status_code == 200
    assert client.get("/api/users/asra63/profile").json()["user"]["lc_username"] is None


def test_lc_problemset_cache_respects_daily_refresh(db_session, monkeypatch):
    calls = {"count": 0}

    def fake_graphql(query, variables=None):
        calls["count"] += 1
        return {
            "problemsetQuestionList": {
                "total": 2,
                "questions": [
                    {"title": "Two Sum", "titleSlug": "two-sum", "difficulty": "Easy", "paidOnly": False, "topicTags": [{"name": "Array"}]},
                    {"title": "Premium Prob", "titleSlug": "prem-prob", "difficulty": "Medium", "paidOnly": True, "topicTags": [{"name": "DP"}]},
                ],
            }
        }

    monkeypatch.setattr(leetcode_service, "_lc_graphql", fake_graphql)
    leetcode_service.ensure_lc_problemset_cached(db_session)
    assert calls["count"] == 1
    assert db_session.query(LeetCodeProblem).count() == 2

    # Second call within 24h should NOT hit GraphQL again
    leetcode_service.ensure_lc_problemset_cached(db_session)
    assert calls["count"] == 1
