"""LeetCode public GraphQL client with rate limiting, retries, and graceful fallback caching."""

from datetime import datetime, timedelta, timezone
import json
import threading
import time

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.database import utcnow
from app.models import CacheMeta, LeetCodeProblem, LeetCodeProfileCache, User

LC_GRAPHQL_URL = "https://leetcode.com/graphql"
LC_MIN_INTERVAL_SECONDS = 1.0
PROFILE_AUTO_REFRESH_MINUTES = 30
PROFILE_MANUAL_COOLDOWN_MINUTES = 5
PROBLEMSET_REFRESH_HOURS = 24


class LeetCodeAPIError(Exception):
    """Raised when LeetCode GraphQL fails or user does not exist."""


class _RateLimiter:
    def __init__(self, min_interval: float) -> None:
        self._lock = threading.Lock()
        self._last = 0.0
        self._min_interval = min_interval

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            diff = now - self._last
            if diff < self._min_interval:
                time.sleep(self._min_interval - diff)
            self._last = time.monotonic()


_lc_limiter = _RateLimiter(LC_MIN_INTERVAL_SECONDS)


def _lc_graphql(query: str, variables: dict | None = None) -> dict:
    """Execute a LeetCode GraphQL POST request with rate limiting and exponential backoff."""
    headers = {
        "Content-Type": "application/json",
        "Referer": "https://leetcode.com/",
        "User-Agent": "Mozilla/5.0 (compatible; DuelForces/1.0)",
    }
    backoff = 1.0

    for attempt in range(3):
        _lc_limiter.wait()
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(
                    LC_GRAPHQL_URL,
                    json={"query": query, "variables": variables or {}},
                    headers=headers,
                )
        except httpx.RequestError as exc:
            if attempt == 2:
                raise LeetCodeAPIError(f"Network error calling LeetCode: {exc}") from exc
            time.sleep(backoff)
            backoff *= 2
            continue

        if resp.status_code in (429, 502, 503, 504):
            if attempt == 2:
                raise LeetCodeAPIError(f"LeetCode temporary error ({resp.status_code}).")
            time.sleep(backoff)
            backoff *= 2
            continue

        if resp.status_code != 200:
            raise LeetCodeAPIError(f"LeetCode returned HTTP {resp.status_code}.")

        try:
            body = resp.json()
        except ValueError as exc:
            raise LeetCodeAPIError("Invalid JSON from LeetCode.") from exc

        if body.get("errors") and not body.get("data"):
            raise LeetCodeAPIError(body["errors"][0].get("message", "LeetCode GraphQL error"))

        return body.get("data") or {}

    raise LeetCodeAPIError("LeetCode API retries exhausted.")


_USER_PROFILE_QUERY = """
query getUserProfile($username: String!) {
  matchedUser(username: $username) {
    username
    profile {
      aboutMe
    }
    submitStatsGlobal {
      acSubmissionNum {
        difficulty
        count
      }
    }
    userCalendar {
      submissionCalendar
    }
  }
  userContestRanking(username: $username) {
    rating
  }
  recentAcSubmissionList(username: $username, limit: 20) {
    title
    titleSlug
    timestamp
  }
}
"""

_PROBLEMSET_QUERY = """
query problemsetQuestionList($categorySlug: String, $limit: Int, $skip: Int, $filters: QuestionListFilterInput) {
  problemsetQuestionList: questionList(
    categorySlug: $categorySlug
    limit: $limit
    skip: $skip
    filters: $filters
  ) {
    total: totalNum
    questions: data {
      title
      titleSlug
      difficulty
      paidOnly: isPaidOnly
      topicTags {
        name
        slug
      }
    }
  }
}
"""


def fetch_lc_user_bundle(username: str) -> dict:
    """Fetch profile aboutMe, solved counts, contest rating, and recent ACs from LeetCode."""
    if settings.mock_mode:
        from app.services.mock_provider import mock_lc_user_bundle
        return mock_lc_user_bundle(username)

    data = _lc_graphql(_USER_PROFILE_QUERY, {"username": username})
    matched = data.get("matchedUser")
    if not matched:
        raise LeetCodeAPIError(f"LeetCode user '{username}' not found.")

    ac_nums = (matched.get("submitStatsGlobal") or {}).get("acSubmissionNum") or []
    counts = {"All": 0, "Easy": 0, "Medium": 0, "Hard": 0}
    for item in ac_nums:
        diff = item.get("difficulty")
        if diff in counts:
            counts[diff] = int(item.get("count") or 0)

    contest = data.get("userContestRanking") or {}
    recent_raw = data.get("recentAcSubmissionList") or []
    recent = [
        {
            "title": item.get("title", ""),
            "slug": item.get("titleSlug", ""),
            "timestamp": int(item.get("timestamp") or 0),
            "url": f"https://leetcode.com/problems/{item.get('titleSlug', '')}/",
        }
        for item in recent_raw
        if item.get("titleSlug")
    ]

    # Parse submissionCalendar (epoch-second -> count JSON) for 60-day consistency tracking.
    active_days_60d: list[str] = []
    cal_raw = (matched.get("userCalendar") or {}).get("submissionCalendar")
    if cal_raw:
        try:
            cal_map = json.loads(cal_raw)
            cutoff_ts = int((utcnow() - timedelta(days=60)).timestamp())
            days = {
                datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime("%Y-%m-%d")
                for ts, cnt in cal_map.items()
                if int(ts) >= cutoff_ts and int(cnt) > 0
            }
            active_days_60d = sorted(days)
        except (ValueError, TypeError):
            active_days_60d = []

    return {
        "username": matched.get("username", username),
        "about_me": ((matched.get("profile") or {}).get("aboutMe") or ""),
        "total_solved": counts["All"],
        "easy_solved": counts["Easy"],
        "medium_solved": counts["Medium"],
        "hard_solved": counts["Hard"],
        "contest_rating": round(float(contest["rating"]), 1) if contest.get("rating") is not None else None,
        "recent_accepted": recent,
        "active_days_60d": active_days_60d,
    }


