"""FastAPI application entry point: CORS setup, DB table initialization, and API routers."""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

import app.models  # noqa: F401  # Register all ORM models before schema sync runs.
from app.config import Settings, settings
from app.database import SessionLocal, engine
from app.routers import admin, auth, codeforces, duels, leaderboards, leetcode, matchmaking, mock_dev, notifications, rooms, users
from app.schema_sync import ensure_schema_synced
from app.services import live_sync_service


def create_app(app_settings: Settings = settings, init_db: bool = True) -> FastAPI:
    """Build and configure the FastAPI app (parameterized so tests can verify production mode)."""
    if init_db:
        # Sync missing tables, columns, and indexes automatically on startup without dropping data.
        ensure_schema_synced(engine)

    application = FastAPI(
        title="DuelForces API",
        description="1v1 coding duels on Codeforces & LeetCode problems",
        version="0.1.0",
    )

    # Allow only the configured frontend origin and allow httpOnly cookies via allow_credentials=True.
    application.add_middleware(
        CORSMiddleware,
        allow_origins=[app_settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def hourly_cleanup_middleware(request: Request, call_next):
        response = await call_next(request)
        if init_db and request.url.path.startswith("/api/") and request.url.path != "/api/health":
            db = SessionLocal()
            try:
                live_sync_service.maybe_run_hourly_cleanup(db)
            except Exception:
                # Never fail a user request if cleanup encounters a transient DB lock.
                pass
            finally:
                db.close()
        return response

    application.include_router(auth.router)
    application.include_router(users.router)
    application.include_router(admin.router)
    application.include_router(codeforces.router)
    application.include_router(leetcode.router)
    application.include_router(duels.router)
    application.include_router(rooms.router)
    application.include_router(matchmaking.router)
    application.include_router(notifications.router)
    application.include_router(leaderboards.router)

    # Only expose /api/dev/mock routes outside production.
    if not app_settings.is_production:
        application.include_router(mock_dev.router)

    @application.get("/api/health")
    def health_check() -> dict:
        """Health check endpoint used by Render and frontend cold-start detection."""
        return {
            "status": "ok",
            "environment": app_settings.environment,
            "mock_mode": app_settings.mock_mode,
        }

    return application


app = create_app()
