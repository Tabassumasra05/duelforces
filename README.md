# DuelForces

**1v1 coding duels on Codeforces & LeetCode problems**

DuelForces is an open competitive programming battleground where coders link their Codeforces and LeetCode accounts, inspect each other's coding stats, climb global/institute/country leaderboards, and compete across **Quick Match**, **Duel Rooms**, **Battle Rooms**, and **Solo Practice** on unsolved problems.

---

## Features

- **Open Signup & Secure Auth**: Immediate account activation on signup (3–20 char username, email, optional institute & country, password + confirm), login with username or email + Remember Me (`30d` vs `1d`), one-time hashed password reset links (`30m` expiry, printed in backend logs when SMTP is unconfigured), `bcrypt` password hashing, `httpOnly` `SameSite=Lax` JWT cookies, 5/IP/hour signup anti-spam, disposable email domain blocking, and 5-attempt login lockouts.
- **Profiles & Handle Verification**:
  - **Codeforces**: Ownership verified via a 3-minute `COMPILATION_ERROR` challenge; shows rating, max rating, rank colors, rating graph, unique solved count, rating buckets, top tags, and recent ACs.
  - **LeetCode**: Ownership verified via profile Summary/About bio token; shows Easy/Medium/Hard/Total solved, contest rating, and recent ACs with graceful fallback (`"LeetCode data unavailable"`).
  - **Avatars**: Custom upload (`<= 1 MB`, JPG/PNG/WebP resized to WebP in DB), Codeforces avatar fallback, or initials.
  - **Per-Mode Stats**: Breakdown across Quick Match, Duel Room, and Battle Room (including best Battle finish).
- **Four Game Modes**:
  - **⚡ Quick Match**: Ranked 1v1 matchmaking queue (`codeforces`, `leetcode`, or `mix`) where players pick `1`, `2`, or `3` problems (Mix: `2` or `3`), matching closest Duel Elo with same platform & problem count, widening rating window (`±100` to `±400`, then any rating), 15s stale-poll cleanup, and anti-rematch guard.
  - **⚔️ Duel Room**: Private or public 1v1 room with a 6-character shareable join code (`/room/{code}`), plus direct invitations from profiles/Arena.
  - **👥 Battle Room**: 3–10 player contest with mini-ICPC live scoreboard, 1st/2nd/3rd podium standings, and optional pairwise Elo.
  - **🎯 Solo Practice**: 1-player unrated practice reusing the room engine with profile-tailored smart defaults (CF rating, weak topics, LC difficulties, duration), optional **No time limit**, up to **3 pre-start re-rolls** across CF & LC, consecutive-day practice streaks, an auto-completing **Upsolve List**, and fastest-solve **Personal Bests**.
- **Leaderboards & Badges**:
  - **Coding Activity Leaderboard** (CF + LC combined solved) and **Duel Elo Leaderboard** (min 3 rated games, filterable by mode & platform), both filterable by institute & country.
  - **28 Achievement Badges** including `First Quick Match`, `Battle Winner`, `Podium x10`, `Room Host`, `First Practice`, `Practice Streak 7`, `Practice Streak 30`, `100 Practice Problems`, `Giant Slayer`, `Speed Demon`, `Clean Sweep`, `Platform Master`, `Problem Solver`, CF Ranks, and `Consistency`.

---

## Game Modes Overview

| Mode | Players | Access | Problems & Timer | Elo Rating |
| :--- | :--- | :--- | :--- | :--- |
| **⚡ Quick Match** | 2 | Matchmaking Queue | 1, 2, or 3 problems (Mix: 2 or 3), 30 min | Always Rated |
| **⚔️ Duel Room** | 2 | 6-char code / link / invite | 1 to 6 problems (Mix: 2–6); 10–180 min | Host chooses Rated / Unrated |
| **👥 Battle Room** | 3–10 | 6-char code / link / Open Rooms | 1 to 6 problems (Mix: 2–6); 10–180 min | Optional Pairwise Elo |
| **🎯 Solo Practice** | 1 | Arena Solo Practice card | 1 to 6 problems (smart defaults, up to 3 re-rolls); 10–180 min or No limit | Always Unrated |

---

## How Room Codes & Matchmaking Work

1. **6-Character Room Codes**: Generated from `ABCDEFGHJKLMNPQRSTUVWXYZ23456789` (avoiding confusing `0/O` and `1/I`). Joining via the navbar or Arena is case-insensitive, or players can open `/room/{CODE}` directly. Rooms expire after 30 minutes if not started, and each user can be in only one active room or match at a time.
2. **Multi-Player Problem Selection**: When the host clicks **Start**, the backend fetches submission histories for **all** joined players and excludes any problem solved or attempted by any player (partial recent-AC check on LeetCode, handled by the 3-minute **Ready Check + up to 2 LeetCode re-rolls per player**).
3. **Quick Match Matchmaking**: Frontend polls `POST /api/matchmaking/poll` every 3 seconds. Inactive users (>15s without polling) are removed. Rating window starts at `±100` and widens by `50` every 15 seconds up to `±400`, then opens to any rating. Repeated pairings between the same two players are blocked after 3 consecutive matches within 1 hour.

---

## Architecture

```mermaid
flowchart LR
    Browser["React + Vite + Tailwind UI"] -->|"/api/* (httpOnly Cookie)"| Proxy["Vite Dev Proxy / CORS"]
    Proxy --> API["FastAPI Backend"]
    API --> Auth["Auth & Reset Links / Anti-Spam"]
    API --> Rooms["Room Engine (DUEL / BATTLE / SOLO)"]
    API --> Queue["Quick Match Queue"]
    API --> DB[("SQLite / PostgreSQL")]
    Rooms -->|"2s Rate Limiter"| CF["Codeforces Official API"]
    Rooms -->|"1s Rate Limiter"| LC["LeetCode GraphQL API"]
    Rooms -->|"When MOCK_MODE=true"| Mock["Mock Provider & /dev/mock"]
```

---

## Running Locally (Windows PowerShell, No Docker)

### 1. Backend Setup

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item ..\.env.example .env
```

Edit `backend\.env` and set a 32+ character `JWT_SECRET`. Start FastAPI:

```powershell
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend Setup (New Terminal)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api/*` to `http://127.0.0.1:8000` so `httpOnly` cookies work locally.

### 3. Mock Mode & Demo Data (Offline Testing)

In `backend\.env`, set `MOCK_MODE=true`, then run the seed script once:

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\seed_dev.py
```

When `MOCK_MODE=true`, open `/dev/mock` in the browser to simulate solves across Quick Match, Duel Rooms, Battle Rooms, and Solo Practice with one click.

### 4. Running Automated Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests -v
```