def fetch_lc_recent_ac_slugs(username: str) -> dict[str, int]:
    """Return mapping of {slug: earliest_recent_ac_timestamp_in_window} for duel checking."""
    bundle = fetch_lc_user_bundle(username)
    # Note: LeetCode lists newest first; keep all recent ACs so duel engine filters by start..end.
    return bundle.get("recent_accepted", [])


def ensure_lc_problemset_cached(db: Session, force: bool = False) -> None:
    """Cache LeetCode problem list (title, slug, difficulty, topic tags, paid-only) at most once/day."""
    meta = db.query(CacheMeta).filter(CacheMeta.key == "lc_problemset").first()
    now = utcnow()
    if not force and meta and (now - meta.updated_at) < timedelta(hours=PROBLEMSET_REFRESH_HOURS):
        if db.query(LeetCodeProblem.id).first() is not None:
            return

    questions: list[dict] = []
    if settings.mock_mode:
        from app.services.mock_provider import mock_lc_problemset
        questions = mock_lc_problemset()
    else:
        # Fetch in batches of 500 (cap at 3500 to avoid long timeouts).
        skip = 0
        limit = 500
        while skip < 3500:
            data = _lc_graphql(
                _PROBLEMSET_QUERY,
                {"categorySlug": "", "limit": limit, "skip": skip, "filters": {}},
            )
            plist = data.get("problemsetQuestionList") or {}
            batch_q = plist.get("questions") or []
            if not batch_q:
                break
            questions.extend(batch_q)
            total = int(plist.get("total") or 0)
            skip += limit
            if skip >= total:
                break

    db.query(LeetCodeProblem).delete()
    rows = []
    seen = set()
    for q in questions:
        slug = q.get("titleSlug")
        title = q.get("title")
        diff = q.get("difficulty")
        if not slug or not title or diff not in ("Easy", "Medium", "Hard"):
            continue
        if slug in seen:
            continue
        seen.add(slug)
        tags = [t.get("name") for t in (q.get("topicTags") or []) if t.get("name")]
        rows.append(
            LeetCodeProblem(
                slug=slug[:255],
                title=title[:255],
                difficulty=diff,
                tags_json=json.dumps(tags),
                is_paid_only=bool(q.get("paidOnly")),
                cached_at=now,
            )
        )
        if len(rows) >= 1000:
            db.bulk_save_objects(rows)
            rows.clear()
    if rows:
        db.bulk_save_objects(rows)

    if meta:
        meta.updated_at = now
    else:
        db.add(CacheMeta(key="lc_problemset", updated_at=now))
    db.commit()


def sync_lc_profile_cache(db: Session, user: User) -> LeetCodeProfileCache | None:
    """Fetch latest LeetCode stats and store in DB cache."""
    if not user.lc_username:
        return None

    bundle = fetch_lc_user_bundle(user.lc_username)
    now = utcnow()
    cache = db.query(LeetCodeProfileCache).filter(LeetCodeProfileCache.user_id == user.id).first()
    if not cache:
        cache = LeetCodeProfileCache(user_id=user.id, username=bundle["username"])
        db.add(cache)

    cache.username = bundle["username"]
    cache.total_solved = bundle["total_solved"]
    cache.easy_solved = bundle["easy_solved"]
    cache.medium_solved = bundle["medium_solved"]
    cache.hard_solved = bundle["hard_solved"]
    cache.contest_rating = bundle["contest_rating"]
    cache.recent_accepted_json = json.dumps(bundle["recent_accepted"])
    cache.active_days_60d_json = json.dumps(bundle["active_days_60d"])
    cache.fetched_at = now
    db.commit()
    db.refresh(cache)
    from app.services import badges_service, practice_service
    recent_slugs = {item["slug"] for item in bundle["recent_accepted"] if item.get("slug")}
    practice_service.mark_upsolves_solved_from_lc(db, user.id, recent_slugs)
    badges_service.evaluate_badges_for_user(db, user)
    return cache


def get_lc_profile_with_auto_refresh(db: Session, user: User) -> tuple[LeetCodeProfileCache | None, str | None]:
    """Return cached LeetCode profile, refreshing if older than 30 minutes, never breaking on errors."""
    if not user.lc_username:
        return None, None

    cache = db.query(LeetCodeProfileCache).filter(LeetCodeProfileCache.user_id == user.id).first()
    needs_refresh = (
        cache is None
        or cache.username.lower() != user.lc_username.lower()
        or (utcnow() - cache.fetched_at) > timedelta(minutes=PROFILE_AUTO_REFRESH_MINUTES)
    )
    if needs_refresh:
        try:
            cache = sync_lc_profile_cache(db, user)
            return cache, None
        except LeetCodeAPIError:
            # Per spec: never break a page if LeetCode fails; show friendly message & keep cached values.
            return cache, "LeetCode data unavailable"
    return cache, None
