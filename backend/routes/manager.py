from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.auth import require_role
from backend.database import get_db
from backend.models import (
    LeaveRequest,
    ManagerBackupAssignment,
    ManagerDelegation,
    User,
    UserRole,
)
from backend.schemas import (
    DecisionRequest,
    BackupAssignmentResponse,
    DelegationCreateRequest,
    DelegationResponse,
    LeaveRequestResponse,
)
from backend.services.decision_service import decide_as_manager, manager_request_query
from backend.services.notification_service import notify
from backend.services.policy_service import business_today

router = APIRouter(tags=["manager"])
ManagerUser = Annotated[User, Depends(require_role(UserRole.MANAGER))]
DatabaseSession = Annotated[Session, Depends(get_db)]


@router.get(
    "/manager/backup-managers",
    response_model=list[BackupAssignmentResponse],
)
def list_assigned_backup_managers(
    user: ManagerUser,
    db: DatabaseSession,
) -> list[ManagerBackupAssignment]:
    return list(
        db.scalars(
            select(ManagerBackupAssignment).where(
                ManagerBackupAssignment.manager_id == user.id,
                ManagerBackupAssignment.is_active.is_(True),
            )
        ).all()
    )


@router.get("/leaves/team", response_model=list[LeaveRequestResponse])
@router.get("/manager/leaves", response_model=list[LeaveRequestResponse])
def list_team_leave_requests(
    user: ManagerUser,
    db: DatabaseSession,
) -> list[LeaveRequest]:
    return list(db.scalars(manager_request_query(db, user)).all())


@router.put(
    "/leaves/{request_id}/approve",
    response_model=LeaveRequestResponse,
)
@router.put(
    "/manager/leaves/{request_id}/approve",
    response_model=LeaveRequestResponse,
)
def approve_leave_request(
    request_id: int,
    user: ManagerUser,
    db: DatabaseSession,
) -> LeaveRequest:
    return decide_as_manager(db, user, request_id, approve=True)


@router.put(
    "/leaves/{request_id}/reject",
    response_model=LeaveRequestResponse,
)
@router.put(
    "/manager/leaves/{request_id}/reject",
    response_model=LeaveRequestResponse,
)
def reject_leave_request(
    request_id: int,
    user: ManagerUser,
    db: DatabaseSession,
    payload: DecisionRequest,
) -> LeaveRequest:
    return decide_as_manager(
        db,
        user,
        request_id,
        approve=False,
        reason=payload.reason,
    )


@router.get("/manager/delegations", response_model=list[DelegationResponse])
def get_manager_delegations(
    user: ManagerUser,
    db: DatabaseSession,
) -> list[ManagerDelegation]:
    rows = db.scalars(
        select(ManagerDelegation)
        .where(
            (ManagerDelegation.manager_id == user.id)
            | (ManagerDelegation.backup_manager_id == user.id)
        )
        .order_by(ManagerDelegation.start_date.desc())
    ).all()
    return list(rows)


@router.post("/manager/delegations", response_model=DelegationResponse)
def activate_delegation(
    payload: DelegationCreateRequest,
    user: ManagerUser,
    db: DatabaseSession,
) -> ManagerDelegation:
    if payload.manager_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You may activate delegation only for your own manager account.",
        )
    if payload.end_date < business_today():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Delegation end date must be today or later.",
        )
    backup_assignment = db.scalar(
        select(ManagerBackupAssignment).where(
            ManagerBackupAssignment.manager_id == user.id,
            ManagerBackupAssignment.backup_manager_id == payload.backup_manager_id,
            ManagerBackupAssignment.is_active.is_(True),
        )
    )
    backup_manager = db.get(User, payload.backup_manager_id)
    if (
        backup_assignment is None
        or backup_manager is None
        or backup_manager.role != UserRole.MANAGER.value
        or not backup_manager.is_active
        or backup_manager.id == user.id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="HR has not assigned this eligible backup manager to you.",
        )
    scheduled = db.scalar(
        select(ManagerDelegation).where(
            ManagerDelegation.manager_id == user.id,
            ManagerDelegation.backup_manager_id == backup_manager.id,
            ManagerDelegation.start_date == payload.start_date,
            ManagerDelegation.end_date == payload.end_date,
            ManagerDelegation.active.is_(False),
            ManagerDelegation.ended_at.is_(None),
        )
    )
    overlapping_query = select(ManagerDelegation.id).where(
        ManagerDelegation.manager_id == user.id,
        ManagerDelegation.ended_at.is_(None),
        ManagerDelegation.start_date <= payload.end_date,
        ManagerDelegation.end_date >= payload.start_date,
    )
    if scheduled is not None:
        overlapping_query = overlapping_query.where(
            ManagerDelegation.id != scheduled.id
        )
    overlapping = db.scalar(overlapping_query)
    if overlapping is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active or scheduled delegation already overlaps those dates.",
        )
    delegation = scheduled
    if delegation is None:
        delegation = ManagerDelegation(
            manager_id=user.id,
            backup_manager_id=backup_manager.id,
            start_date=payload.start_date,
            end_date=payload.end_date,
            assigned_by=user.id,
        )
        db.add(delegation)
    delegation.activated_at = datetime.now(timezone.utc)
    delegation.activated_by_id = user.id
    delegation.active = True
    db.commit()
    db.refresh(delegation)
    notify(
        db,
        backup_manager.id,
        "DELEGATION_ACTIVATED",
        f"{user.name} activated your manager delegation from {payload.start_date} to {payload.end_date}.",
    )
    db.commit()
    return delegation


@router.put(
    "/manager/delegations/{delegation_id}/end",
    response_model=DelegationResponse,
)
def end_delegation(
    delegation_id: int,
    user: ManagerUser,
    db: DatabaseSession,
) -> ManagerDelegation:
    delegation = db.get(ManagerDelegation, delegation_id)
    if delegation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Delegation was not found.",
        )
    if delegation.manager_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You may end only your own delegations.",
        )
    if not delegation.active or delegation.ended_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This delegation is already inactive.",
        )
    delegation.active = False
    delegation.ended_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(delegation)
    notify(
        db,
        delegation.backup_manager_id,
        "DELEGATION_ENDED",
        f"{user.name} ended your manager delegation.",
    )
    db.commit()
    return delegation
