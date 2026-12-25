from sqlalchemy.orm import Session

from backend.models import InAppNotification


def notify(
    db: Session,
    recipient_id: int,
    event_type: str,
    message: str,
    leave_request_id: int | None = None,
) -> None:
    db.add(
        InAppNotification(
            recipient_id=recipient_id,
            leave_request_id=leave_request_id,
            event_type=event_type,
            message=message,
        )
    )
