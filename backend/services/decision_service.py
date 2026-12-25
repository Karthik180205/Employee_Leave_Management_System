import logging
from datetime import date, datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from backend.models import (
    EmployeePolicyEligibility,
    InAppNotification,
    LeaveBalance,
    LeaveDecisionHistory,
    LeaveEventEntitlement,
    LeaveRequest,
    LeaveStatus,
    ManagerDelegation,
    User,
    UserRole,
)
from backend.services.leave_service import active_delegation, get_authorized_manager_for_request
from backend.services.notification_service import notify
from backend.services.policy_service import business_today

logger = logging.getLogger(__name__)


def _update_event_usage(db: Session, leave_request: LeaveRequest, delta: int) -> bool:
    if leave_request.event_entitlement_id is None:
        return True
    entitlement = db.get(LeaveEventEntitlement, leave_request.event_entitlement_id)
    if entitlement is None:
        return False
    next_used = entitlement.used_days + delta
    if next_used < 0 or next_used > entitlement.granted_days:
        return False
    result = db.execute(
        update(LeaveEventEntitlement)
        .where(
            LeaveEventEntitlement.id == entitlement.id,
            LeaveEventEntitlement.used_days == entitlement.used_days,
            LeaveEventEntitlement.granted_days >= next_used,
        )
        .values(used_days=next_used)
    )
    return result.rowcount == 1


def _update_balance_for_approval(db: Session, leave_request: LeaveRequest) -> bool:
    deduction = leave_request.total_days if leave_request.balance_pool_key else 0
    if deduction:
        result = db.execute(
            update(LeaveBalance)
            .where(
                LeaveBalance.user_id == leave_request.user_id,
                LeaveBalance.pool_key == leave_request.balance_pool_key,
                LeaveBalance.period_start <= leave_request.start_date,
                LeaveBalance.period_end >= leave_request.end_date,
                LeaveBalance.total_leaves - LeaveBalance.used_leaves >= deduction,
            )
            .values(used_leaves=LeaveBalance.used_leaves + deduction)
        )
        if result.rowcount != 1:
            return False

    if not _update_event_usage(db, leave_request, leave_request.total_days):
        return False
    return True


def _record_decision(
    db: Session,
    leave_request: LeaveRequest,
    actor: User,
    previous_status: str,
    next_status: str,
    reason: str | None,
    now: datetime,
) -> None:
    db.add(
        LeaveDecisionHistory(
            leave_request_id=leave_request.id,
            previous_status=previous_status,
            new_status=next_status,
            actor_id=actor.id,
            occurred_at=now,
            reason=reason,
            source="APPLICATION",
        )
    )


def decide_as_manager(
    db: Session,
    manager: User,
    request_id: int,
    approve: bool,
    reason: str | None = None,
    today: date | None = None,
) -> LeaveRequest:
    if not approve and not reason:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A rejection reason is required.",
        )

    try:
        with db.begin():
            leave_request = db.scalar(
                select(LeaveRequest)
                .options(
                    joinedload(LeaveRequest.employee),
                    joinedload(LeaveRequest.leave_type),
                )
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
                    detail="Only pending leave requests can be decided.",
                )
            if not get_authorized_manager_for_request(db, manager, leave_request, today):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You are not the assigned active approver for this request.",
                )

            next_status = (
                LeaveStatus.MANAGER_APPROVED.value
                if approve
                else LeaveStatus.MANAGER_REJECTED.value
            )
            if approve and not _update_balance_for_approval(db, leave_request):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="The employee's balance or event entitlement is no longer sufficient.",
                )

            deducted = (
                leave_request.total_days
                if approve and leave_request.balance_pool_key
                else 0
            )
            now = datetime.now(timezone.utc)
            result = db.execute(
                update(LeaveRequest)
                .where(
                    LeaveRequest.id == request_id,
                    LeaveRequest.status == LeaveStatus.PENDING.value,
                )
                .values(
                    status=next_status,
                    manager_decided_at=now,
                    manager_decided_by=manager.id,
                    manager_rejection_reason=reason if not approve else None,
                    balance_deducted=deducted,
                    updated_at=now,
                )
            )
            if result.rowcount != 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="This request was already processed by another approver.",
                )
            _record_decision(
                db,
                leave_request,
                manager,
                LeaveStatus.PENDING.value,
                next_status,
                reason if not approve else None,
                now,
            )
            employee_name = leave_request.employee.name
            event_type = "MANAGER_APPROVAL" if approve else "MANAGER_REJECTION"
            action_text = "approved" if approve else "rejected"
            notify(
                db,
                leave_request.user_id,
                event_type,
                f"Your leave request #{request_id} was {action_text} by your manager."
                + (f" Reason: {reason}" if reason else ""),
                request_id,
            )
            if (
                leave_request.original_manager_id is not None
                and leave_request.original_manager_id != manager.id
            ):
                notify(
                    db,
                    leave_request.original_manager_id,
                    "DELEGATED_DECISION",
                    f"{manager.name} {action_text} {employee_name}'s leave request #{request_id}.",
                    request_id,
                )
    except SQLAlchemyError as error:
        db.rollback()
        logger.exception("Database failure while deciding leave request %s", request_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update the leave request. No changes were saved.",
        ) from error

    return db.scalar(
        select(LeaveRequest)
        .options(joinedload(LeaveRequest.employee), joinedload(LeaveRequest.leave_type))
        .where(LeaveRequest.id == request_id)
    )


