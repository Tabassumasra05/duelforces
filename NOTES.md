# DuelForces — Study Guide & Architecture Notes (`NOTES.md`)

This document explains how every part of DuelForces works, why key design decisions were made, and how to walk through the codebase in SDE internship interviews.

---

## 1. Repository Map (Every Folder & Key File)

### Root
- `.env.example`: Safe template of required environment variables (`.env` is gitignored).
- `.gitignore`: Blocks `.env`, `.venv/`, `node_modules/`, and `*.db` files from ever being committed.
- `README.md`: Project overview, architecture diagram, and setup instructions.
- `NOTES.md`: This interview study guide.

### `backend/app/`
- `config.py`: Loads `.env` and validates `JWT_SECRET` (refuses to start if `< 32` characters).
- `database.py`: SQLAlchemy engine + `SessionLocal` + `utcnow()`. Stores **naive UTC** datetimes everywhere so SQLite (which strips `tzinfo`) and PostgreSQL behave identically.
- `models.py`: SQLAlchemy ORM tables:
  - `User`, `OtpCode`, `RateLimitEvent`, `UserReport`
  - `HandleVerification`, `CodeforcesProfileCache`, `CodeforcesProblem`, `LeetCodeProfileCache`, `LeetCodeProblem`, `CacheMeta`
  - `Duel`, `DuelProblem`, `DuelRatingHistory`
  - `Notification`, `UserBadge`, `MockEvent`
- `schemas.py`: Pydantic request/response schemas (notably `PublicUserOut` **never** includes `email` or `password_hash`).
- `security.py`: `bcrypt` password & OTP hashing, PyJWT signing/verification, `httpOnly` cookie helpers, IIITA email parser (`iit2025063` -> `IT`, `2025`), academic year calculator, and DB-backed sliding-window rate limiter.
- `dependencies.py`: FastAPI dependencies `get_current_user`, `get_current_active_user` (blocks banned users), `get_current_admin`, and throttled `last_seen_at` updates.
- `email_service.py`: Sends OTP emails over SMTP with TLS, or logs `[DEV OTP]` to console when `SMTP_HOST` is blank.
- `main.py`: FastAPI app creation, strict single-origin CORS (`allow_credentials=True`), `Base.metadata.create_all`, and router mounting.

### `backend/app/routers/`
- `auth.py`: `/api/auth/register`, `verify-otp`, `resend-otp`, `login`, `logout`, `forgot-password`, `reset-password`, `me`.
- `users.py`: Profile editing, password change, account deletion, avatar upload/serving (Pillow resized to 256px WebP), `/discover`, `/search`, `/{username}/profile`, and `/{username}/report`.
- `admin.py`: Admin-only user listing, ban/unban toggle, duel cancellation, and report status updates.
- `codeforces.py` & `leetcode.py`: Handle verification start/check, unlink, and manual refresh (5-minute cooldown).
- `duels.py`: Challenge creation, `/open`, `/live`, `/my`, `/{id}` (runs check-on-request), `/accept`, `/reject`, `/cancel`, `/ready`, `/reroll`, `/give-up`, `/rematch`.
- `notifications.py`: Unread count + list + mark read.
- `leaderboards.py`: Separate `/coding` and `/duel` endpoints.
- `mock_dev.py`: Dev-only simulator endpoints guarded by `MOCK_MODE=true` (returns 404 otherwise).

### `backend/app/services/`
- `codeforces_service.py`: Official CF API client with shared 2-second thread-safe rate limiter, exponential backoff retries, 30-minute profile cache, and 24-hour problemset + contest-year cache.
- `leetcode_service.py`: LeetCode public GraphQL client with 1-second rate limiter, backoff retries, 30-minute profile cache, 24-hour problemset cache, and non-breaking fallback (`"LeetCode data unavailable"`).
- `duel_engine.py`: Core state machine (`pending` -> `ready_check` -> `active` -> `completed` / `cancelled`), problem selection, re-rolls, timestamp scoring, and Elo calculation.
- `badges_service.py`: Evaluates all 20 achievement badges on duel completion and profile syncs.
- `mock_provider.py`: Offline simulated CF/LC profiles, problemsets, and `MockEvent`-backed submissions.

