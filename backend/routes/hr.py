from datetime import date, datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from backend.auth import require_role
from backend.database import get_db
from backend.models import (
    EmployeePolicyEligibility,
    HolidayDate,
    LeaveBalance,
    LeaveDecisionHistory,
    LeaveEventEntitlement,
    LeaveRequest,
    LeaveStatus,
    LeaveType,
    ManagerBackupAssignment,
    ManagerDelegation,
    SessionRevocationAudit,
    User,
    UserRole,
    UserSession,
)
from backend.schemas import (
    BackupAssignmentRequest,
    BackupAssignmentResponse,
    BalanceDetailResponse,
    BalanceAssignmentRequest,
    DecisionRequest,
    DelegationCreateRequest,
    DelegationResponse,
    EligibilityAssignmentRequest,
    EmployeeAdminResponse,
    EmployeeManagerMappingRequest,
    EventEntitlementRequest,
    HolidayCreateRequest,
    HrDashboardResponse,
    LeaveRequestResponse,
    LeaveTypeCreate,
    LeaveTypeResponse,
    ManagerAssignmentRequest,
    SessionRevocationRequest,
)
from backend.services.decision_service import reject_as_hr
from backend.services.notification_service import notify
from backend.services.policy_service import business_today

router = APIRouter(tags=["human resources"])
HrUser = Annotated[User, Depends(require_role(UserRole.HR))]
DatabaseSession = Annotated[Session, Depends(get_db)]


@router.get("/hr/dashboard", response_model=HrDashboardResponse)
def get_hr_dashboard(user: HrUser, db: DatabaseSession) -> HrDashboardResponse:
    counts = dict(
        db.execute(
            select(LeaveRequest.status, func.count(LeaveRequest.id)).group_by(
                LeaveRequest.status
            )
        ).all()
    )
    return HrDashboardResponse(
        total_employees=db.scalar(
            select(func.count(User.id)).where(User.role == UserRole.EMPLOYEE.value)
        )
        or 0,
        total_managers=db.scalar(
            select(func.count(User.id)).where(User.role == UserRole.MANAGER.value)
        )
        or 0,
        total_requests=sum(counts.values()),
        pending_requests=counts.get(LeaveStatus.PENDING.value, 0),
        manager_approved_requests=counts.get(LeaveStatus.MANAGER_APPROVED.value, 0),
        manager_rejected_requests=counts.get(LeaveStatus.MANAGER_REJECTED.value, 0),
        hr_rejected_requests=counts.get(LeaveStatus.HR_REJECTED.value, 0),
        requests_requiring_assignment=db.scalar(
            select(func.count(LeaveRequest.id)).where(
                LeaveRequest.requires_manager_assignment.is_(True),
                LeaveRequest.status == LeaveStatus.PENDING.value,
            )
        )
        or 0,
    )


@router.get("/hr/employees", response_model=list[EmployeeAdminResponse])
def list_employees(
    _user: HrUser,
    db: DatabaseSession,
    role: UserRole | None = None,
) -> list[User]:
    statement = select(User).order_by(User.role, User.name)
    if role is not None:
        statement = statement.where(User.role == role.value)
    return list(db.scalars(statement).all())


