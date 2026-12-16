"""Simulated Codeforces & LeetCode data provider used when MOCK_MODE=true."""

from datetime import timedelta
import hashlib

from app.database import SessionLocal, utcnow
from app.models import MockEvent

# Rich mock Codeforces problemset across ratings 800..2200, tags, and years 2020..2026.
MOCK_CF_PROBLEMS = [
    {"contestId": 1901, "index": "A", "name": "Line Trip", "rating": 800, "tags": ["greedy", "math"], "year": 2023},
    {"contestId": 1902, "index": "A", "name": "Binary Imbalance", "rating": 800, "tags": ["strings", "constructive algorithms"], "year": 2023},
    {"contestId": 1915, "index": "B", "name": "Not Quite Latin Square", "rating": 800, "tags": ["implementation"], "year": 2024},
    {"contestId": 1920, "index": "A", "name": "Satisfying Constraints", "rating": 900, "tags": ["greedy", "math"], "year": 2024},
    {"contestId": 1931, "index": "B", "name": "Make Equal", "rating": 900, "tags": ["greedy"], "year": 2024},
    {"contestId": 1941, "index": "B", "name": "Rudolf and 121", "rating": 1000, "tags": ["dp", "greedy"], "year": 2024},
    {"contestId": 1955, "index": "B", "name": "Progressive Square", "rating": 1000, "tags": ["implementation", "sortings"], "year": 2024},
    {"contestId": 1968, "index": "C", "name": "Assembly via Remainders", "rating": 1000, "tags": ["math", "constructive algorithms"], "year": 2024},
    {"contestId": 1971, "index": "D", "name": "Binary Cut", "rating": 1100, "tags": ["greedy", "strings"], "year": 2024},
    {"contestId": 1985, "index": "D", "name": "Manhattan Circle", "rating": 1100, "tags": ["math", "implementation"], "year": 2024},
    {"contestId": 1990, "index": "B", "name": "Array Craft", "rating": 1200, "tags": ["constructive algorithms", "greedy"], "year": 2024},
    {"contestId": 1996, "index": "C", "name": "Sort", "rating": 1200, "tags": ["dp", "strings"], "year": 2024},
    {"contestId": 2000, "index": "D", "name": "Right Left Wrong", "rating": 1200, "tags": ["two pointers", "greedy"], "year": 2024},
    {"contestId": 2004, "index": "C", "name": "Splitting Items", "rating": 1200, "tags": ["games", "greedy"], "year": 2024},
    {"contestId": 2008, "index": "D", "name": "Sakurako's Hobby", "rating": 1300, "tags": ["graphs", "dfs and similar"], "year": 2025},
    {"contestId": 2014, "index": "D", "name": "Robert Hood and Mrs Hood", "rating": 1400, "tags": ["two pointers", "sortings"], "year": 2025},
    {"contestId": 2020, "index": "C", "name": "Bitwise Balancing", "rating": 1400, "tags": ["bitmasks", "greedy"], "year": 2025},
    {"contestId": 2025, "index": "C", "name": "New Game", "rating": 1300, "tags": ["two pointers", "greedy"], "year": 2025},
    {"contestId": 2030, "index": "C", "name": "A TRUE Battle", "rating": 1300, "tags": ["games", "greedy"], "year": 2025},
    {"contestId": 2033, "index": "E", "name": "Sakurako Kosuke and Permutation", "rating": 1400, "tags": ["graphs", "math"], "year": 2025},
    {"contestId": 2036, "index": "D", "name": "I Love 1543", "rating": 1500, "tags": ["implementation"], "year": 2025},
    {"contestId": 2040, "index": "C", "name": "Ordered Permutations", "rating": 1600, "tags": ["combinatorics", "constructive algorithms"], "year": 2025},
    {"contestId": 2044, "index": "E", "name": "Insane Problem", "rating": 1500, "tags": ["binary search", "math"], "year": 2025},
    {"contestId": 2050, "index": "E", "name": "Three Strings", "rating": 1500, "tags": ["dp", "strings"], "year": 2025},
    {"contestId": 2060, "index": "E", "name": "Graph Composition", "rating": 1600, "tags": ["dsu", "graphs"], "year": 2026},
    {"contestId": 2065, "index": "E", "name": "Skibidus and Rizz", "rating": 1600, "tags": ["greedy", "strings"], "year": 2026},
    {"contestId": 2070, "index": "D", "name": "Tree Jumps", "rating": 1700, "tags": ["dp", "trees"], "year": 2026},
    {"contestId": 2075, "index": "C", "name": "Two Colors", "rating": 1800, "tags": ["binary search", "math"], "year": 2026},
    {"contestId": 1500, "index": "A", "name": "Going Home", "rating": 1800, "tags": ["hashing", "math"], "year": 2021},
    {"contestId": 1350, "index": "B", "name": "Orac and Models", "rating": 1400, "tags": ["dp", "number theory"], "year": 2020},
]