### `frontend/src/`
- `api/client.js`: `fetch` wrapper with `credentials: "include"` and a 2.5-second slow-request timer that shows a cold-start banner if a free-tier backend is waking up.
- `utils/time.js` & `utils/iiita.js`: Converts UTC timestamps from the API into **IST (`Asia/Kolkata`)** and parses IIITA roll-number emails.
- `components/`: `Logo.jsx` (original `< >` sword + lightning SVG), `Navbar.jsx` (15s notification polling + student search + mock mode banner), `ChallengeForm.jsx`, `RatingGraph.jsx` (pure SVG), `Avatar.jsx`, `PasswordInput.jsx`, `ProtectedRoute.jsx`.
- `pages/`: `LandingPage`, `SignupPage`, `VerifyOtpPage`, `LoginPage`, `ForgotPasswordPage`, `ArenaPage`, `DuelPage`, `LeaderboardsPage`, `ProfilePage`, `NotificationsPage`, `SettingsPage`, `AdminPage`, `MockDevPage`.

---

## 2. Core System Flows

### A. Signup + OTP Verification Flow
1. Frontend parses `iit2025063@iiita.ac.in` to prefill `Branch = IT` and `Admission Year = 2025`.
2. `POST /api/auth/register` validates `@iiita.ac.in`, username format, and password strength (`>=8 chars`, letter + number, `<=72 bytes` for bcrypt).
3. Password is hashed with `bcrypt`, user is saved with `is_verified=False`, and a random 6-digit OTP is hashed with `bcrypt` and stored in `otp_codes` with a 10-minute expiry.
4. `POST /api/auth/verify-otp` enforces max 5 wrong attempts and expiry; on success sets `is_verified=True` and issues a 7-day JWT inside an `httpOnly`, `SameSite=Lax` cookie.

### B. Handle Verification Flows
- **Codeforces**: `POST /api/codeforces/verify/start` picks an easy CF problem (rating 800–1000) and saves `requested_at` + a 3-minute deadline. The student submits a `COMPILATION_ERROR` on Codeforces and clicks Verify. `verify/check` calls `user.status` and verifies a `COMPILATION_ERROR` on that exact problem with `creationTimeSeconds >= requested_at`.
- **LeetCode**: `POST /api/leetcode/verify/start` generates a random token (e.g. `duelforces-a1b2c3d4`). The student pastes it into their LeetCode profile **Summary/About**, and `verify/check` inspects `matchedUser.profile.aboutMe` via GraphQL.

### C. Full Duel Lifecycle
1. **Invite (`pending`)**: Challenger configures platform, 1/3/5 problems, difficulty/rating, tags, CF freshness year, duration (`10..180` min), and rated/unrated. Invitations expire in 10 minutes; max 1 active duel and max 5 pending outgoing invites per student.
2. **Accept -> Selection (`ready_check`)**: Opponent (or first student on an Open Challenge) accepts. Backend fetches both players' histories, excludes solved/attempted problems, picks distinct matching problems, and starts a 3-minute Ready Check.
3. **Ready & Re-roll**: Both players review problems. On LeetCode problems, each player can re-roll up to 2 times (which resets Ready flags so both review the new problem). Timer starts (`active`) only when both press Ready.
4. **Live Play & Completion (`completed`)**: Frontend polls `GET /api/duels/{id}` every 10 seconds. Winner is determined by solved count, then lower total solve seconds from `start_time`, else draw. Rated duels update Elo (`K=32` for first 10 duels, `K=24` after) and award badges.

---

## 3. Key Engineering Decisions (Interview Talking Points)

### Why "Check on Request" Instead of Background Workers?
Free hosting tiers (such as Render) spin down idle web services and do not give persistent background cron/Celery workers for free. Instead of polling every active duel in a background loop:
- Every time a player or spectator loads or polls `GET /api/duels/{id}`, the backend checks `last_checked_at` (throttled to at most once every 10 seconds per duel) and expires stale invitations/ready-checks on demand.
- Because scoring uses the **platform's submission timestamp** (`creationTimeSeconds` / LeetCode `timestamp`) bounded strictly to `[start_time, end_time]`, even if the server slept for hours after `end_time`, opening the duel page later resolves the exact fair winner retroactively.
- If a platform API is down at `end_time`, the duel stays resolvable for 30 minutes of retries before cancelling cleanly with no rating change.

