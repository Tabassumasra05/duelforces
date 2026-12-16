"""Quick Match matchmaking routes: join queue (with platform + 1/2/3 problem count), 3s poll, cancel."""

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_active_user
from app.models import User
from app.services import matchmaking_service
from app.services.room_engine import RoomEngineError

router = APIRouter(prefix="/api/matchmaking", tags=["matchmaking"])


class JoinQueueRequest(BaseModel):
    platform: str = "codeforces"
    problem_count: int = 1


@router.post("/join")
def join_matchmaking(
    payload: JoinQueueRequest,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Enter the Quick Match queue for a platform & problem count and attempt immediate pairing."""
    try:
        return matchmaking_service.join_or_poll_queue(
            db,
            user,
            platform=payload.platform,
            problem_count=payload.problem_count,
            create_if_missing=True,
        )
    except RoomEngineError as exc:
        body = {"detail": str(exc)}
        if exc.missing_platform:
            body["missing_platform"] = exc.missing_platform
        return JSONResponse(status_code=400, content=body)


@router.post("/poll")
def poll_matchmaking(
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Heartbeat + match search (frontend polls every 3s)."""
    try:
        return matchmaking_service.join_or_poll_queue(db, user, create_if_missing=False)
    except RoomEngineError as exc:
        return JSONResponse(status_code=400, content={"detail": str(exc)})


@router.post("/cancel")
def cancel_matchmaking(
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Leave the Quick Match queue."""
    matchmaking_service.cancel_queue(db, user)
    return {"message": "Left matchmaking queue."}