MOCK_LC_PROBLEMS = [
    {"title": "Two Sum", "titleSlug": "two-sum", "difficulty": "Easy", "paidOnly": False, "topicTags": [{"name": "Array"}, {"name": "Hash Table"}]},
    {"title": "Valid Parentheses", "titleSlug": "valid-parentheses", "difficulty": "Easy", "paidOnly": False, "topicTags": [{"name": "String"}, {"name": "Stack"}]},
    {"title": "Best Time to Buy and Sell Stock", "titleSlug": "best-time-to-buy-and-sell-stock", "difficulty": "Easy", "paidOnly": False, "topicTags": [{"name": "Array"}, {"name": "Dynamic Programming"}]},
    {"title": "Climbing Stairs", "titleSlug": "climbing-stairs", "difficulty": "Easy", "paidOnly": False, "topicTags": [{"name": "Dynamic Programming"}]},
    {"title": "Maximum Subarray", "titleSlug": "maximum-subarray", "difficulty": "Medium", "paidOnly": False, "topicTags": [{"name": "Array"}, {"name": "Dynamic Programming"}]},
    {"title": "Coin Change", "titleSlug": "coin-change", "difficulty": "Medium", "paidOnly": False, "topicTags": [{"name": "Dynamic Programming"}, {"name": "Breadth-First Search"}]},
    {"title": "Course Schedule", "titleSlug": "course-schedule", "difficulty": "Medium", "paidOnly": False, "topicTags": [{"name": "Graph"}, {"name": "Topological Sort"}]},
    {"title": "Number of Islands", "titleSlug": "number-of-islands", "difficulty": "Medium", "paidOnly": False, "topicTags": [{"name": "Graph"}, {"name": "Depth-First Search"}]},
    {"title": "Longest Increasing Subsequence", "titleSlug": "longest-increasing-subsequence", "difficulty": "Medium", "paidOnly": False, "topicTags": [{"name": "Binary Search"}, {"name": "Dynamic Programming"}]},
    {"title": "3Sum", "titleSlug": "3sum", "difficulty": "Medium", "paidOnly": False, "topicTags": [{"name": "Array"}, {"name": "Two Pointers"}]},
    {"title": "Merge Intervals", "titleSlug": "merge-intervals", "difficulty": "Medium", "paidOnly": False, "topicTags": [{"name": "Array"}, {"name": "Sorting"}]},
    {"title": "Word Ladder", "titleSlug": "word-ladder", "difficulty": "Hard", "paidOnly": False, "topicTags": [{"name": "Breadth-First Search"}, {"name": "String"}]},
    {"title": "Trapping Rain Water", "titleSlug": "trapping-rain-water", "difficulty": "Hard", "paidOnly": False, "topicTags": [{"name": "Two Pointers"}, {"name": "Stack"}]},
    {"title": "Edit Distance", "titleSlug": "edit-distance", "difficulty": "Medium", "paidOnly": False, "topicTags": [{"name": "String"}, {"name": "Dynamic Programming"}]},
    {"title": "Median of Two Sorted Arrays", "titleSlug": "median-of-two-sorted-arrays", "difficulty": "Hard", "paidOnly": False, "topicTags": [{"name": "Binary Search"}, {"name": "Divide and Conquer"}]},
    {"title": "Merge k Sorted Lists", "titleSlug": "merge-k-sorted-lists", "difficulty": "Hard", "paidOnly": False, "topicTags": [{"name": "Linked List"}, {"name": "Heap"}]},
    {"title": "Serialize and Deserialize Binary Tree", "titleSlug": "serialize-and-deserialize-binary-tree", "difficulty": "Hard", "paidOnly": False, "topicTags": [{"name": "Tree"}, {"name": "Depth-First Search"}]},
    {"title": "Invert Binary Tree", "titleSlug": "invert-binary-tree", "difficulty": "Easy", "paidOnly": False, "topicTags": [{"name": "Tree"}, {"name": "Depth-First Search"}]},
    {"title": "Contains Duplicate", "titleSlug": "contains-duplicate", "difficulty": "Easy", "paidOnly": False, "topicTags": [{"name": "Array"}, {"name": "Hash Table"}]},
    {"title": "Meeting Rooms II", "titleSlug": "meeting-rooms-ii", "difficulty": "Medium", "paidOnly": True, "topicTags": [{"name": "Greedy"}, {"name": "Heap"}]},
]


