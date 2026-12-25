from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.auth import get_current_user
from backend.database import get_db
from backend.models import LeaveRequest, LeaveStatus, LeaveType, User, UserRole
from backend.schemas import CalendarLeaveTypeOption, LeaveCalendarResponse
from backend.services.decision_service import manager_request_query

router = APIRouter(tags=["leave calendar"])
CurrentUser = Annotated[User, Depends(get_current_user)]
DatabaseSession = Annotated[Session, Depends(get_db)]


@router.get(
    "/leaves/calendar/leave-types",
    response_model=list[CalendarLeaveTypeOption],
)
def get_calendar_leave_types(
    user: CurrentUser,
    db: DatabaseSession,
) -> list[CalendarLeaveTypeOption]:
    if user.role not in {
        UserRole.EMPLOYEE.value,
        UserRole.MANAGER.value,
        UserRole.HR.value,
    }:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account cannot access leave calendars.",
        )
    leave_types = db.scalars(
        select(LeaveType)
        .where(LeaveType.active.is_(True))
        .order_by(LeaveType.name)
    ).all()
    return [
        CalendarLeaveTypeOption(id=leave_type.id, name=leave_type.name)
        for leave_type in leave_types
    ]


@router.get("/leaves/calendar", response_model=list[LeaveCalendarResponse])
def get_leave_calendar(
    user: CurrentUser,
    db: DatabaseSession,
    start_date: date,
    end_date: date,
    employee_id: int | None = Query(default=None, gt=0),
    manager_id: int | None = Query(default=None, gt=0),
    leave_type_id: int | None = Query(default=None, gt=0),
    request_status: LeaveStatus | None = Query(default=None, alias="status"),
    include_rejected: bool = False,
) -> list[LeaveCalendarResponse]:
    if end_date < start_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="End date must be on or after the start date.",
        )
    if (end_date - start_date).days > 366:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Calendar date range cannot exceed 367 days.",
        )
    if user.role != UserRole.HR.value and (employee_id is not None or manager_id is not None):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only HR may filter calendar events by employee or manager.",
        )

    if user.role == UserRole.EMPLOYEE.value:
        statement = (
            select(LeaveRequest)
            .where(LeaveRequest.user_id == user.id)
            .options(
                joinedload(LeaveRequest.employee),
                joinedload(LeaveRequest.leave_type),
                joinedload(LeaveRequest.manager_decider),
                joinedload(LeaveRequest.hr_reviewer),
            )
        )
    elif user.role == UserRole.MANAGER.value:
        statement = manager_request_query(db, user).options(
            joinedload(LeaveRequest.manager_decider),
            joinedload(LeaveRequest.hr_reviewer),
        )
    elif user.role == UserRole.HR.value:
        statement = (
            select(LeaveRequest)
            .join(LeaveRequest.employee)
            .options(
                joinedload(LeaveRequest.employee),
                joinedload(LeaveRequest.leave_type),
                joinedload(LeaveRequest.manager_decider),
                joinedload(LeaveRequest.hr_reviewer),
            )
        )
        if employee_id is not None:
            statement = statement.where(LeaveRequest.user_id == employee_id)
        if manager_id is not None:
            statement = statement.where(
                (LeaveRequest.original_manager_id == manager_id)
                | (LeaveRequest.assigned_manager_id == manager_id)
            )
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account cannot access leave calendars.",
        )

    statement = statement.where(
        LeaveRequest.start_date <= end_date,
        LeaveRequest.end_date >= start_date,
    )
    if leave_type_id is not None:
        statement = statement.where(LeaveRequest.leave_type_id == leave_type_id)
    if request_status is not None:
        statement = statement.where(LeaveRequest.status == request_status.value)
    elif not include_rejected:
        statement = statement.where(
            LeaveRequest.status.in_(
                [LeaveStatus.PENDING.value, LeaveStatus.MANAGER_APPROVED.value]
            )
        )

    requests = db.scalars(
        statement.order_by(LeaveRequest.start_date, LeaveRequest.id)
    ).unique().all()
    return [
        LeaveCalendarResponse(
            id=request.id,
            employee_id=request.user_id,
            employee_name=request.employee.name
            if user.role != UserRole.EMPLOYEE.value
            else None,
            leave_type_id=request.leave_type_id,
            leave_type=request.leave_type.name,
            start_date=request.start_date,
            end_date=request.end_date,
            total_days=request.total_days,
            status=request.status,
            manager_decided_at=request.manager_decided_at,
            manager_decider_name=request.manager_decider.name
            if request.manager_decider
            else None,
            manager_rejection_reason=request.manager_rejection_reason,
            hr_reviewed_at=request.hr_reviewed_at,
            hr_reviewer_name=request.hr_reviewer.name if request.hr_reviewer else None,
            hr_rejection_reason=request.hr_rejection_reason,
        )
        for request in requests
    ]
