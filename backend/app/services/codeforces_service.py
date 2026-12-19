"""Codeforces official API client with shared 2-second rate limiter, backoff retries, and DB caching."""

from collections import Counter, deque
from datetime import datetime, timedelta, timezone
import json
import random
import threading
import time

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.database import utcnow
from app.models import CacheMeta, CodeforcesProblem, CodeforcesProfileCache, User

CF_API_BASE = "https://codeforces.com/api"
CF_MIN_INTERVAL_SECONDS = 2.05
PROFILE_AUTO_REFRESH_MINUTES = 30
PROFILE_MANUAL_COOLDOWN_MINUTES = 5
PROBLEMSET_REFRESH_HOURS = 24

# Reliable fallback easy problems for handle verification if problemset cache is empty/unreachable.
FALLBACK_VERIFY_PROBLEMS = [
    {"contest_id": 4, "index": "A", "name": "Watermelon", "rating": 800},
    {"contest_id": 71, "index": "A", "name": "Way Too Long Words", "rating": 800},
    {"contest_id": 231, "index": "A", "name": "Team", "rating": 800},
    {"contest_id": 158, "index": "A", "name": "Next Round", "rating": 800},
    {"contest_id": 50, "index": "A", "name": "Domino piling", "rating": 800},
    {"contest_id": 282, "index": "A", "name": "Bit++", "rating": 800},
]


class CodeforcesAPIError(Exception):
    """Raised when Codeforces API fails or returns a non-OK status."""


class _QueuedRateLimiter:
    """Thread-safe FIFO-queued rate limiter so all CF requests stay <= 1 per 2s and wait instead of failing."""

    def __init__(self, min_interval: float, max_queue: int = 60, max_wait_seconds: float = 120.0) -> None:
        self._cond = threading.Condition()
        self._queue: deque[object] = deque()
        self._last_call = 0.0
        self._min_interval = min_interval
        self._max_queue = max_queue
        self._max_wait_seconds = max_wait_seconds

    def queue_depth(self) -> int:
        with self._cond:
            return len(self._queue)

    def wait(self) -> None:
        ticket = object()
        deadline = time.monotonic() + self._max_wait_seconds
        with self._cond:
            if len(self._queue) >= self._max_queue:
                raise CodeforcesAPIError("Codeforces request queue is busy. Please retry in a moment.")
            self._queue.append(ticket)
            try:
                while self._queue[0] is not ticket:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise CodeforcesAPIError("Timed out waiting in Codeforces API queue.")
                    self._cond.wait(timeout=remaining)

                # Reserve our spaced slot while at the head of the queue.
                now = time.monotonic()
                elapsed = now - self._last_call
                if elapsed < self._min_interval:
                    time.sleep(self._min_interval - elapsed)
                self._last_call = time.monotonic()
            finally:
                # Always remove our ticket (whether front or aborted) and wake the next waiter.
                try:
                    self._queue.remove(ticket)
                except ValueError:
                    pass
                self._cond.notify_all()


_cf_rate_limiter = _QueuedRateLimiter(CF_MIN_INTERVAL_SECONDS)


def _cf_get(endpoint: str, params: dict | None = None) -> dict | list:
    """Call an official Codeforces API endpoint with rate limiting and exponential backoff."""
    url = f"{CF_API_BASE}/{endpoint}"
    backoff = 2.0

    for attempt in range(3):
        _cf_rate_limiter.wait()
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.get(url, params=params)
        except httpx.RequestError as exc:
            if attempt == 2:
                raise CodeforcesAPIError(f"Network error calling Codeforces: {exc}") from exc
            time.sleep(backoff)
            backoff *= 2
            continue

        if resp.status_code in (429, 502, 503, 504):
            if attempt == 2:
                raise CodeforcesAPIError(f"Codeforces temporary error ({resp.status_code}).")
            time.sleep(backoff)
            backoff *= 2
            continue

        try:
            payload = resp.json()
        except ValueError as exc:
            raise CodeforcesAPIError("Invalid JSON response from Codeforces.") from exc

        if payload.get("status") != "OK":
            comment = payload.get("comment", "Codeforces API error")
            if "call limit" in comment.lower() and attempt < 2:
                time.sleep(backoff)
                backoff *= 2
                continue
            raise CodeforcesAPIError(comment)

        return payload["result"]

    raise CodeforcesAPIError("Codeforces API retries exhausted.")


def fetch_user_info(handle: str) -> dict:
    """Fetch basic Codeforces user.info record for a single handle."""
    if settings.mock_mode:
        from app.services.mock_provider import mock_cf_user_info
        return mock_cf_user_info(handle)
    res = _cf_get("user.info", {"handles": handle})
    if not res:
        raise CodeforcesAPIError("Codeforces user not found.")
    return res[0]