def _seed_int(handle: str) -> int:
    return int(hashlib.sha256(handle.lower().encode("utf-8")).hexdigest()[:8], 16)


def _rank_for_rating(rating: int) -> str:
    if rating >= 1900:
        return "candidate master"
    if rating >= 1600:
        return "expert"
    if rating >= 1400:
        return "specialist"
    if rating >= 1200:
        return "pupil"
    return "newbie"


def mock_cf_user_info(handle: str) -> dict:
    s = _seed_int(handle)
    rating = 900 + (s % 11) * 100  # 900..1900
    max_rating = rating + 80
    return {
        "handle": handle,
        "rating": rating,
        "maxRating": max_rating,
        "rank": _rank_for_rating(rating),
        "maxRank": _rank_for_rating(max_rating),
        "titlePhoto": None,
    }


def mock_cf_user_rating(handle: str) -> list[dict]:
    info = mock_cf_user_info(handle)
    base = max(800, info["rating"] - 250)
    now_ts = int(utcnow().timestamp())
    return [
        {
            "contestId": 1900 + i * 10,
            "contestName": f"Mock CF Round #{i + 1}",
            "ratingUpdateTimeSeconds": now_ts - (6 - i) * 14 * 86400,
            "newRating": base + i * 50,
        }
        for i in range(6)
    ]


def mock_cf_problemset() -> tuple[list[dict], dict[int, int]]:
    contest_years = {p["contestId"]: p["year"] for p in MOCK_CF_PROBLEMS}
    return MOCK_CF_PROBLEMS, contest_years


def mock_cf_user_status(handle: str) -> list[dict]:
    """Combine baseline solved history with dev-simulated MockEvent submissions."""
    s = _seed_int(handle)
    now_ts = int(utcnow().timestamp())
    # Give every mock handle 2 baseline solved problems from old 2020/2021 contests, leaving 2023-2026 free for duels.
    subs = [
        {
            "id": 1,
            "problem": {"contestId": 1350, "index": "B", "name": "Orac and Models", "rating": 1400, "tags": ["dp"]},
            "verdict": "OK",
            "creationTimeSeconds": now_ts - ((s % 10) + 1) * 86400,
        },
        {
            "id": 2,
            "problem": {"contestId": 1500, "index": "A", "name": "Going Home", "rating": 1800, "tags": ["math"]},
            "verdict": "OK",
            "creationTimeSeconds": now_ts - ((s % 5) + 2) * 86400,
        },
    ]

    db = SessionLocal()
    try:
        events = (
            db.query(MockEvent)
            .filter(MockEvent.platform == "codeforces", MockEvent.handle.ilike(handle))
            .order_by(MockEvent.id.desc())
            .all()
        )
        prob_lookup = {(p["contestId"], p["index"]): p for p in MOCK_CF_PROBLEMS}
        for ev in events:
            if ev.event_type != "submission" or not ev.problem_key:
                continue
            cid_str, idx = ev.problem_key.split(":", 1)
            cid = int(cid_str)
            meta = prob_lookup.get((cid, idx), {"name": f"Problem {cid}{idx}", "rating": 1200, "tags": []})
            subs.append(
                {
                    "id": 1_000_000 + ev.id,
                    "problem": {
                        "contestId": cid,
                        "index": idx,
                        "name": meta["name"],
                        "rating": meta.get("rating"),
                        "tags": meta.get("tags", []),
                    },
                    "verdict": ev.verdict or "OK",
                    "creationTimeSeconds": ev.event_ts,
                }
            )
    finally:
        db.close()

    # Sort newest first just like official Codeforces API
    subs.sort(key=lambda x: x["creationTimeSeconds"], reverse=True)
    return subs


