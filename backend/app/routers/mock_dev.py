"""Dev-only mock simulator endpoints (active ONLY when MOCK_MODE=true)."""

from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db, utcnow
from app.dependencies import get_current_active_user
from app.models import Duel, MatchmakingQueue, MockEvent, Room, User
from app.services import duel_engine, room_engine

router = APIRouter(prefix="/api/dev/mock", tags=["mock-dev"])


def _require_mock_mode() -> None:
    if not settings.mock_mode:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mock mode is disabled.")


class SimulateSubmissionRequest(BaseModel):
    platform: str  # codeforces or leetcode
    handle: str
    problem_key: str  # "1990:B" or "two-sum"
    verdict: str = "OK"  # OK or COMPILATION_ERROR


class SimulateLcBioTokenRequest(BaseModel):
    username: str
    token: str


@router.get("/state")
def get_mock_state(
    _: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """List active Rooms (Quick Match, Duel, Battle), legacy Duels, and Matchmaking queue."""
    _require_mock_mode()
    rooms = (
        db.query(Room)
        .filter(Room.status.in_(["WAITING", "READY_CHECK", "LIVE", "FINALIZING"]))
        .order_by(Room.id.desc())
        .limit(20)
        .all()
    )
    duels = (
        db.query(Duel)
        .filter(Duel.status.in_(["ready_check", "active", "finalizing"]))
        .order_by(Duel.id.desc())
        .limit(10)
        .all()
    )
    queue = db.query(MatchmakingQueue).all()
    events = db.query(MockEvent).order_by(MockEvent.id.desc()).limit(20).all()

    return {
        "rooms": [
            {
                "id": r.id,
                "code": r.code,
                "mode": r.mode,
                "status": r.status,
                "platform": r.platform,
                "players": [
                    {
                        "username": p.user.username,
                        "cf_handle": p.user.cf_handle,
                        "lc_username": p.user.lc_username,
                        "gave_up": p.gave_up,
                    }
                    for p in r.players
                ],
                "problems": [
                    {
                        "id": prob.id,
                        "platform": prob.platform,
                        "problem_key": prob.problem_key,
                        "title": prob.title,
                    }
                    for prob in r.problems
                ],
            }
            for r in rooms
        ],
        "duels": [
            {
                "id": d.id,
                "status": d.status,
                "platform": d.platform,
                "challenger": {
                    "username": d.challenger.username,
                    "cf_handle": d.challenger.cf_handle,
                    "lc_username": d.challenger.lc_username,
                },
                "opponent": {
                    "username": d.opponent.username,
                    "cf_handle": d.opponent.cf_handle,
                    "lc_username": d.opponent.lc_username,
                }
                if d.opponent
                else None,
                "problems": [
                    {
                        "id": p.id,
                        "platform": p.platform,
                        "problem_key": p.problem_key,
                        "title": p.title,
                    }
                    for p in d.problems
                ],
            }
            for d in duels
        ],
        "queue": [
            {"user_id": q.user_id, "platform": q.platform, "duel_rating": q.duel_rating}
            for q in queue
        ],
        "recent_events": [
            {
                "id": e.id,
                "platform": e.platform,
                "handle": e.handle,
                "event_type": e.event_type,
                "problem_key": e.problem_key,
                "verdict": e.verdict,
                "payload_text": e.payload_text,
                "event_ts": e.event_ts,
            }
            for e in events
        ],
    }


@router.post("/simulate-submission")
def simulate_submission(
    payload: SimulateSubmissionRequest,
    _: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Simulate 'player X submitted problem Y right now' and update active Rooms & Duels."""
    _require_mock_mode()
    if payload.platform not in ("codeforces", "leetcode"):
        raise HTTPException(status_code=400, detail="Platform must be 'codeforces' or 'leetcode'.")

    now_ts = int(utcnow().replace(tzinfo=timezone.utc).timestamp())
    ev = MockEvent(
        platform=payload.platform,
        handle=payload.handle.strip(),
        event_type="submission",
        problem_key=payload.problem_key.strip(),
        verdict=payload.verdict.strip().upper(),
        event_ts=now_ts,
    )
    db.add(ev)
    db.query(Duel).filter(Duel.status.in_(["active", "finalizing"])).update({"last_checked_at": None}, synchronize_session=False)
    db.query(Room).filter(Room.status.in_(["LIVE", "FINALIZING"])).update({"last_checked_at": None}, synchronize_session=False)
    db.commit()

    for d in db.query(Duel).filter(Duel.status.in_(["active", "finalizing"])).all():
        duel_engine.check_duel_progress(db, d, force=True)
    for r in db.query(Room).filter(Room.status.in_(["LIVE", "FINALIZING"])).all():
        room_engine.check_room_progress(db, r, force=True)

    return {"message": f"Simulated {ev.verdict} for {ev.handle} on {ev.problem_key}."}


@router.post("/simulate-lc-bio")
def simulate_lc_bio_token(
    payload: SimulateLcBioTokenRequest,
    _: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Simulate placing a verification token into a LeetCode user's Summary/About."""
    _require_mock_mode()
    now_ts = int(utcnow().replace(tzinfo=timezone.utc).timestamp())
    db.add(
        MockEvent(
            platform="leetcode",
            handle=payload.username.strip(),
            event_type="bio_token",
            payload_text=payload.token.strip(),
            event_ts=now_ts,
        )
    )
    db.commit()
    return {"message": f"Added token '{payload.token}' to mock LeetCode bio for {payload.username}."}