@router.get("/hr/leaves", response_model=list[LeaveRequestResponse])
def list_organization_leave_requests(
    _user: HrUser,
    db: DatabaseSession,
    employee_id: int | None = Query(default=None, gt=0),
    manager_id: int | None = Query(default=None, gt=0),
    leave_type_id: int | None = Query(default=None, gt=0),
    request_status: LeaveStatus | None = Query(default=None, alias="status"),
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[LeaveRequest]:
    statement = (
        select(LeaveRequest)
        .join(LeaveRequest.employee)
        .options(
            joinedload(LeaveRequest.employee),
            joinedload(LeaveRequest.leave_type),
        )
        .order_by(LeaveRequest.created_at.desc(), LeaveRequest.id.desc())
    )
    if employee_id is not None:
        statement = statement.where(LeaveRequest.user_id == employee_id)
    if manager_id is not None:
        statement = statement.where(
            or_(
                LeaveRequest.original_manager_id == manager_id,
                LeaveRequest.assigned_manager_id == manager_id,
            )
        )
    if leave_type_id is not None:
        statement = statement.where(LeaveRequest.leave_type_id == leave_type_id)
    if request_status is not None:
        statement = statement.where(LeaveRequest.status == request_status.value)
    if start_date is not None:
        statement = statement.where(LeaveRequest.start_date >= start_date)
    if end_date is not None:
        statement = statement.where(LeaveRequest.end_date <= end_date)
    return list(db.scalars(statement).all())


@router.put(
    "/hr/leaves/{request_id}/reject",
    response_model=LeaveRequestResponse,
)
def hr_reject_leave_request(
    request_id: int,
    payload: DecisionRequest,
    user: HrUser,
    db: DatabaseSession,
) -> LeaveRequest:
    if not payload.reason:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A rejection reason is required.",
        )
    return reject_as_hr(db, user, request_id, payload.reason)


@router.get("/hr/leave-policies", response_model=list[LeaveTypeResponse])
def list_policies(_user: HrUser, db: DatabaseSession) -> list[LeaveType]:
    return list(db.scalars(select(LeaveType).order_by(LeaveType.name)).all())


@router.post(
    "/hr/leave-policies",
    response_model=LeaveTypeResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_policy(
    payload: LeaveTypeCreate,
    _user: HrUser,
    db: DatabaseSession,
) -> LeaveType:
    policy = LeaveType(**payload.model_dump())
    db.add(policy)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A leave policy with this name or code already exists.",
        ) from error
    db.refresh(policy)
    return policy


@router.put("/hr/leave-policies/{policy_id}", response_model=LeaveTypeResponse)
def update_policy(
    policy_id: int,
    payload: LeaveTypeCreate,
    _user: HrUser,
    db: DatabaseSession,
) -> LeaveType:
    policy = db.get(LeaveType, policy_id)
    if policy is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Leave policy was not found.",
        )
    for key, value in payload.model_dump().items():
        setattr(policy, key, value)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A leave policy with this name or code already exists.",
        ) from error
    db.refresh(policy)
    return policy


@router.put("/hr/employees/{employee_id}/manager", response_model=EmployeeAdminResponse)
def update_employee_manager(
    employee_id: int,
    payload: EmployeeManagerMappingRequest,
    hr_user: HrUser,
    db: DatabaseSession,
) -> User:
    employee = db.get(User, employee_id)
    if employee is None or employee.role != UserRole.EMPLOYEE.value:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee was not found.",
        )
    manager = (
        db.get(User, payload.manager_id)
        if payload.manager_id is not None
        else None
    )
    if payload.manager_id is not None and (
        manager is None or manager.role != UserRole.MANAGER.value or not manager.is_active
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Select an active user with the Manager role.",
        )
    employee.manager_id = manager.id if manager else None
    db.commit()
    db.refresh(employee)
    return employee


def _would_create_backup_cycle(
    db: Session,
    manager_id: int,
    backup_id: int,
) -> bool:
    assignments = db.scalars(
        select(ManagerBackupAssignment).where(ManagerBackupAssignment.is_active.is_(True))
    ).all()
    graph: dict[int, set[int]] = {}
    for assignment in assignments:
        graph.setdefault(assignment.manager_id, set()).add(assignment.backup_manager_id)
    pending = [backup_id]
    visited: set[int] = set()
    while pending:
        current = pending.pop()
        if current == manager_id:
            return True
        if current in visited:
            continue
        visited.add(current)
        pending.extend(graph.get(current, ()))
    return False


@router.get("/hr/backup-assignments", response_model=list[BackupAssignmentResponse])
def list_backup_assignments(
    _user: HrUser,
    db: DatabaseSession,
) -> list[ManagerBackupAssignment]:
    return list(
        db.scalars(
            select(ManagerBackupAssignment).order_by(
                ManagerBackupAssignment.manager_id,
                ManagerBackupAssignment.id,
            )
        ).all()
    )


