from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from backend.auth import get_current_user
from backend.database import get_db
from backend.models import InAppNotification, User
from backend.schemas import NotificationResponse

router = APIRouter(tags=["notifications"])
AuthenticatedUser = Annotated[User, Depends(get_current_user)]
DatabaseSession = Annotated[Session, Depends(get_db)]


@router.get("/notifications", response_model=list[NotificationResponse])
def list_notifications(
    user: AuthenticatedUser,
    db: DatabaseSession,
) -> list[InAppNotification]:
    return list(
        db.scalars(
            select(InAppNotification)
            .where(InAppNotification.recipient_id == user.id)
            .order_by(InAppNotification.created_at.desc(), InAppNotification.id.desc())
            .limit(100)
        ).all()
    )


@router.put("/notifications/{notification_id}/read", response_model=NotificationResponse)
def mark_notification_read(
    notification_id: int,
    user: AuthenticatedUser,
    db: DatabaseSession,
) -> InAppNotification:
    notification = db.get(InAppNotification, notification_id)
    if notification is None or notification.recipient_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification was not found.",
        )
    if notification.read_at is None:
        notification.read_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(notification)
    return notification


@router.put("/notifications/read-all")
def mark_all_notifications_read(
    user: AuthenticatedUser,
    db: DatabaseSession,
) -> dict[str, int]:
    result = db.execute(
        update(InAppNotification)
        .where(
            InAppNotification.recipient_id == user.id,
            InAppNotification.read_at.is_(None),
        )
        .values(read_at=datetime.now(timezone.utc))
    )
    db.commit()
    return {"updated_count": result.rowcount or 0}
