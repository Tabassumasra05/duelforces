"""FastAPI application entry point: CORS setup, DB table initialization, and API routers."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import Base, engine
from app.routers import admin, auth, codeforces, duels, leaderboards, leetcode, matchmaking, mock_dev, notifications, rooms, users

# Create database tables automatically on startup (safe for local SQLite & fresh Postgres).
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="DuelForces API",
    description="1v1 coding duels on Codeforces & LeetCode problems",
    version="0.1.0",
)

# Allow only the configured frontend origin and allow httpOnly cookies via allow_credentials=True.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(admin.router)
app.include_router(codeforces.router)
app.include_router(leetcode.router)
app.include_router(duels.router)
app.include_router(rooms.router)
app.include_router(matchmaking.router)
app.include_router(notifications.router)
app.include_router(leaderboards.router)
app.include_router(mock_dev.router)


@app.get("/api/health")
def health_check() -> dict:
    """Health check endpoint used by hosting platforms and frontend cold-start detection."""
    return {"status": "ok", "mock_mode": settings.mock_mode}