@router.post("/hr/backup-assignments", status_code=status.HTTP_201_CREATED)
def assign_backup_manager(
    payload: BackupAssignmentRequest,
    hr_user: HrUser,
    db: DatabaseSession,
) -> dict[str, int | bool]:
    manager = db.get(User, payload.manager_id)
    backup = db.get(User, payload.backup_manager_id)
    if (
        manager is None
        or manager.role != UserRole.MANAGER.value
        or not manager.is_active
        or backup is None
        or backup.role != UserRole.MANAGER.value
        or not backup.is_active
        or manager.id == backup.id
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Both users must be different, active Managers.",
        )
    if _would_create_backup_cycle(db, manager.id, backup.id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This backup assignment would create a circular delegation chain.",
        )
    existing = db.scalar(
        select(ManagerBackupAssignment).where(
            ManagerBackupAssignment.manager_id == manager.id,
            ManagerBackupAssignment.backup_manager_id == backup.id,
        )
    )
    if existing is None:
        existing = ManagerBackupAssignment(
            manager_id=manager.id,
            backup_manager_id=backup.id,
            assigned_by=hr_user.id,
            is_active=True,
        )
        db.add(existing)
    else:
        existing.is_active = True
        existing.assigned_by = hr_user.id
    db.commit()
    notify(
        db,
        manager.id,
        "BACKUP_MANAGER_ASSIGNED",
        f"HR assigned {backup.name} as your backup manager.",
    )
    db.commit()
    return {
        "manager_id": manager.id,
        "backup_manager_id": backup.id,
        "active": True,
    }


@router.delete("/hr/backup-assignments/{assignment_id}")
def remove_backup_manager_assignment(
    assignment_id: int,
    _user: HrUser,
    db: DatabaseSession,
) -> dict[str, bool]:
    assignment = db.get(ManagerBackupAssignment, assignment_id)
    if assignment is None:
        raise HTTPException(status_code=404, detail="Backup assignment was not found.")
    today = business_today()
    active_delegation_id = db.scalar(
        select(ManagerDelegation.id).where(
            ManagerDelegation.manager_id == assignment.manager_id,
            ManagerDelegation.backup_manager_id == assignment.backup_manager_id,
            ManagerDelegation.ended_at.is_(None),
            ManagerDelegation.end_date >= today,
        )
    )
    if active_delegation_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="End the active or scheduled delegation before removing this backup.",
        )
    assignment.is_active = False
    db.commit()
    return {"removed": True}


@router.get("/hr/delegations", response_model=list[DelegationResponse])
def list_delegations(_user: HrUser, db: DatabaseSession) -> list[ManagerDelegation]:
    return list(
        db.scalars(
            select(ManagerDelegation).order_by(
                ManagerDelegation.start_date.desc(),
                ManagerDelegation.id.desc(),
            )
        ).all()
    )


@router.post(
    "/hr/delegations",
    response_model=DelegationResponse,
    status_code=status.HTTP_201_CREATED,
)
def schedule_delegation(
    payload: DelegationCreateRequest,
    hr_user: HrUser,
    db: DatabaseSession,
) -> ManagerDelegation:
    manager = db.get(User, payload.manager_id)
    backup = db.get(User, payload.backup_manager_id)
    if (
        manager is None
        or manager.role != UserRole.MANAGER.value
        or not manager.is_active
        or backup is None
        or backup.role != UserRole.MANAGER.value
        or not backup.is_active
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Both users must be active Managers.",
        )
    assignment = db.scalar(
        select(ManagerBackupAssignment).where(
            ManagerBackupAssignment.manager_id == payload.manager_id,
            ManagerBackupAssignment.backup_manager_id == payload.backup_manager_id,
            ManagerBackupAssignment.is_active.is_(True),
        )
    )
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Assign this backup manager before scheduling delegation.",
        )
    overlapping = db.scalar(
        select(ManagerDelegation.id).where(
            ManagerDelegation.manager_id == payload.manager_id,
            ManagerDelegation.ended_at.is_(None),
            ManagerDelegation.start_date <= payload.end_date,
            ManagerDelegation.end_date >= payload.start_date,
        )
    )
    if overlapping is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another delegation overlaps those dates.",
        )
    delegation = ManagerDelegation(
        manager_id=payload.manager_id,
        backup_manager_id=payload.backup_manager_id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        assigned_by=hr_user.id,
        active=False,
    )
    db.add(delegation)
    db.commit()
    db.refresh(delegation)
    notify(
        db,
        payload.manager_id,
        "DELEGATION_SCHEDULED",
        f"HR scheduled {backup.name} as your backup from {payload.start_date} to {payload.end_date}. Activate it to take effect.",
    )
    db.commit()
    return delegation


