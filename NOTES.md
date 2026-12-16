# DuelForces — Study Guide & Architecture Notes (`NOTES.md`)

This document explains how every part of DuelForces works, why key design decisions were made, and how to explain the codebase in SDE internship interviews.

---

## 1. Repository Map (Every Folder & Key File)

### Root
- `.env.example`: Environment template (`.env` is gitignored).
- `.gitignore`: Prevents `.env`, `.venv/`, `node_modules/`, and `*.db` from being committed.
- `README.md`: Overview, game modes table, architecture diagram, and local setup.
- `NOTES.md`: This study guide.

### `backend/app/`
- `config.py`: Loads `.env` and validates `JWT_SECRET` (refuses to boot if `< 32` characters).
- `disposable_domains.py`: Blocked disposable email domains list for signup anti-spam.
- `database.py`: SQLAlchemy engine + `SessionLocal` + `utcnow()` (naive UTC timestamps for SQLite & PostgreSQL parity).
- `models.py`: SQLAlchemy models:
  - Auth & Moderation: `User`, `PasswordResetToken`, `RateLimitEvent`, `UserReport`
  - Platforms & Caches: `HandleVerification`, `CodeforcesProfileCache`, `CodeforcesProblem`, `LeetCodeProfileCache`, `LeetCodeProblem`, `CacheMeta`
  - Rooms & Matchmaking: `Room`, `RoomPlayer`, `RoomProblem`, `RoomPlayerProblem`, `MatchmakingQueue`
  - Legacy Duels, History, Badges & Dev: `Duel`, `DuelProblem`, `DuelRatingHistory`, `Notification`, `UserBadge`, `MockEvent`
- `security.py`: `bcrypt` password hashing, SHA-256 reset token hashing, PyJWT signing (`30d` Remember Me vs `1d` standard), `httpOnly` cookie helpers, email/username validation, and DB-backed sliding-window rate limiter.
- `email_service.py`: Sends one-time password reset links over SMTP TLS, or prints `[DEV RESET LINK]` in backend logs if `SMTP_HOST` is blank.
- `main.py`: FastAPI initialization, single-origin CORS (`allow_credentials=True`), table creation, and routers.

### `backend/app/routers/`
- `auth.py`: `/register`, `/login` (username or email + remember_me), `/logout`, `/forgot-password`, `/reset-password`, `/me`.
- `users.py`: Profile editing, avatar upload/serving (Pillow resized to WebP), `/discover`, `/search`, `/{username}/profile` (with `by_mode` stats), and `/{username}/report`.
- `rooms.py`: `/api/rooms` create, `/open`, `/live`, `/my`, `/join`, `/{code}`, `/settings`, `/leave`, `/kick/{username}`, `/start`, `/ready`, `/reroll`, `/give-up`, `/decline-invite`.
- `matchmaking.py`: `/api/matchmaking/join`, `/poll`, `/cancel`.
- `codeforces.py` & `leetcode.py`: Handle verification start/check, unlink, and 5-minute manual refresh.
- `leaderboards.py`: `/coding` (CF + LC solved, filterable by institute & country) and `/duel` (min 3 rated games, filterable by mode & platform).
- `notifications.py`, `admin.py`, `duels.py`, `mock_dev.py`.

### `backend/app/services/`
- `room_engine.py`: Shared room lifecycle, 6-char code generator, multi-player problem selection, 3-minute ready timeout handling, ICPC scoreboard ranking, and pairwise Elo.
- `matchmaking_service.py`: Quick Match queue management, widening rating windows, stale-poll cleanup, and 3-consecutive-rematch cap.
- `codeforces_service.py` & `leetcode_service.py`: Rate-limited API clients with retries and DB caching.
- `badges_service.py`: Evaluates all 24 badges across duels, battles, quick matches, problem volume, CF ranks, and 60-day consistency.
- `mock_provider.py`: Offline simulated CF/LC data backed by `MockEvent`.

### `frontend/src/`
- `api/client.js`: Cookie-aware `fetch` wrapper with cold-start slow-request indicator and `missing_platform` error propagation.
- `pages/`: `LandingPage`, `SignupPage`, `LoginPage`, `ForgotPasswordPage`, `ResetPasswordPage`, `ArenaPage` (3 mode cards + join code + tabs), `RoomPage` (lobby + ready check + live ICPC scoreboard + podium), `ProfilePage`, `LeaderboardsPage`, `NotificationsPage`, `SettingsPage`, `AdminPage`, `MockDevPage`.

---

## 2. Why OTP Was Removed & How Password Reset Works

- **Open Signup (No OTP)**: Removing the campus email restriction and signup OTP friction lets anyone try DuelForces immediately after submitting `username`, `email`, and `password`. To prevent spam without OTP emails, we enforce:
  1. **IP Rate Limit**: Max 5 signups per IP per hour (`RateLimitEvent` `action="signup_ip"`).
  2. **Disposable Email Blocking**: Rejects domains listed in `disposable_domains.py`.
