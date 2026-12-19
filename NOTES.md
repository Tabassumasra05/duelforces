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
- `schema_sync.py`: Automatic non-destructive startup schema sync (`ensure_schema_synced`) that creates missing tables/indexes and runs `ALTER TABLE ... ADD COLUMN` for missing columns on existing SQLite and PostgreSQL databases.
- `models.py`: SQLAlchemy models:
  - Auth & Moderation: `User`, `PasswordResetToken`, `RateLimitEvent`, `UserReport`
  - Platforms & Caches: `HandleVerification`, `CodeforcesProfileCache`, `CodeforcesProblem`, `LeetCodeProfileCache`, `LeetCodeProblem`, `CacheMeta`
  - Rooms & Matchmaking: `Room`, `RoomPlayer`, `RoomProblem`, `RoomPlayerProblem`, `MatchmakingQueue`, `UpsolveItem`, `PersonalBest`
  - Legacy Duels, History, Badges & Dev: `Duel`, `DuelProblem`, `DuelRatingHistory`, `Notification`, `UserBadge`, `MockEvent`
- `security.py`: `bcrypt` password hashing, SHA-256 reset token hashing, PyJWT signing (`30d` Remember Me vs `1d` standard), `httpOnly` cookie helpers, email/username validation, and DB-backed sliding-window rate limiter.
- `email_service.py`: Sends one-time password reset links over SMTP TLS, or prints `[DEV RESET LINK]` in backend logs if `SMTP_HOST` is blank.
- `main.py`: FastAPI initialization, single-origin CORS (`allow_credentials=True`), table creation, and routers.

### `backend/app/routers/`
- `auth.py`: `/register`, `/login` (username or email + remember_me), `/logout`, `/forgot-password`, `/reset-password`, `/me`.
- `users.py`: Profile editing, avatar upload/serving (Pillow resized to WebP), `/discover`, `/search`, `/{username}/profile` (with `by_mode` stats), and `/{username}/report`.
- `rooms.py`: `/api/rooms` create, `/solo/defaults`, `/upsolve/{item_id}` (`DELETE`), `/open`, `/live`, `/my`, `/join`, `/{code}` (with delta `version` polling), `/players/{username}/refresh`, `/settings`, `/leave`, `/kick/{username}`, `/start`, `/ready`, `/reroll`, `/give-up`, `/rematch`, `/decline-invite`.
- `matchmaking.py`: `/api/matchmaking/join`, `/poll`, `/cancel`.
- `codeforces.py` & `leetcode.py`: Handle verification start/check, unlink, and 5-minute manual refresh.
- `leaderboards.py`: `/coding` (CF + LC solved, filterable by institute & country) and `/duel` (min 3 rated games, filterable by mode & platform).
- `notifications.py`, `admin.py`, `duels.py` (delta `version` polling + `/players/{username}/refresh`), `mock_dev.py`.

### `backend/app/services/`
- `live_sync_service.py`: Shared global Codeforces `problemset.recentStatus` poller (1 call/10s across all live games) + hourly check-on-request DB cleanup.
- `room_engine.py`: Shared room lifecycle, 6-char code generator, multi-player problem selection, 3-minute ready timeout handling, 30s CF fallback, per-player quick refresh, queued `FINALIZING` verification, ICPC scoreboard ranking, and pairwise Elo.
- `matchmaking_service.py`: Quick Match queue management, widening rating windows, stale-poll cleanup, and 3-consecutive-rematch cap.
- `codeforces_service.py` & `leetcode_service.py`: Rate-limited API clients with retries and DB caching.
- `practice_service.py`: Solo Practice smart defaults (`get_solo_smart_defaults`), `UpsolveItem` persistence & CF/LC auto-completion, consecutive-day practice streaks, average solve time by CF rating, and `PersonalBest` tracking.
- `badges_service.py`: Evaluates all 28 badges across duels, battles, quick matches, solo practice, problem volume, CF ranks, and 60-day consistency.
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
3. **`LIVE` -> `FINALIZING` -> `FINISHED` ("Match Over")**:
   - Lobby, Ready Check, Live, and Finalizing poll every **5 seconds** passing `?version=...&known_status=...` so unchanged polls return `{"unchanged": true}` and all players see match completion within seconds.
   - Codeforces submission checks use the **shared global `problemset.recentStatus` poller** (1 call per 10 seconds across all live matches) plus a `🔄` per-player quick check (also auto-triggered on tab return, capped at once per 20 seconds per player) and a 30-second fallback only when `recentStatus` may have missed submissions.
   - Only each player's first `OK` submission with platform timestamp inside `[start_time, end_time]` counts, so slower checks never change outcomes.
   - **1v1 (`DUEL` / `QUICK_MATCH`)**: ends **immediately** as soon as any player solves all problems (or when time runs out: most solved wins, then lower total solve time, else Draw). Supports **Rematch** (`POST /api/rooms/{code}/rematch`) with identical settings.
   - **Battle Room (`BATTLE`)**: keeps running after a player solves all problems (`"You finished! Waiting for others..."` shown with live rank) until every non-gave-up player finishes, `<= 1` active player remains, or time expires.
   - Matches enter **`FINALIZING`** ("Finalizing results...") to run one final `user.status` verification per player before assigning `final_rank`, Elo changes, and deduplicated badges in **`FINISHED`**. Participants see a one-time full-screen **Match Over** popup (remembered in `localStorage`); spectators see a winner banner.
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