@router.put("/hr/leaves/{request_id}/assign-manager", response_model=LeaveRequestResponse)
def assign_alternate_manager(
    request_id: int,
    payload: ManagerAssignmentRequest,
    _hr_user: HrUser,
    db: DatabaseSession,
) -> LeaveRequest:
    leave_request = db.scalar(
        select(LeaveRequest)
        .options(joinedload(LeaveRequest.employee), joinedload(LeaveRequest.leave_type))
        .where(LeaveRequest.id == request_id)
    )
    if leave_request is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Leave request was not found.",
        )
    if leave_request.status != LeaveStatus.PENDING.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only pending requests can be assigned to an alternate manager.",
        )
    manager = db.get(User, payload.manager_id)
    if manager is None or manager.role != UserRole.MANAGER.value or not manager.is_active:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Select an active user with the Manager role.",
        )
    now = datetime.now(timezone.utc)
    leave_request.assigned_manager_id = manager.id
    leave_request.requires_manager_assignment = False
    leave_request.updated_at = now
    db.add(
        LeaveDecisionHistory(
            leave_request_id=leave_request.id,
            previous_status=LeaveStatus.PENDING.value,
            new_status=LeaveStatus.PENDING.value,
            actor_id=_hr_user.id,
            occurred_at=now,
            reason=f"Assigned to alternate manager {manager.id}.",
            source="HR_ASSIGNMENT",
        )
    )
    notify(
        db,
        manager.id,
        "ALTERNATE_MANAGER_ASSIGNED",
        f"HR assigned leave request #{leave_request.id} to you for manager review.",
        leave_request.id,
    )
    db.commit()
    db.refresh(leave_request)
    return leave_request


@router.put(
    "/hr/employees/{employee_id}/leave-balances",
    response_model=BalanceDetailResponse,
)
def assign_employee_leave_balance(
    employee_id: int,
    payload: BalanceAssignmentRequest,
    _hr_user: HrUser,
    db: DatabaseSession,
) -> dict:
    employee = db.get(User, employee_id)
    policy = db.get(LeaveType, payload.leave_type_id)
    if employee is None or employee.role != UserRole.EMPLOYEE.value:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee was not found.",
        )
    if policy is None or not policy.active or not policy.balance_pool_key:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Select an active leave type with a configured balance pool.",
        )
    if payload.period_end < payload.period_start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Balance period end must be on or after its start date.",
        )
    balance = db.scalar(
        select(LeaveBalance).where(
            LeaveBalance.user_id == employee.id,
            LeaveBalance.pool_key == policy.balance_pool_key,
            LeaveBalance.period_start == payload.period_start,
            LeaveBalance.period_end == payload.period_end,
        )
    )
    overlapping_balances = select(LeaveBalance.id).where(
        LeaveBalance.user_id == employee.id,
        LeaveBalance.pool_key == policy.balance_pool_key,
        LeaveBalance.period_start <= payload.period_end,
        LeaveBalance.period_end >= payload.period_start,
    )
    if balance is not None:
        overlapping_balances = overlapping_balances.where(LeaveBalance.id != balance.id)
    if db.scalar(overlapping_balances) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another balance period overlaps the requested dates for this pool.",
        )
    if balance is None:
        balance = LeaveBalance(
            user_id=employee.id,
            pool_key=policy.balance_pool_key,
            period_start=payload.period_start,
            period_end=payload.period_end,
            total_leaves=payload.total_leaves,
            used_leaves=0,
        )
        db.add(balance)
    else:
        if payload.total_leaves < balance.used_leaves:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Entitlement cannot be reduced below leave already used.",
            )
        balance.total_leaves = payload.total_leaves
    db.commit()
    return {
        "total_leaves": balance.total_leaves,
        "used_leaves": balance.used_leaves,
        "available_leaves": balance.total_leaves - balance.used_leaves,
        "pool_key": balance.pool_key,
        "period_start": balance.period_start,
        "period_end": balance.period_end,
    }