def fetch_user_rating(handle: str) -> list[dict]:
    """Fetch rating history from Codeforces user.rating."""
    if settings.mock_mode:
        from app.services.mock_provider import mock_cf_user_rating
        return mock_cf_user_rating(handle)
    return _cf_get("user.rating", {"handle": handle})


def fetch_user_status(handle: str, count: int = 10000) -> list[dict]:
    """Fetch user submissions from Codeforces user.status."""
    if settings.mock_mode:
        from app.services.mock_provider import mock_cf_user_status
        return mock_cf_user_status(handle)
    return _cf_get("user.status", {"handle": handle, "from": 1, "count": count})


def fetch_all_user_status(handle: str, page_size: int = 10000) -> list[dict]:
    """Fetch complete user.status history, paginating beyond 10,000 submissions when needed."""
    first_batch = fetch_user_status(handle, count=page_size)
    if settings.mock_mode or not first_batch or len(first_batch) < page_size:
        return first_batch

    all_subs = list(first_batch)
    start = 1 + len(first_batch)
    while True:
        batch = _cf_get("user.status", {"handle": handle, "from": start, "count": page_size})
        if not batch:
            break
        all_subs.extend(batch)
        if len(batch) < page_size:
            break
        start += len(batch)
    return all_subs


def fetch_recent_status(count: int = 1000) -> list[dict]:
    """Fetch recent global submissions via Codeforces problemset.recentStatus."""
    if settings.mock_mode:
        from app.services.mock_provider import mock_cf_recent_status
        return mock_cf_recent_status(count=count)
    return _cf_get("problemset.recentStatus", {"count": count})


def ensure_cf_problemset_cached(db: Session, force: bool = False) -> None:
    """Refresh the Codeforces problemset + contest years at most once every 24 hours."""
    meta = db.query(CacheMeta).filter(CacheMeta.key == "cf_problemset").first()
    now = utcnow()
    if not force and meta and (now - meta.updated_at) < timedelta(hours=PROBLEMSET_REFRESH_HOURS):
        if db.query(CodeforcesProblem.id).first() is not None:
            return

    if settings.mock_mode:
        from app.services.mock_provider import mock_cf_problemset
        problems, contest_years = mock_cf_problemset()
    else:
        ps_data = _cf_get("problemset.problems")
        problems = ps_data.get("problems", [])
        # Fetch contest list once so each problem knows its contest start year for freshness filters.
        contests = _cf_get("contest.list", {"gym": "false"})
        contest_years = {}
        for c in contests:
            start_ts = c.get("startTimeSeconds")
            if start_ts:
                contest_years[c["id"]] = datetime.fromtimestamp(start_ts, tz=timezone.utc).year

    # Replace cached problem rows cleanly.
    db.query(CodeforcesProblem).delete()
    batch = []
    seen = set()
    for p in problems:
        cid = p.get("contestId")
        idx = p.get("index")
        name = p.get("name")
        if not cid or not idx or not name:
            continue
        key = (cid, idx)
        if key in seen:
            continue
        seen.add(key)
        batch.append(
            CodeforcesProblem(
                contest_id=cid,
                problem_index=idx,
                name=name[:255],
                rating=p.get("rating"),
                tags_json=json.dumps(p.get("tags", [])),
                contest_year=contest_years.get(cid),
                cached_at=now,
            )
        )
        if len(batch) >= 1000:
            db.bulk_save_objects(batch)
            batch.clear()
    if batch:
        db.bulk_save_objects(batch)

    if meta:
        meta.updated_at = now
    else:
        db.add(CacheMeta(key="cf_problemset", updated_at=now))
    db.commit()


def pick_verification_problem(db: Session) -> dict:
    """Pick a random easy Codeforces problem (rating 800-1000) for handle verification."""
    easy = (
        db.query(CodeforcesProblem)
        .filter(CodeforcesProblem.rating >= 800, CodeforcesProblem.rating <= 1000)
        .limit(200)
        .all()
    )
    if easy:
        chosen = random.choice(easy)
        return {
            "contest_id": chosen.contest_id,
            "index": chosen.problem_index,
            "name": chosen.name,
            "rating": chosen.rating,
        }
    return random.choice(FALLBACK_VERIFY_PROBLEMS)