### Solo Practice (`SOLO`)
1. Reuses `Room` (`mode="SOLO"`, `max_players=1`, `is_rated=False`, optional `no_time_limit=True`). Never appears in `Open Rooms`, `Live Now`, matchmaking, Duel Elo history, or Duel leaderboards.
2. **Smart Defaults (`GET /api/rooms/solo/defaults`)**:
   - **CF Rating**: rounds current CF rating to nearest `100` -> `[r, r+200]` (`[r, r+300]` when increasing difficulty is enabled), or `800–1000` when unrated.
   - **Weak Topics**: `sync_cf_profile_cache` finds CF tags with `>= 3` attempts sorted by lowest solve rate then highest failed attempts (`weak_tags_json`), mixing weak tags with general topics (or unfiltered when sparse).
   - **LC Difficulty & Duration**: infers Easy/Medium/Hard mix from solved breakdown and suggests `~20–30m` per problem.
3. **Pre-Start Preview & Re-roll**: Problems are picked on create in `READY_CHECK` (no 3-minute multiplayer timeout). Player gets up to **3 re-rolls** across **both** Codeforces and LeetCode before clicking **Start**.
4. **End, Upsolve List & Personal Bests**: Ends when all problems solve, time runs out, or **End Practice** is clicked (`give-up` on `SOLO` ends cleanly without `gave_up=True`). Unsolved problems are saved to `upsolve_items` and auto-completed whenever CF or LC AC caches later contain them. Fastest solve times per CF rating bucket & LC difficulty are saved in `personal_bests` and surfaced when beaten.

### Pairwise Elo in Battle Rooms (3–10 Players)
For `N` players in a rated room, we treat each pair `(i, j)` (`i != j`) as a mini 1v1 match based on `final_rank`:
- Actual score: $S_{ij} = 1.0$ if $\text{rank}_i < \text{rank}_j$, $0.5$ if tied, $0.0$ if $\text{rank}_i > \text{rank}_j$.
- Expected score: $E_{ij} = \frac{1}{1 + 10^{(R_j - R_i)/400}}$.
- Rating change: $\Delta R_i = \text{round}\left(\frac{K_i}{N - 1} \sum_{j \neq i} (S_{ij} - E_{ij})\right)$, where $K_i = 32$ for the first 10 rated games and $24$ afterwards.
- Scaling by $\frac{1}{N - 1}$ ensures total rating swing per game stays bounded around $\pm K$ regardless of lobby size, and reduces identically to standard 1v1 Elo when $N = 2$.

---

## 5. Why Coding Activity & Duel Leaderboards Are Separate

- **Coding Activity Leaderboard** measures total long-term practice volume (`CF unique solved + LC total solved`).
  - **Codeforces Unique Solved Counting**: `sync_cf_profile_cache` (`codeforces_service.py`) paginates through `user.status` and deduplicates all accepted (`OK`) submissions by `(contestId, index)` — including regular rounds, Gym/mashup problems (`contestId >= 100000`), and non-contest sources like `acmsguru` (`(problemsetName, index)`) — so it matches Codeforces's *"problems solved for all time"* count and powers the Coding Activity leaderboard and Problem Solver badges.
  - Meanwhile, duel problem selection still picks strictly from the main cached `problemset.problems` pool while excluding anything either player solved or attempted.
