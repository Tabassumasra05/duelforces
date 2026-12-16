"""Admin routes: list users, ban/unban accounts, view/resolve user reports, cancel duels."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_admin, is_admin_user
from app.models import Duel, Room, User, UserReport
from app.schemas import AdminUserOut, ReportOut

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/users", response_model=list[AdminUserOut])
def list_users(
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> list[AdminUserOut]:
    """List all registered accounts for admin moderation."""
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [
        AdminUserOut(
            id=u.id,
            email=u.email,
            username=u.username,
            full_name=u.full_name,
            institute=u.institute,
            country=u.country,
            bio=u.bio,
            is_verified=u.is_verified,
            is_banned=u.is_banned,
            is_admin=is_admin_user(u),
            has_avatar=u.avatar_bytes is not None,
            last_seen_at=u.last_seen_at,
            created_at=u.created_at,
        )
        for u in users
    ]


@router.post("/users/{user_id}/ban")
def toggle_ban_user(
    user_id: int,
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Ban or unban a student account."""
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if target.id == admin.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot ban yourself.")

    target.is_banned = not target.is_banned
    db.commit()
    state = "banned" if target.is_banned else "unbanned"
    return {"message": f"User @{target.username} has been {state}.", "is_banned": target.is_banned}


@router.get("/reports", response_model=list[ReportOut])
def list_reports(
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> list[ReportOut]:
    """List all user-submitted reports newest first."""
    reports = db.query(UserReport).order_by(UserReport.created_at.desc()).all()
    return [
        ReportOut(
            id=r.id,
            reporter_username=r.reporter.username,
            reported_username=r.reported_user.username,
            reason=r.reason,
            status=r.status,
            created_at=r.created_at,
        )
        for r in reports
    ]


@router.post("/reports/{report_id}/status")
def update_report_status(
    report_id: int,
    status_value: str,
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Mark a report as open, reviewed, or dismissed."""
    if status_value not in {"open", "reviewed", "dismissed"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid report status.")
    report = db.query(UserReport).filter(UserReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")
    report.status = status_value
    db.commit()
    return {"message": "Report status updated.", "status": report.status}


@router.post("/duels/{duel_id}/cancel")
def admin_cancel_duel(
    duel_id: int,
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Cancel an active, ready_check, or pending duel without rating changes."""
    duel = db.query(Duel).filter(Duel.id == duel_id).first()
    if not duel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Duel {duel_id} not found.")
    if duel.status in ("completed", "cancelled", "declined", "expired"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Duel is already {duel.status}.")
    duel.status = "cancelled"
    duel.cancel_reason = "Cancelled by administrator"
    db.commit()
    return {"message": f"Duel #{duel_id} has been cancelled."}


@router.post("/rooms/{code}/cancel")
def admin_cancel_room(
    code: str,
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Cancel an active or waiting Room without rating changes."""
    room = db.query(Room).filter(Room.code == code.strip().upper()).first()
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Room {code} not found.")
    if room.status in ("FINISHED", "CANCELLED"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Room is already {room.status}.")
    room.status = "CANCELLED"
    room.cancel_reason = "Cancelled by administrator"
    db.commit()
    return {"message": f"Room {room.code} has been cancelled."}