def reject_as_hr(
    db: Session,
    reviewer: User,
    request_id: int,
    reason: str,
) -> LeaveRequest:
    if not reason or not reason.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A rejection reason is required.",
        )
    reason = reason.strip()

    try:
        with db.begin():
            leave_request = db.scalar(
                select(LeaveRequest)
                .options(
                    joinedload(LeaveRequest.employee),
                    joinedload(LeaveRequest.leave_type),
                )
                .where(LeaveRequest.id == request_id)
            )
            if leave_request is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Leave request was not found.",
                )
            if leave_request.status != LeaveStatus.MANAGER_APPROVED.value:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="HR can reject only manager-approved requests.",
                )

            deduction = leave_request.balance_deducted
            if deduction:
                result = db.execute(
                    update(LeaveBalance)
                    .where(
                        LeaveBalance.user_id == leave_request.user_id,
                        LeaveBalance.pool_key == leave_request.balance_pool_key,
                        LeaveBalance.period_start <= leave_request.start_date,
                        LeaveBalance.period_end >= leave_request.end_date,
                        LeaveBalance.used_leaves >= deduction,
                    )
                    .values(used_leaves=LeaveBalance.used_leaves - deduction)
                )
                if result.rowcount != 1:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="The recorded balance deduction could not be restored safely.",
                    )
            if not _update_event_usage(db, leave_request, -leave_request.total_days):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="The recorded event entitlement could not be restored safely.",
                )

            now = datetime.now(timezone.utc)
            result = db.execute(
                update(LeaveRequest)
                .where(
                    LeaveRequest.id == request_id,
                    LeaveRequest.status == LeaveStatus.MANAGER_APPROVED.value,
                )
                .values(
                    status=LeaveStatus.HR_REJECTED.value,
                    hr_reviewed_at=now,
                    hr_reviewed_by=reviewer.id,
                    hr_rejection_reason=reason,
                    updated_at=now,
                )
            )
            if result.rowcount != 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="This request was already processed by another reviewer.",
                )
            _record_decision(
                db,
                leave_request,
                reviewer,
                LeaveStatus.MANAGER_APPROVED.value,
                LeaveStatus.HR_REJECTED.value,
                reason,
                now,
            )
            employee_message = f"HR rejected request #{request_id}. Reason: {reason}"
            notify(db, leave_request.user_id, "HR_REJECTION", employee_message, request_id)
            if leave_request.manager_decided_by is not None:
                notify(
                    db,
                    leave_request.manager_decided_by,
                    "HR_REJECTION",
                    employee_message,
                    request_id,
                )
    except SQLAlchemyError as error:
        db.rollback()
        logger.exception("Database failure while HR rejected request %s", request_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update the leave request. No changes were saved.",
        ) from error

    return db.scalar(
        select(LeaveRequest)
        .options(joinedload(LeaveRequest.employee), joinedload(LeaveRequest.leave_type))
        .where(LeaveRequest.id == request_id)
    )


def manager_request_query(db: Session, manager: User):
    today = business_today()
    active_as_primary = active_delegation(db, manager.id, today)
    delegated_ids = select(ManagerDelegation.manager_id).where(
        ManagerDelegation.backup_manager_id == manager.id,
        ManagerDelegation.active.is_(True),
        ManagerDelegation.ended_at.is_(None),
        ManagerDelegation.start_date <= today,
        ManagerDelegation.end_date >= today,
    )
    direct = LeaveRequest.assigned_manager_id == manager.id
    if active_as_primary is not None:
        direct = and_(
            direct,
            LeaveRequest.status != LeaveStatus.PENDING.value,
        )
    assigned = or_(
        direct,
        and_(
            LeaveRequest.original_manager_id.in_(delegated_ids),
            LeaveRequest.status == LeaveStatus.PENDING.value,
        ),
    )
    return (
        select(LeaveRequest)
        .options(
            joinedload(LeaveRequest.employee),
            joinedload(LeaveRequest.leave_type),
        )
        .where(assigned)
        .order_by(LeaveRequest.created_at.desc(), LeaveRequest.id.desc())
    )
