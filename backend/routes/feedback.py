from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from backend.auth import get_current_user, require_role
from backend.database import get_db
from backend.models import (
    FeedbackCategory,
    FeedbackEntry,
    FeedbackStatus,
    User,
    UserRole,
)
from backend.schemas import FeedbackCreate, FeedbackResponse, FeedbackReview

router = APIRouter(tags=["feedback"])
CurrentUser = Annotated[User, Depends(get_current_user)]
HrUser = Annotated[User, Depends(require_role(UserRole.HR))]
DatabaseSession = Annotated[Session, Depends(get_db)]


def _feedback_response(
    entry: FeedbackEntry,
    user: User,
    reviewer: User | None = None,
) -> FeedbackResponse:
    return FeedbackResponse(
        id=entry.id,
        user_id=entry.user_id,
        user_name=user.name,
        user_role=UserRole(user.role),
        category=FeedbackCategory(entry.category),
        rating=entry.rating,
        subject=entry.subject,
        description=entry.description,
        status=FeedbackStatus(entry.status),
        hr_response=entry.hr_response,
        reviewed_by=entry.reviewed_by,
        reviewer_name=reviewer.name if reviewer else None,
        created_at=entry.created_at,
        updated_at=entry.updated_at,
    )


@router.post(
    "/feedback",
    response_model=FeedbackResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_feedback(
    payload: FeedbackCreate,
    user: CurrentUser,
    db: DatabaseSession,
) -> FeedbackResponse:
    entry = FeedbackEntry(
        user_id=user.id,
        category=payload.category.value,
        rating=payload.rating,
        subject=payload.subject,
        description=payload.description,
        status=FeedbackStatus.SUBMITTED.value,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return _feedback_response(entry, user)


@router.get("/feedback/my", response_model=list[FeedbackResponse])
def get_my_feedback(
    user: CurrentUser,
    db: DatabaseSession,
) -> list[FeedbackResponse]:
    reviewer = aliased(User)
    rows = db.execute(
        select(FeedbackEntry, reviewer)
        .outerjoin(reviewer, FeedbackEntry.reviewed_by == reviewer.id)
        .where(FeedbackEntry.user_id == user.id)
        .order_by(FeedbackEntry.created_at.desc(), FeedbackEntry.id.desc())
    ).all()
    return [_feedback_response(entry, user, reviewed_by) for entry, reviewed_by in rows]


@router.get("/hr/feedback", response_model=list[FeedbackResponse])
def list_feedback(
    _user: HrUser,
    db: DatabaseSession,
    category: FeedbackCategory | None = None,
    rating: int | None = Query(default=None, ge=1, le=5),
    user_role: UserRole | None = None,
    feedback_status: FeedbackStatus | None = Query(default=None, alias="status"),
) -> list[FeedbackResponse]:
    reviewer = aliased(User)
    statement = (
        select(FeedbackEntry, User, reviewer)
        .join(User, FeedbackEntry.user_id == User.id)
        .outerjoin(reviewer, FeedbackEntry.reviewed_by == reviewer.id)
        .order_by(FeedbackEntry.created_at.desc(), FeedbackEntry.id.desc())
    )
    if category is not None:
        statement = statement.where(FeedbackEntry.category == category.value)
    if rating is not None:
        statement = statement.where(FeedbackEntry.rating == rating)
    if user_role is not None:
        statement = statement.where(User.role == user_role.value)
    if feedback_status is not None:
        statement = statement.where(FeedbackEntry.status == feedback_status.value)
    rows = db.execute(statement).all()
    return [
        _feedback_response(entry, author, reviewed_by)
        for entry, author, reviewed_by in rows
    ]


@router.patch("/hr/feedback/{feedback_id}", response_model=FeedbackResponse)
def review_feedback(
    feedback_id: int,
    payload: FeedbackReview,
    user: HrUser,
    db: DatabaseSession,
) -> FeedbackResponse:
    entry = db.get(FeedbackEntry, feedback_id)
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Feedback was not found.",
        )
    if payload.status is not None:
        entry.status = payload.status.value
    if payload.hr_response is not None:
        entry.hr_response = payload.hr_response
    entry.reviewed_by = user.id
    entry.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(entry)
    author = db.get(User, entry.user_id)
    if author is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Feedback author could not be loaded.",
        )
    return _feedback_response(entry, author, user)