- **Duel Elo Leaderboard** measures head-to-head speed and accuracy under time pressure (`min 3 rated games`), filterable by mode (`All` / `Quick Match` / `Duel Room` / `Battle Room`) and platform.

---

## 6. Codeforces Scaling, Rate-Limit Budget & Hourly Cleanup

### Why One Shared Call Scales Better
- Codeforces enforces a strict API limit of **1 request every 2 seconds** (max ~5 requests per 10-second window).
- **Naive approach** (`user.status` per player per duel): 1 live 1v1 duel needs 2 calls every 10s (40% of the global API budget), and 1 10-player Battle Room needs **10 calls every 10s** (~20 seconds just for one poll cycle!). Max capacity is **~2 concurrent 1v1 duels**.
- **Shared global poller** (`problemset.recentStatus?count=1000`): One API call fetches the latest 1,000 global Codeforces submissions and matches all active players & problems across **every live Duel Room, Quick Match, and Battle Room** in a single pass (`live_sync_service.py`). We persist `last_cf_submission_id` in `global_sync_state` so subsequent polls skip already-seen submissions.
- **Estimated capacity**:
  - 1 call per 10s (`~20%` of CF budget) handles live tracking for **dozens of concurrent duels and Battle Rooms simultaneously** (bounded only by global CF submission volume fits inside 1,000 submissions per 10s; during normal hours CF sees ~20–80 submissions/10s).
  - The remaining **4 requests per 10s** (~24/minute) via our FIFO `_QueuedRateLimiter` (`codeforces_service.py`) serve problem selection, handle verification, per-player `🔄` / tab-return refreshes (20s cooldown per player), 30s high-traffic contest fallbacks, and queued final verifications (`FINALIZING` -> `FINISHED`).
  - Frontend polling (5s lobby / 10s live), `?version=` delta responses, and composite DB indexes keep DB & Render CPU load minimal.

### Check-on-Request Hourly Cleanup (No Background Worker)
- On `/api/*` responses, `maybe_run_hourly_cleanup` (`live_sync_service.py`) checks `GlobalSyncState.last_cleanup_at` and runs **at most once per hour**:
  - **Deletes**: `CANCELLED`/expired `WAITING` rooms, `cancelled`/`declined`/`expired`/expired-`pending` invitations, stale matchmaking queue entries (`>15s` unpolled), notifications older than **30 days**, rate-limit/login-attempt logs older than **1 day**, and used or expired password reset tokens.
  - **Never deletes**: finished matches (`FINISHED`/`completed`), `DuelRatingHistory`, `UserBadge`, or `User` rows.

---

### Automatic Startup Schema Sync (`schema_sync.py`)
- SQLAlchemy's `Base.metadata.create_all()` creates brand-new tables, **but does not add new columns or indexes to existing tables** when new features ship to an existing Neon PostgreSQL or local SQLite database.
- On every startup (`main.py`), `ensure_schema_synced(engine)` inspects live tables and compares them against `Base.metadata`:
  1. Creates any missing tables (such as `global_sync_state`) via `create_all`.
  2. Adds any missing columns with safe default values (`ALTER TABLE ... ADD COLUMN IF NOT EXISTS` on PostgreSQL; checked `ALTER TABLE ... ADD COLUMN` on SQLite) so existing rows and `NOT NULL` constraints never fail.
  3. Creates any missing indexes with `CREATE INDEX IF NOT EXISTS`.
  4. Deduplicates any legacy duplicate `user_badges` rows (keeping earliest `id` per `(user_id, slug)`) and ensures unique index `uq_user_badge_idx`, so badges like `"First Duel"` can never appear twice.
  5. Logs every change (`[duelforces.schema] INFO: ...`) and **never drops or deletes existing user data**.

---

## 7. Known Limitations
1. **LeetCode Partial History**: Public GraphQL only returns ~20 recent accepted submissions, mitigated by `READY_CHECK` + 2 LeetCode re-rolls per player.
2. **LeetCode Attempt Tracking**: LeetCode does not expose failed/non-AC attempts publicly, so LeetCode problems show `Not tried` or `Solved` (whereas Codeforces also shows `Attempted`).
3. **LeetCode Public GraphQL Fragility**: External rate limits or schema shifts gracefully fall back to `"LeetCode data unavailable"` using cached stats.
4. **Destructive Schema Changes**: `schema_sync.py` automatically handles additive changes (new tables, new columns, new indexes); destructive changes like renaming/dropping columns or changing column types would require Alembic or explicit migration SQL.
