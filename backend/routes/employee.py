from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.auth import require_role
from backend.database import get_db
from backend.models import (
    LeaveBalance,
    LeaveRequest,
    LeaveStatus,
    LeaveType,
    ManagerBackupAssignment,
    User,
    UserRole,
)
from backend.schemas import (
    EmployeeProfileResponse,
    LeaveBalanceItem,
    LeaveBalanceResponse,
    LeaveRequestCreate,
    LeaveRequestResponse,
    LeaveTypeResponse,
    UserResponse,
)
from backend.services.leave_service import active_delegation, submit_leave_request
from backend.services.policy_service import business_today

router = APIRouter(tags=["employee"])
EmployeeUser = Annotated[User, Depends(require_role(UserRole.EMPLOYEE))]
DatabaseSession = Annotated[Session, Depends(get_db)]


@router.get("/leave-types", response_model=list[LeaveTypeResponse])
def list_leave_types(
    _user: EmployeeUser,
    db: DatabaseSession,
) -> list[LeaveType]:
    return list(
        db.scalars(
            select(LeaveType)
            .where(LeaveType.active.is_(True))
            .order_by(LeaveType.name)
        ).all()
    )


@router.get("/leave-types/{leave_type_id}/policy", response_model=LeaveTypeResponse)
def get_leave_policy(
    leave_type_id: int,
    _user: EmployeeUser,
    db: DatabaseSession,
) -> LeaveType:
    policy = db.get(LeaveType, leave_type_id)
    if policy is None or not policy.active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="This leave policy is not available.",
        )
    return policy


@router.get("/leave-balance", response_model=LeaveBalanceResponse)
def get_leave_balance(user: EmployeeUser, db: DatabaseSession) -> LeaveBalanceResponse:
    today = business_today()
    year_start = date(today.year, 1, 1)
    next_year_end = date(today.year + 1, 12, 31)
    active_pool_keys = db.scalars(
        select(LeaveType.balance_pool_key).where(
            LeaveType.active.is_(True),
            LeaveType.balance_deduction.is_(True),
            LeaveType.balance_pool_key.is_not(None),
        )
    ).all()
    balances = db.scalars(
        select(LeaveBalance)
        .where(
            LeaveBalance.user_id == user.id,
            LeaveBalance.period_end >= year_start,
            LeaveBalance.period_start <= next_year_end,
            LeaveBalance.pool_key.in_(active_pool_keys),
        )
        .order_by(LeaveBalance.period_start, LeaveBalance.pool_key)
    ).all()
    current_period = [
        balance
        for balance in balances
        if balance.period_start <= today <= balance.period_end
    ]
    return LeaveBalanceResponse(
        total_leaves=sum(balance.total_leaves for balance in current_period),
        used_leaves=sum(balance.used_leaves for balance in current_period),
        available_leaves=sum(
            balance.total_leaves - balance.used_leaves for balance in current_period
        ),
        balances=[
            LeaveBalanceItem(
                pool_key=balance.pool_key,
                period_start=balance.period_start,
                period_end=balance.period_end,
                total_leaves=balance.total_leaves,
                used_leaves=balance.used_leaves,
                available_leaves=balance.total_leaves - balance.used_leaves,
            )
            for balance in balances
        ],
    )


@router.get("/employee/profile", response_model=EmployeeProfileResponse)
def get_employee_profile(
    user: EmployeeUser,
    db: DatabaseSession,
) -> EmployeeProfileResponse:
    manager = db.get(User, user.manager_id) if user.manager_id else None
    delegation = (
        active_delegation(db, user.manager_id)
        if user.manager_id is not None
        else None
    )
    backup_manager = (
        db.get(User, delegation.backup_manager_id)
        if delegation is not None
        else None
    )
    return EmployeeProfileResponse(
        user=UserResponse.model_validate(user),
        manager_name=manager.name if manager is not None else None,
        backup_manager_name=backup_manager.name if backup_manager is not None else None,
        active_delegation_end=delegation.end_date if delegation is not None else None,
    )


@router.post(
    "/leaves",
    response_model=LeaveRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_leave_request(
    payload: LeaveRequestCreate,
    user: EmployeeUser,
    db: DatabaseSession,
) -> LeaveRequest:
    return submit_leave_request(db, user, payload, submission_source="MANUAL")


@router.get("/leaves/my", response_model=list[LeaveRequestResponse])
def list_my_leave_requests(
    user: EmployeeUser,
    db: DatabaseSession,
) -> list[LeaveRequest]:
    requests = db.scalars(
        select(LeaveRequest)
        .options(joinedload(LeaveRequest.leave_type), joinedload(LeaveRequest.employee))
        .where(LeaveRequest.user_id == user.id)
        .order_by(LeaveRequest.created_at.desc(), LeaveRequest.id.desc())
    ).all()
    return list(requests)


@router.get("/leaves/my/{request_id}", response_model=LeaveRequestResponse)
def get_my_leave_request(
    request_id: int,
    user: EmployeeUser,
    db: DatabaseSession,
) -> LeaveRequest:
    leave_request = db.scalar(
        select(LeaveRequest)
        .options(joinedload(LeaveRequest.leave_type), joinedload(LeaveRequest.employee))
        .where(LeaveRequest.id == request_id)
    )
    if leave_request is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Leave request was not found.",
        )
    if leave_request.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You may only view your own leave requests.",
        )
    return leave_request
