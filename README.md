# DuelForces

**1v1 coding duels for IIIT Allahabad**

DuelForces is a campus-exclusive competitive programming platform built for IIIT Allahabad (`@iiita.ac.in`) students. Students verify their institute email, link their Codeforces and LeetCode accounts, inspect each other's coding analytics, climb campus leaderboards, and battle 1v1 on common unsolved problems.

---

## Features

- **IIIT Allahabad Exclusive Auth**: `@iiita.ac.in` email enforcement, 6-digit hashed OTP verification (10m expiry, 5 max attempts, 60s resend cooldown), password reset via OTP, bcrypt password hashing, httpOnly `SameSite=Lax` JWT cookies, DB-backed rate limiting, and auto-filled branch/year from roll-number emails (e.g. `iit2025063@iiita.ac.in` -> `IT`, `2025`).
- **Student Profiles & Verification**:
  - **Codeforces**: Ownership verified via a 3-minute `COMPILATION_ERROR` submission challenge; displays rating, max rating, rank colors, rating graph, unique solved count, solved-by-rating buckets, top tags, and recent accepted submissions.
  - **LeetCode**: Ownership verified via profile Summary/About bio token; displays Easy/Medium/Hard/Total solved, contest rating, and recent accepted submissions with graceful fallback (`"LeetCode data unavailable"`).
  - **Avatars**: Custom upload (max 1 MB, JPG/PNG/WebP, resized and stored in DB), Codeforces avatar fallback, or initials.
- **1v1 Duel Engine**:
  - Direct challenges or **Open Challenges** in the Arena.
  - Platforms: **Codeforces**, **LeetCode**, or **Mix** (1, 3, or 5 problems).
  - Custom duration input (10–180 whole minutes) with quick-pick chips and live IST end-time preview.
  - **Ready Check & Re-roll**: 3-minute ready check before the clock starts; up to 2 LeetCode re-rolls per player to handle LeetCode's partial public history.
  - **Check-on-Request Scoring**: Serverless/sleep-friendly winner detection using platform submission timestamps (never detection time), tie-break by lower total solve time, Elo rating updates, Give Up, Spectating, and Rematch.
- **Duel Arena & Notifications**: Filterable student discovery, open challenge board, incoming/outgoing/ongoing/completed tabs, live spectate list, and 15-second polled notification alerts.
- **Two Separate Leaderboards**: **Coding Activity** (CF + LC combined solved) and **Duel Elo** (min 3 rated duels), both filterable by branch and academic year.
- **Achievements & Badges**: 20 badges across duel wins, streaks, Giant Slayer, Speed Demon, Clean Sweep, Platform Master, Problem Solver milestones, Codeforces ranks, and 60-day consistency.
- **Admin Moderation & Mock Mode**: Admin panel to ban/unban users, cancel duels, and review user reports; `MOCK_MODE=true` + `/dev/mock` simulator for offline local testing.

---

## Screenshots (Placeholders)

> Add screenshots after running locally:
> - `docs/screenshots/landing.png` — Landing Page
> - `docs/screenshots/arena.png` — Duel Arena & Student Discovery
> - `docs/screenshots/duel.png` — Live 1v1 Duel Room
> - `docs/screenshots/profile.png` — Student Profile & Rating Graphs
> - `docs/screenshots/leaderboards.png` — Coding Activity & Duel Elo Leaderboards

---

## Architecture

```mermaid
flowchart LR
    Browser["React + Vite + Tailwind UI"] -->|"/api/* (httpOnly Cookie)"| Proxy["Vite Dev Proxy / CORS"]
    Proxy --> API["FastAPI Backend"]
    API --> Auth["Auth & OTP / Rate Limiter"]
    API --> Engine["Duel Engine (Check-on-Request)"]
    API --> DB[("SQLite / PostgreSQL")]
    Engine -->|"2s Rate Limiter"| CF["Codeforces Official API"]
    Engine -->|"1s Rate Limiter"| LC["LeetCode GraphQL API"]
    Engine -->|"When MOCK_MODE=true"| Mock["Mock Provider & /dev/mock"]
```

---

## How Duels, Selection, and Scoring Work

1. **Challenge Creation**: A student sends a direct invite or posts an Open Challenge (max 1 active duel, max 5 pending outgoing invites, invites expire in 10 minutes).
2. **Problem Selection (on Accept)**:
   - **Codeforces**: Fetches full `user.status` history for both players, excludes every problem either player solved OR attempted, and selects randomly matching rating range, include/exclude tags, and optional contest-year freshness.
   - **LeetCode**: Excludes paid-only problems and recent accepted submissions of both players.
3. **Ready Check**: Both players inspect the chosen problems for up to 3 minutes. Players may re-roll LeetCode problems up to 2 times each. The duel timer starts only when both click **I'm Ready**.
4. **Winner Detection ("Check on Request")**:
   - Whenever the duel page is opened or polled (every 10s), the backend checks platform submissions at most once per 10 seconds per duel.
   - Only each player's **first** `OK` submission between `start_time` and `end_time` counts, scored using the **platform's submission timestamp**.
   - **Winner**: More problems solved -> tie-break by lower total solve time -> draw if still tied.
   - **Elo**: Starts at `1200`, `K=32` for first 10 duels then `K=24` (`draw = 0.5`). Unrated duels record history without modifying Elo.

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

Open `http://localhost:5173`. Vite proxies `/api/*` to `http://127.0.0.1:8000` so `httpOnly` cookies work seamlessly.

### 3. Mock Mode & Demo Data (Optional, Offline Testing)

In `backend\.env`, set `MOCK_MODE=true`, then run the seed script once:

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\seed_dev.py
```

Demo accounts (password `Password1`): `iit2025063@iiita.ac.in`, `iit2025012@iiita.ac.in`, `admin@iiita.ac.in`, etc.
When `MOCK_MODE=true`, open `/dev/mock` in the browser to simulate solves and bio tokens with one click!

### 4. Running Automated Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests -v
```
