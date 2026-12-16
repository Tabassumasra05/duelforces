# Deploying DuelForces (Vercel + Render + Neon)

DuelForces runs cleanly on free tiers: **Neon** (PostgreSQL), **Render** (FastAPI backend), and **Vercel** (React frontend).

Because [frontend/vercel.json](frontend/vercel.json) rewrites `/api/(.*)` directly to your Render backend, cookies (`httpOnly`, `SameSite=Lax`, `Secure`) stay first-party on your Vercel domain and work across browsers without cross-site cookie issues.

---

## Quick Deployment Steps

1. **Neon (Database)**
   - Create a free Neon Postgres project and copy its connection string (`postgresql://...?sslmode=require`).
   - Do not modify the format: the backend converts `postgresql://` to `postgresql+psycopg://` automatically and creates all tables on startup.

2. **Render (Backend)**
   - Create a new **Blueprint** or **Web Service** from this repository; [render.yaml](render.yaml) configures `rootDir: backend`, `pip install -r requirements.txt`, `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, and `/api/health`.
   - Set all required environment variables listed below, then copy your Render service URL (e.g. `https://duelforces-api.onrender.com`).

3. **Vercel (Frontend)**
   - In [frontend/vercel.json](frontend/vercel.json), replace `RENDER_BACKEND_URL` with your Render service hostname (for example `https://duelforces-api.onrender.com/api/$1`) and push.
   - Import the repo in Vercel with **Root Directory** set to `frontend` (Framework: **Vite**, Build Command: `npm run build`, Output Directory: `dist`).

---

## Environment Variables

| Variable | Required | Purpose | Example Value |
| --- | --- | --- | --- |
| `ENVIRONMENT` | Yes (prod) | Set to `production` on Render. Forces `MOCK_MODE=false`, forces `COOKIE_SECURE=true`, removes `/api/dev/mock` routes, and enforces `JWT_SECRET` + `FRONTEND_ORIGIN`. | `production` |
| `DATABASE_URL` | Yes | Database connection URL. Paste Neon's `postgresql://...?sslmode=require` directly; defaults to `sqlite:///./duelforces.db` locally. | `postgresql://user:pass@ep-xyz.neon.tech/neondb?sslmode=require` |
| `JWT_SECRET` | Yes | Secret key (32+ chars) used to sign `df_access_token` JWT cookies. App refuses to start if missing or shorter than 32 chars. | Generate with `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `FRONTEND_ORIGIN` | Yes (prod) | Exact HTTPS URL of your Vercel frontend (no trailing slash). Used for CORS and to build password reset links. Required when `ENVIRONMENT=production`. | `https://duelforces.vercel.app` |
| `COOKIE_SECURE` | Yes (prod) | Sends auth cookies only over HTTPS. Automatically forced to `true` when `ENVIRONMENT=production`. | `true` |
| `ADMIN_EMAILS` | Optional | Comma-separated email addresses granted `/admin` access. | `you@example.com` |
| `SMTP_HOST` | Optional | SMTP server hostname for sending password reset emails. If blank, reset links print in backend logs. | `smtp.gmail.com` |
| `SMTP_PORT` | Optional | SMTP server port (STARTTLS). | `587` |
| `SMTP_USER` | Optional | SMTP login username. | `your-email@gmail.com` |
| `SMTP_PASSWORD` | Optional | SMTP password or app password. | `xxxx-xxxx-xxxx-xxxx` |
| `SMTP_FROM` | Optional | Sender display name and address for reset emails. | `DuelForces <noreply@yourdomain.com>` |
| `MOCK_MODE` | Local only | Enables simulated Codeforces/LeetCode data and `/dev/mock`. Automatically disabled when `ENVIRONMENT=production`. | `false` |