@router.post(
    "/hr/employees/{employee_id}/eligibility",
    status_code=status.HTTP_201_CREATED,
)
def assign_employee_eligibility(
    employee_id: int,
    payload: EligibilityAssignmentRequest,
    hr_user: HrUser,
    db: DatabaseSession,
) -> dict[str, bool]:
    employee = db.get(User, employee_id)
    policy = db.get(LeaveType, payload.leave_type_id)
    if employee is None or employee.role != UserRole.EMPLOYEE.value:
        raise HTTPException(status_code=404, detail="Employee was not found.")
    if policy is None or policy.entitlement_type != "ELIGIBILITY":
        raise HTTPException(
            status_code=422,
            detail="Eligibility assignments apply only to eligibility-based leave types.",
        )
    existing = db.scalar(
        select(EmployeePolicyEligibility).where(
            EmployeePolicyEligibility.user_id == employee.id,
            EmployeePolicyEligibility.leave_type_id == policy.id,
        )
    )
    if existing is None:
        existing = EmployeePolicyEligibility(
            user_id=employee.id,
            leave_type_id=policy.id,
            approved_by=hr_user.id,
            effective_from=payload.effective_from,
            effective_until=payload.effective_until,
            active=payload.active,
            notes=payload.notes,
        )
        db.add(existing)
    else:
        existing.approved_by = hr_user.id
        existing.effective_from = payload.effective_from
        existing.effective_until = payload.effective_until
        existing.active = payload.active
        existing.notes = payload.notes
    db.commit()
    return {"eligible": existing.active}


@router.post(
    "/hr/employees/{employee_id}/event-entitlements",
    status_code=status.HTTP_201_CREATED,
)
def assign_event_entitlement(
    employee_id: int,
    payload: EventEntitlementRequest,
    _hr_user: HrUser,
    db: DatabaseSession,
) -> dict[str, int]:
    employee = db.get(User, employee_id)
    policy = db.get(LeaveType, payload.leave_type_id)
    if employee is None or employee.role != UserRole.EMPLOYEE.value:
        raise HTTPException(status_code=404, detail="Employee was not found.")
    if policy is None or policy.entitlement_type != "EVENT":
        raise HTTPException(status_code=422, detail="Select an event-based leave type.")
    entitlement = db.scalar(
        select(LeaveEventEntitlement).where(
            LeaveEventEntitlement.user_id == employee.id,
            LeaveEventEntitlement.leave_type_id == policy.id,
            LeaveEventEntitlement.event_reference == payload.event_reference.strip(),
        )
    )
    if entitlement is None:
        entitlement = LeaveEventEntitlement(
            user_id=employee.id,
            leave_type_id=policy.id,
            event_reference=payload.event_reference.strip(),
            granted_days=payload.granted_days,
            used_days=0,
        )
        db.add(entitlement)
    else:
        if payload.granted_days < entitlement.used_days:
            raise HTTPException(
                status_code=409,
                detail="Event allowance cannot be reduced below leave already used.",
            )
        entitlement.granted_days = payload.granted_days
    db.commit()
    return {"id": entitlement.id, "granted_days": entitlement.granted_days}


