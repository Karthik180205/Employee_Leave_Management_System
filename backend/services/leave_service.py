from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from backend.models import (
    EmployeePolicyEligibility,
    InAppNotification,
    LeaveBalance,
    LeaveDocument,
    LeaveEventEntitlement,
    LeaveRequest,
    LeaveStatus,
    LeaveType,
    ManagerDelegation,
    User,
    UserRole,
)
from backend.schemas import LeaveRequestCreate
from backend.services.notification_service import notify
from backend.services.policy_service import (
    active_holidays,
    business_today,
    counted_leave_days,
    working_days_between,
)


@dataclass(frozen=True)
class ValidatedLeave:
    policy: LeaveType
    total_days: int
    balance: LeaveBalance | None
    event_entitlement: LeaveEventEntitlement | None
    documents: list[LeaveDocument]
    requires_document: bool


def active_delegation(
    db: Session,
    manager_id: int,
    on_date: date | None = None,
) -> ManagerDelegation | None:
    decision_date = on_date or business_today()
    return db.scalar(
        select(ManagerDelegation)
        .where(
            ManagerDelegation.manager_id == manager_id,
            ManagerDelegation.active.is_(True),
            ManagerDelegation.ended_at.is_(None),
            ManagerDelegation.start_date <= decision_date,
            ManagerDelegation.end_date >= decision_date,
        )
        .order_by(ManagerDelegation.id.desc())
        .limit(1)
    )


def _require(
    condition: bool,
    detail: str,
    code: int = status.HTTP_422_UNPROCESSABLE_ENTITY,
) -> None:
    if not condition:
        raise HTTPException(status_code=code, detail=detail)


def validate_leave_submission(
    db: Session,
    user: User,
    payload: LeaveRequestCreate,
    today: date | None = None,
    allow_missing_document: bool = False,
) -> ValidatedLeave:
    today = today or business_today()
    policy = db.get(LeaveType, payload.leave_type_id)
    _require(policy is not None and policy.active, "This leave type is unavailable.")
    assert policy is not None

    _require(
        payload.end_date >= payload.start_date,
        "End date must be on or after the start date.",
    )
    if not policy.retrospective_allowed:
        _require(payload.start_date >= today, "This leave type cannot be requested retrospectively.")
    if policy.minimum_advance_working_days:
        holidays = active_holidays(db, today, payload.start_date)
        notice_days = working_days_between(
            today + timedelta(days=1),
            payload.start_date - timedelta(days=1),
            holidays,
        )
        _require(
            notice_days >= policy.minimum_advance_working_days,
            f"Apply at least {policy.minimum_advance_working_days} working days in advance.",
        )

    if policy.minimum_service_days is not None:
        _require(
            user.employment_start_date is not None
            and (payload.start_date - user.employment_start_date).days
            >= policy.minimum_service_days,
            "You do not meet the minimum service requirement for this leave type.",
        )

    if policy.entitlement_type == "ELIGIBILITY":
        eligibility = db.scalar(
            select(EmployeePolicyEligibility).where(
                EmployeePolicyEligibility.user_id == user.id,
                EmployeePolicyEligibility.leave_type_id == policy.id,
                EmployeePolicyEligibility.active.is_(True),
                EmployeePolicyEligibility.effective_from <= payload.start_date,
                (EmployeePolicyEligibility.effective_until.is_(None))
                | (EmployeePolicyEligibility.effective_until >= payload.start_date),
            )
        )
        _require(
            eligibility is not None,
            "HR has not recorded your eligibility for this leave type.",
            status.HTTP_403_FORBIDDEN,
        )

    if policy.entitlement_type == "EVENT":
        _require(
            payload.event_reference is not None,
            "Provide the event reference required for this leave type.",
        )

    _require(
        payload.start_date.year == payload.end_date.year,
        "A leave request must fall within one calendar-year entitlement period.",
    )
    holidays = active_holidays(db, payload.start_date, payload.end_date)
    total_days = counted_leave_days(
        payload.start_date,
        payload.end_date,
        policy,
        holidays,
    )
    _require(total_days > 0, "The selected dates contain no leave days under this policy.")
    if policy.max_days_per_request is not None:
        _require(
            total_days <= policy.max_days_per_request,
            f"This leave type allows a maximum of {policy.max_days_per_request} days per request.",
        )

    overlap = db.scalar(
        select(LeaveRequest.id)
        .where(
            LeaveRequest.user_id == user.id,
            LeaveRequest.start_date <= payload.end_date,
            LeaveRequest.end_date >= payload.start_date,
            LeaveRequest.status.in_(
                [LeaveStatus.PENDING.value, LeaveStatus.MANAGER_APPROVED.value]
            ),
        )
        .limit(1)
    )
    _require(
        overlap is None,
        "The requested dates overlap a pending or manager-approved leave request.",
        status.HTTP_409_CONFLICT,
    )

    balance: LeaveBalance | None = None
    if policy.balance_deduction:
        _require(
            bool(policy.balance_pool_key),
            "This leave policy has no configured balance pool. Contact HR.",
            status.HTTP_400_BAD_REQUEST,
        )
        balance = db.scalar(
            select(LeaveBalance)
            .where(
                LeaveBalance.user_id == user.id,
                LeaveBalance.pool_key == policy.balance_pool_key,
                LeaveBalance.period_start <= payload.start_date,
                LeaveBalance.period_end >= payload.end_date,
            )
            .order_by(LeaveBalance.period_start.desc())
            .limit(1)
        )
        if balance is None and policy.code in {"CASUAL", "SICK"}:
            balance = db.scalar(
                select(LeaveBalance).where(
                    LeaveBalance.user_id == user.id,
                    LeaveBalance.pool_key == "LEGACY_SHARED_20",
                    LeaveBalance.period_start <= payload.start_date,
                    LeaveBalance.period_end >= payload.end_date,
                )
            )
        _require(
            balance is not None,
            "No balance is assigned for this leave type and period. Contact HR.",
            status.HTTP_400_BAD_REQUEST,
        )
        assert balance is not None
        _require(
            balance.total_leaves - balance.used_leaves >= total_days,
            "The request exceeds your available leave balance.",
            status.HTTP_400_BAD_REQUEST,
        )

    event_entitlement = None
    if policy.entitlement_type == "EVENT":
        event_entitlement = db.scalar(
            select(LeaveEventEntitlement).where(
                LeaveEventEntitlement.user_id == user.id,
                LeaveEventEntitlement.leave_type_id == policy.id,
                LeaveEventEntitlement.event_reference == payload.event_reference,
            )
        )
        _require(
            event_entitlement is not None,
            "No entitlement is recorded for this event. Contact HR.",
            status.HTTP_400_BAD_REQUEST,
        )
        assert event_entitlement is not None
        _require(
            event_entitlement.granted_days - event_entitlement.used_days >= total_days,
            "The request exceeds the days granted for this event.",
            status.HTTP_400_BAD_REQUEST,
        )

    required_document = policy.requires_document and (
        policy.documentation_threshold_days is None
        or total_days >= policy.documentation_threshold_days
    )
    documents = []
    if payload.supporting_document_ids:
        documents = list(
            db.scalars(
                select(LeaveDocument).where(
                    LeaveDocument.id.in_(payload.supporting_document_ids),
                    LeaveDocument.uploaded_by == user.id,
                    LeaveDocument.leave_request_id.is_(None),
                )
            ).all()
        )
        _require(
            len(documents) == len(set(payload.supporting_document_ids)),
            "One or more supporting documents are unavailable to your account.",
            status.HTTP_403_FORBIDDEN,
        )
    if required_document and not allow_missing_document:
        _require(
            bool(documents),
            "This request requires a supporting document. Upload it before submitting.",
        )

    return ValidatedLeave(
        policy,
        total_days,
        balance,
        event_entitlement,
        documents,
        required_document,
    )