### Codeforces vs. LeetCode Differences & Ready Check / Re-roll
- **Codeforces (`user.status`)** returns a player's **complete submission history**, so we can perform a 100% accurate exclusion of every problem either player has ever solved OR attempted, and also show `Attempted` status during duels.
- **LeetCode's public GraphQL API (`recentAcSubmissionList`)** only exposes the ~20 most recent accepted submissions — not full lifetime solved history and not failed attempts. Therefore, the "unsolved by both" check on LeetCode is **partial**. We solve this product limitation with the **Ready Check + Re-roll** phase (up to 2 re-rolls per player per duel) so a student who already solved a chosen LeetCode problem can swap it out before the clock starts.

### Why Coding Activity and Duel Leaderboards Are Separate
- **Coding Activity Leaderboard** rewards long-term practice volume (`Codeforces unique solved + LeetCode total solved`), which reflects consistency and grind over months.
- **Duel Leaderboard** measures **head-to-head speed and accuracy under time pressure** using Elo rating (and requires at least 3 completed rated duels so one lucky win doesn't top the board).
- Keeping them separate ensures beginners who grind many practice problems and competitive duelists who specialize in fast 1v1s are both recognized fairly without distorting either ranking.

### Rate Limiting & Caching Strategy
- **Codeforces API** allows ~1 request every 2 seconds globally. We enforce this with a single thread-safe `_SharedRateLimiter(2.05s)` in `codeforces_service.py` plus exponential backoff retries.
- **LeetCode GraphQL** uses a 1-second limiter and backoff retries, and never breaks a page on failure.
- **Multi-layer caching**:
  - Problemsets (`CodeforcesProblem` + `contest.list` contest years, `LeetCodeProblem`) refresh at most once every **24 hours**.
  - User profiles (`CodeforcesProfileCache`, `LeetCodeProfileCache`) auto-refresh on view only if older than **30 minutes**, and manual refresh buttons have a **5-minute cooldown**.
- **Auth Rate Limiting**: Stored in the `rate_limit_events` DB table (5 failed logins per email per 15 min, 60s OTP resend cooldown, hourly OTP cap, 10 OTP verify fails per 15 min) so limits persist across restarts and work on both SQLite and PostgreSQL.

### Security Choices
- **httpOnly, SameSite=Lax JWT cookies**: Prevents JavaScript (`XSS`) from reading the JWT token while protecting against cross-site form `POST` CSRF (`SameSite=Lax`). `Secure` is toggled via `COOKIE_SECURE=true` in HTTPS production.
- **Fail-fast `JWT_SECRET`**: App refuses to boot if `JWT_SECRET` is missing or `< 32` characters.
- **Password & OTP Hashing**: Both passwords and 6-digit OTPs are hashed with `bcrypt`; passwords also enforce `<= 72` UTF-8 bytes so `bcrypt` never silently truncates.
- **Strict Data Privacy**: `PublicUserOut` omits `email` and `password_hash`; non-`iiita.ac.in` emails are rejected at registration; uploaded avatars are size-checked (`<= 1 MB`), parsed/re-encoded with Pillow (`WEBP`) to strip malicious payloads, and stored in the DB.

---

## 4. Known Limitations

1. **LeetCode Partial History**: Public GraphQL only reveals recent ~20 ACs, handled via Ready Check + Re-roll.
2. **LeetCode Attempt Tracking**: LeetCode public API does not expose non-AC submissions, so LeetCode duel problems show `Not tried` or `Solved` (whereas Codeforces also shows `Attempted`).
3. **LeetCode API Fragility**: Since LeetCode has no official public API, schema changes or Cloudflare rate limits can cause temporary `"LeetCode data unavailable"` states; caching keeps pages functional.
4. **No Schema Migration Tool (Alembic)**: Uses `Base.metadata.create_all` for simplicity; adding columns to an existing database later requires either Alembic or recreating the dev DB.