@router.get("/hr/decision-history")
def list_decision_history(
    _user: HrUser,
    db: DatabaseSession,
    request_id: int | None = Query(default=None, gt=0),
) -> list[dict]:
    statement = select(LeaveDecisionHistory).order_by(
        LeaveDecisionHistory.occurred_at.desc(),
        LeaveDecisionHistory.id.desc(),
    )
    if request_id is not None:
        statement = statement.where(LeaveDecisionHistory.leave_request_id == request_id)
    history = db.scalars(statement).all()
    return [
        {
            "id": item.id,
            "leave_request_id": item.leave_request_id,
            "previous_status": item.previous_status,
            "new_status": item.new_status,
            "actor_id": item.actor_id,
            "occurred_at": item.occurred_at,
            "reason": item.reason,
            "source": item.source,
        }
        for item in history
    ]


@router.get("/hr/holidays")
def list_holidays(_user: HrUser, db: DatabaseSession) -> list[dict]:
    rows = db.scalars(select(HolidayDate).order_by(HolidayDate.holiday_date)).all()
    return [
        {
            "id": row.id,
            "holiday_date": row.holiday_date,
            "name": row.name,
            "active": row.active,
        }
        for row in rows
    ]


@router.post("/hr/holidays", status_code=status.HTTP_201_CREATED)
def create_holiday(
    payload: HolidayCreateRequest,
    _user: HrUser,
    db: DatabaseSession,
) -> dict:
    holiday = HolidayDate(**payload.model_dump())
    db.add(holiday)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A holiday is already configured for that date.",
        ) from error
    db.refresh(holiday)
    return {
        "id": holiday.id,
        "holiday_date": holiday.holiday_date,
        "name": holiday.name,
        "active": holiday.active,
    }


@router.put("/hr/holidays/{holiday_id}")
def update_holiday(
    holiday_id: int,
    payload: HolidayCreateRequest,
    _user: HrUser,
    db: DatabaseSession,
) -> dict:
    holiday = db.get(HolidayDate, holiday_id)
    if holiday is None:
        raise HTTPException(status_code=404, detail="Holiday was not found.")
    holiday.holiday_date = payload.holiday_date
    holiday.name = payload.name
    holiday.active = payload.active
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A holiday is already configured for that date.",
        ) from error
    db.refresh(holiday)
    return {
        "id": holiday.id,
        "holiday_date": holiday.holiday_date,
        "name": holiday.name,
        "active": holiday.active,
    }


@router.get("/hr/sessions")
def list_active_sessions(
    _user: HrUser,
    db: DatabaseSession,
) -> list[dict]:
    sessions = db.execute(
        select(UserSession, User)
        .join(User, User.id == UserSession.user_id)
        .where(UserSession.is_active.is_(True))
        .where(UserSession.expires_at > datetime.now(timezone.utc))
        .order_by(UserSession.created_at.desc())
    ).all()
    return [
        {
            "session_id": session.id,
            "user_id": user.id,
            "user_name": user.name,
            "user_role": user.role,
            "created_at": session.created_at,
            "expires_at": session.expires_at,
            "last_activity_at": session.last_activity_at,
        }
        for session, user in sessions
    ]


@router.post("/hr/sessions/{session_id}/revoke")
def revoke_session(
    session_id: str,
    payload: SessionRevocationRequest,
    hr_user: HrUser,
    db: DatabaseSession,
) -> dict[str, bool]:
    session_record = db.get(UserSession, session_id)
    if session_record is None or not session_record.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active session was not found.",
        )
    now = datetime.now(timezone.utc)
    session_record.is_active = False
    session_record.revoked_at = now
    session_record.revoked_by = hr_user.id
    session_record.revocation_reason = payload.reason
    db.add(
        SessionRevocationAudit(
            user_session_id=session_record.id,
            user_id=session_record.user_id,
            actor_id=hr_user.id,
            reason=payload.reason,
            revoked_at=now,
        )
    )
    db.commit()
    return {"revoked": True}