def mock_cf_recent_status(count: int = 1000) -> list[dict]:
    """Simulate Codeforces problemset.recentStatus across all users in mock mode."""
    db = SessionLocal()
    subs: list[dict] = []
    try:
        events = (
            db.query(MockEvent)
            .filter(MockEvent.platform == "codeforces", MockEvent.event_type == "submission")
            .order_by(MockEvent.id.desc())
            .limit(count)
            .all()
        )
        prob_lookup = {(p["contestId"], p["index"]): p for p in MOCK_CF_PROBLEMS}
        for ev in events:
            if not ev.problem_key:
                continue
            cid_str, idx = ev.problem_key.split(":", 1)
            cid = int(cid_str)
            meta = prob_lookup.get((cid, idx), {"name": f"Problem {cid}{idx}", "rating": 1200, "tags": []})
            subs.append(
                {
                    "id": 1_000_000 + ev.id,
                    "problem": {
                        "contestId": cid,
                        "index": idx,
                        "name": meta["name"],
                        "rating": meta.get("rating"),
                        "tags": meta.get("tags", []),
                    },
                    "author": {"members": [{"handle": ev.handle}]},
                    "verdict": ev.verdict or "OK",
                    "creationTimeSeconds": ev.event_ts,
                }
            )
    finally:
        db.close()
    return subs


def mock_lc_problemset() -> list[dict]:
    return MOCK_LC_PROBLEMS


def mock_lc_user_bundle(username: str) -> dict:
    s = _seed_int(username)
    easy = 30 + (s % 40)
    med = 25 + (s % 60)
    hard = 5 + (s % 20)
    now = utcnow()
    active_days = [(now - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(0, 10, 2)]

    about_me = f"Competitive programmer ({username}) practicing DSA."
    recent = [
        {
            "title": "Contains Duplicate",
            "slug": "contains-duplicate",
            "timestamp": int((now - timedelta(days=2)).timestamp()),
            "url": "https://leetcode.com/problems/contains-duplicate/",
        }
    ]

    db = SessionLocal()
    try:
        events = (
            db.query(MockEvent)
            .filter(MockEvent.platform == "leetcode", MockEvent.handle.ilike(username))
            .order_by(MockEvent.id.desc())
            .all()
        )
        slug_lookup = {p["titleSlug"]: p["title"] for p in MOCK_LC_PROBLEMS}
        for ev in events:
            if ev.event_type == "bio_token" and ev.payload_text:
                about_me += f" {ev.payload_text}"
            elif ev.event_type == "submission" and ev.problem_key and (ev.verdict or "OK") == "OK":
                recent.append(
                    {
                        "title": slug_lookup.get(ev.problem_key, ev.problem_key),
                        "slug": ev.problem_key,
                        "timestamp": ev.event_ts,
                        "url": f"https://leetcode.com/problems/{ev.problem_key}/",
                    }
                )
    finally:
        db.close()

    recent.sort(key=lambda x: x["timestamp"], reverse=True)
    return {
        "username": username,
        "about_me": about_me,
        "total_solved": easy + med + hard,
        "easy_solved": easy,
        "medium_solved": med,
        "hard_solved": hard,
        "contest_rating": float(1450 + (s % 450)),
        "recent_accepted": recent[:20],
        "active_days_60d": active_days,
    }
