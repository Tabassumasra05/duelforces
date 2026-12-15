"""Notification routes: list recent notifications, unread count for navbar polling, and mark read."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_active_user
from app.models import Notification, User

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


def create_notification(
    db: Session,
    user_id: int,
    kind: str,
    title: str,
    body: str,
    link: str | None = None,
) -> Notification:
    """Create an in-app notification row (caller commits or flushes)."""
    notif = Notification(
        user_id=user_id,
        kind=kind,
        title=title[:160],
        body=body[:400],
        link=link,
    )
    db.add(notif)
    return notif


@router.get("")
def list_notifications(
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Return unread count and the latest 40 notifications for the logged-in user."""
    unread_count = (
        db.query(Notification)
        .filter(Notification.user_id == user.id, Notification.is_read == False)  # noqa: E712
        .count()
    )
    items = (
        db.query(Notification)
        .filter(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(40)
        .all()
    )
    return {
        "unread_count": unread_count,
        "items": [
            {
                "id": n.id,
                "kind": n.kind,
                "title": n.title,
                "body": n.body,
                "link": n.link,
                "is_read": n.is_read,
                "created_at": n.created_at,
            }
            for n in items
        ],
    }


@router.post("/read-all")
def mark_all_read(
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Mark all notifications for the current user as read."""
    db.query(Notification).filter(
        Notification.user_id == user.id,
        Notification.is_read == False,  # noqa: E712
    ).update({"is_read": True}, synchronize_session=False)
    db.commit()
    return {"message": "All notifications marked as read."}


@router.post("/{notif_id}/read")
def mark_one_read(
    notif_id: int,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Mark a single notification as read."""
    n = db.query(Notification).filter(Notification.id == notif_id, Notification.user_id == user.id).first()
    if not n:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    n.is_read = True
    db.commit()
    return {"message": "Marked as read."}