def _normalize_cf_avatar(info: dict) -> str | None:
    """Return usable avatar URL from Codeforces user.info, ignoring CF's generic placeholder."""
    url = info.get("titlePhoto") or info.get("avatar") or ""
    if not url:
        return None
    if url.startswith("//"):
        url = "https:" + url
    lowered = url.lower()
    if "no-title" in lowered or "no-avatar" in lowered:
        return None
    return url


def _cf_problem_unique_key(prob: dict) -> tuple | None:
    """Identify a Codeforces problem uniquely by (contestId, index), matching CF profile counts.

    Includes Gym/mashup problems (contestId >= 100000) and non-contest sources like acmsguru.
    """
    cid = prob.get("contestId")
    idx = prob.get("index")
    if cid is not None and idx:
        return (int(cid), str(idx))
    ps_name = prob.get("problemsetName")
    if ps_name and idx:
        return (str(ps_name), str(idx))
    name = prob.get("name")
    if idx and name:
        return ("named", str(name), str(idx))
    return None


def _cf_problem_url(prob: dict) -> str:
    """Build the appropriate Codeforces URL for main problemset, Gym/mashup, or acmsguru."""
    cid = prob.get("contestId")
    idx = prob.get("index") or ""
    ps_name = prob.get("problemsetName")
    if cid is not None:
        cid_int = int(cid)
        if cid_int >= 100000:
            return f"https://codeforces.com/gym/{cid_int}/problem/{idx}"
        return f"https://codeforces.com/problemset/problem/{cid_int}/{idx}"
    if ps_name == "acmsguru":
        return f"https://codeforces.com/problemsets/acmsguru/problem/99999/{idx}"
    return "https://codeforces.com/problemset"


def sync_cf_profile_cache(db: Session, user: User) -> CodeforcesProfileCache | None:
    """Fetch latest Codeforces info, rating history, and all-time unique solved stats into DB cache."""
    if not user.cf_handle:
        return None

    handle = user.cf_handle
    info = fetch_user_info(handle)
    rating_history = fetch_user_rating(handle)
    submissions = fetch_all_user_status(handle)

    # Deduplicate ALL accepted problems across problemset, Gym/mashups, and acmsguru by (contestId, index).
    solved_problems: dict[tuple, dict] = {}
    tag_attempted_probs: dict[str, set[tuple]] = {}
    tag_solved_probs: dict[str, set[tuple]] = {}
    tag_failed_subs: Counter[str] = Counter()
    recent_accepted: list[dict] = []
    active_days_60d: set[str] = set()
    cutoff_60d_ts = int((utcnow() - timedelta(days=60)).timestamp())

    for sub in submissions:
        prob = sub.get("problem") or {}
        key = _cf_problem_unique_key(prob)
        if key is None:
            continue

        verdict = sub.get("verdict")
        for tag in prob.get("tags", []):
            tag_attempted_probs.setdefault(tag, set()).add(key)
            if verdict == "OK":
                tag_solved_probs.setdefault(tag, set()).add(key)
            elif verdict not in (None, "TESTING"):
                tag_failed_subs[tag] += 1

        if verdict != "OK":
            continue

        cid = prob.get("contestId")
        idx = prob.get("index")
        ts = int(sub.get("creationTimeSeconds") or 0)
        if ts >= cutoff_60d_ts:
            day_str = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")
            active_days_60d.add(day_str)

        if len(recent_accepted) < 15:
            recent_accepted.append(
                {
                    "contestId": cid,
                    "problemsetName": prob.get("problemsetName"),
                    "index": idx,
                    "name": prob.get("name", ""),
                    "rating": prob.get("rating"),
                    "creationTimeSeconds": ts,
                    "url": _cf_problem_url(prob),
                }
            )

        if key not in solved_problems:
            solved_problems[key] = prob

    # Compute weak topics from tags with >= 3 attempted problems (lowest solve rate, most fails).
    weak_candidates = []
    for tag, att_keys in tag_attempted_probs.items():
        if len(att_keys) < 3:
            continue
        solved_cnt = len(tag_solved_probs.get(tag, set()))
        solve_rate = solved_cnt / len(att_keys)
        fails = tag_failed_subs.get(tag, 0)
        # Only mark as weak when solve_rate < 1.0 or multiple failed attempts occurred.
        if solve_rate < 1.0 or fails >= 2:
            weak_candidates.append((solve_rate, -fails, len(att_keys), tag))
    weak_candidates.sort()
    weak_tags = [t for _, _, _, t in weak_candidates[:5]]

    rating_buckets: Counter[str] = Counter()
    tag_counter: Counter[str] = Counter()
    for prob in solved_problems.values():
        r = prob.get("rating")
        bucket = str(r) if r else "Unrated"
        rating_buckets[bucket] += 1
        for tag in prob.get("tags", []):
            tag_counter[tag] += 1

    # Sort numeric rating buckets cleanly, keeping Unrated at the end.
    sorted_buckets = dict(
        sorted(
            rating_buckets.items(),
            key=lambda kv: (1, 0) if kv[0] == "Unrated" else (0, int(kv[0])),
        )
    )
    top_tags = [{"tag": t, "count": c} for t, c in tag_counter.most_common(12)]
    trimmed_history = [
        {
            "contestId": item.get("contestId"),
            "contestName": item.get("contestName"),
            "ratingUpdateTimeSeconds": item.get("ratingUpdateTimeSeconds"),
            "newRating": item.get("newRating"),
        }
        for item in rating_history[-40:]
    ]

    now = utcnow()
    cache = db.query(CodeforcesProfileCache).filter(CodeforcesProfileCache.user_id == user.id).first()
    if not cache:
        cache = CodeforcesProfileCache(user_id=user.id, handle=handle)
        db.add(cache)

    cache.handle = handle
    cache.rating = info.get("rating")
    cache.max_rating = info.get("maxRating")
    cache.rank = info.get("rank")
    cache.max_rank = info.get("maxRank")
    cache.avatar_url = _normalize_cf_avatar(info)
    cache.unique_solved_count = len(solved_problems)
    cache.rating_history_json = json.dumps(trimmed_history)
    cache.solved_by_rating_json = json.dumps(sorted_buckets)
    cache.top_tags_json = json.dumps(top_tags)
    cache.weak_tags_json = json.dumps(weak_tags)
    cache.recent_accepted_json = json.dumps(recent_accepted)
    cache.active_days_60d_json = json.dumps(sorted(active_days_60d))
    cache.fetched_at = now
    db.commit()
    db.refresh(cache)
    from app.services import badges_service, practice_service
    practice_service.mark_upsolves_solved_from_cf(db, user.id, set(solved_problems.keys()))
    badges_service.evaluate_badges_for_user(db, user)
    return cache