def submit_leave_request(
    db: Session,
    user: User,
    payload: LeaveRequestCreate,
    submission_source: str = "MANUAL",
    today: date | None = None,
    idempotency_key: str | None = None,
) -> LeaveRequest:
    if idempotency_key is not None:
        existing_request = db.scalar(
            select(LeaveRequest).where(
                LeaveRequest.chat_confirmation_id == idempotency_key
            )
        )
        if existing_request is not None:
            return existing_request
    validated = validate_leave_submission(db, user, payload, today)
    now = datetime.now(timezone.utc)
    leave_request = LeaveRequest(
        user_id=user.id,
        leave_type_id=validated.policy.id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        total_days=validated.total_days,
        reason=payload.reason,
        status=LeaveStatus.PENDING.value,
        created_at=now,
        updated_at=now,
        original_manager_id=user.manager_id,
        assigned_manager_id=user.manager_id,
        balance_pool_key=(
            validated.balance.pool_key if validated.balance is not None else None
        ),
        event_entitlement_id=(
            validated.event_entitlement.id
            if validated.event_entitlement is not None
            else None
        ),
        chat_confirmation_id=idempotency_key,
        balance_deducted=0,
        submission_source=submission_source,
        event_reference=payload.event_reference,
        requires_manager_assignment=user.manager_id is None,
    )
    db.add(leave_request)
    db.flush()
    for document in validated.documents:
        document.leave_request_id = leave_request.id

    if user.manager_id is None:
        hr_users = db.scalars(
            select(User).where(User.role == UserRole.HR.value, User.is_active.is_(True))
        ).all()
        for hr_user in hr_users:
            notify(
                db,
                hr_user.id,
                "MANAGER_ASSIGNMENT_REQUIRED",
                f"Leave request #{leave_request.id} requires a manager assignment.",
                leave_request.id,
            )
    else:
        delegation = active_delegation(db, user.manager_id, today)
        assigned_manager_id = (
            delegation.backup_manager_id if delegation is not None else user.manager_id
        )
        notify(
            db,
            assigned_manager_id,
            "NEW_LEAVE_REQUEST",
            f"{user.name} submitted leave request #{leave_request.id} for review.",
            leave_request.id,
        )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if idempotency_key is not None:
            existing_request = db.scalar(
                select(LeaveRequest).where(
                    LeaveRequest.chat_confirmation_id == idempotency_key
                )
            )
            if existing_request is not None:
                return existing_request
        raise
    db.refresh(leave_request)
    return leave_request


def get_authorized_manager_for_request(
    db: Session,
    manager: User,
    leave_request: LeaveRequest,
    today: date | None = None,
) -> bool:
    if leave_request.user_id == manager.id:
        return False
    primary_manager_id = leave_request.original_manager_id
    assigned_manager_id = leave_request.assigned_manager_id or primary_manager_id
    if primary_manager_id is None:
        return manager.id == assigned_manager_id
    delegation = active_delegation(db, primary_manager_id, today)
    if delegation is not None:
        return manager.id == delegation.backup_manager_id
    return manager.id == assigned_manager_id