- **One-Time Password Reset Links**:
  - `POST /api/auth/forgot-password` generates a 256-bit cryptographically random token (`secrets.token_urlsafe(32)`), stores only its **SHA-256 hash** in `password_reset_tokens` with a **30-minute expiry**, and sends `{FRONTEND_ORIGIN}/reset-password?token=...` via SMTP (or backend console log in dev mode).
  - *Interview Note*: Passwords use slow `bcrypt` because users pick low-entropy passwords; a 256-bit random reset token has $2^{256}$ entropy so SHA-256 cannot be brute-forced and allows fast indexed DB lookup. Once used, `used=True` prevents replay.

---

## 3. Room Lifecycle (`WAITING -> READY_CHECK -> LIVE -> FINISHED / CANCELLED`)

1. **`WAITING` (Lobby)**:
   - Host creates a `DUEL` (max 2) or `BATTLE` (3–10) room and receives a unique 6-character code excluding `0/O/1/I`.
   - Frontend polls every **3 seconds**. Players must have verified handles for the room's platform (`missing_platform` triggers a `"Verify now"` link).
   - Host can toggle Public (`Open Rooms`), edit settings, kick players, or Start. If the host leaves, ownership passes to the earliest-joined player; if empty, the room is `CANCELLED`.
   - Lobbies expire automatically after **30 minutes** if not started (and direct Duel Room invites expire after **10 minutes**).
2. **`READY_CHECK`**:
   - On Start, backend excludes problems solved or attempted by **any** player in the room.
   - Players have **3 minutes** to review problems, use up to 2 LeetCode re-rolls each (which reset all Ready flags), and click **I'm Ready**.
   - If the 3-minute timer expires, unready players are removed; if enough ready players remain (`>= 2` for Duel/Quick Match, `>= 3` for Battle), the game transitions to `LIVE`; otherwise it is `CANCELLED`.
3. **`LIVE`**:
   - Frontend polls every **10 seconds**; backend throttles external CF/LC checks to at most once every 10 seconds per room ("check on request", no background worker needed).
   - Only each player's first `OK` submission with platform timestamp inside `[start_time, end_time]` counts.
4. **`FINISHED`**:
   - Triggered when time ends, all active players solve every problem, or `<= 1` non-gave-up player remains.
   - Players are ranked by `(gave_up asc, total_solved desc, total_solve_seconds asc)` with ties sharing the same `final_rank`.

---

## 4. Mode Flows & Pairwise Elo

### Quick Match (`QUICK_MATCH`)
1. Player picks `codeforces`, `leetcode`, or `mix` plus `1`, `2`, or `3` problems (`2` or `3` for Mix) and clicks **Find Match** (`POST /api/matchmaking/join`).
2. Frontend polls `POST /api/matchmaking/poll` every 3 seconds. Any queue entry whose `last_polled_at` is older than **15 seconds** (e.g. closed tab) is purged.
3. Matching rules:
   - Same platform **and same problem count**, closest `duel_rating`.
   - Rating window starts at `±100`, widens by `+50` every 15 seconds (`100 -> 150 -> 200 -> 250 -> 300 -> 350 -> 400`), and becomes `Any rating` after 105s. Both players' current windows must permit the match.
   - **Anti-Rematch Guard**: If the last 3 Quick Matches within 1 hour for either player were all against the same candidate, that pairing is blocked.
4. Matched pair enters a `QUICK_MATCH` room (`1–3` problems, `30` min, `is_rated=True`, CF rating = average `±100`, LC = `Medium`) directly in `READY_CHECK`.

### Pairwise Elo in Battle Rooms (3–10 Players)
For `N` players in a rated room, we treat each pair `(i, j)` (`i != j`) as a mini 1v1 match based on `final_rank`:
- Actual score: $S_{ij} = 1.0$ if $\text{rank}_i < \text{rank}_j$, $0.5$ if tied, $0.0$ if $\text{rank}_i > \text{rank}_j$.
- Expected score: $E_{ij} = \frac{1}{1 + 10^{(R_j - R_i)/400}}$.
- Rating change: $\Delta R_i = \text{round}\left(\frac{K_i}{N - 1} \sum_{j \neq i} (S_{ij} - E_{ij})\right)$, where $K_i = 32$ for the first 10 rated games and $24$ afterwards.
- Scaling by $\frac{1}{N - 1}$ ensures total rating swing per game stays bounded around $\pm K$ regardless of lobby size, and reduces identically to standard 1v1 Elo when $N = 2$.

---

## 5. Why Coding Activity & Duel Leaderboards Are Separate

- **Coding Activity Leaderboard** measures total long-term practice volume (`CF unique solved + LC total solved`).
- **Duel Elo Leaderboard** measures head-to-head speed and accuracy under time pressure (`min 3 rated games`), filterable by mode (`All` / `Quick Match` / `Duel Room` / `Battle Room`) and platform.

---

## 6. Known Limitations

1. **LeetCode Partial History**: Public GraphQL only returns ~20 recent accepted submissions, mitigated by `READY_CHECK` + 2 LeetCode re-rolls per player.
2. **LeetCode Attempt Tracking**: LeetCode does not expose failed/non-AC attempts publicly, so LeetCode problems show `Not tried` or `Solved` (whereas Codeforces also shows `Attempted`).
3. **LeetCode Public GraphQL Fragility**: External rate limits or schema shifts gracefully fall back to `"LeetCode data unavailable"` using cached stats.
4. **Database Schema Migrations**: Uses `SQLAlchemy` `create_all` for simplicity; schema changes in production should use Alembic or a fresh DB.