def get_cf_profile_with_auto_refresh(db: Session, user: User) -> tuple[CodeforcesProfileCache | None, str | None]:
    """Return cached CF profile, refreshing automatically if older than 30 minutes."""
    if not user.cf_handle:
        return None, None

    cache = db.query(CodeforcesProfileCache).filter(CodeforcesProfileCache.user_id == user.id).first()
    needs_refresh = (
        cache is None
        or cache.handle.lower() != user.cf_handle.lower()
        or (utcnow() - cache.fetched_at) > timedelta(minutes=PROFILE_AUTO_REFRESH_MINUTES)
    )
    if needs_refresh:
        try:
            cache = sync_cf_profile_cache(db, user)
            return cache, None
        except CodeforcesAPIError as exc:
            # Keep stale cache if available so the profile page never crashes on API outages.
            return cache, str(exc)
    return cache, None


def get_cf_solved_and_attempted(handle: str) -> tuple[set[tuple[int, str]], set[tuple[int, str]]]:
    """Return (solved_keys, attempted_keys) from full CF submission history for duel problem selection."""
    submissions = fetch_all_user_status(handle)
    solved: set[tuple[int, str]] = set()
    attempted: set[tuple[int, str]] = set()
    for sub in submissions:
        prob = sub.get("problem") or {}
        cid = prob.get("contestId")
        idx = prob.get("index")
        if not cid or not idx:
            continue
        key = (int(cid), str(idx))
        attempted.add(key)
        if sub.get("verdict") == "OK":
            solved.add(key)
    return solved, attempted


def pick_cf_increasing_spread(candidates: list, count: int, min_r: int, max_r: int) -> list:
    """Pick `count` problems spread evenly across [min_r, max_r] (e.g. 4 in 1200-1800 -> 1200,1400,1600,1800)."""
    if count <= 1 or len(candidates) <= 1:
        return random.sample(candidates, count)

    picked = []
    used_ids = set()
    for i in range(count):
        # Compute evenly spaced target rating for slot i and round to nearest 100.
        raw_target = min_r + ((max_r - min_r) * i) / (count - 1)
        target = round(raw_target / 100) * 100
        remaining = [p for p in candidates if p.id not in used_ids]
        min_dist = min(abs((p.rating or target) - target) for p in remaining)
        closest_pool = [p for p in remaining if abs((p.rating or target) - target) == min_dist]
        choice = random.choice(closest_pool)
        picked.append(choice)
        used_ids.add(choice.id)

    picked.sort(key=lambda p: p.rating or 0)
    return picked
