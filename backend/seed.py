from datetime import date
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import DEMO_PASSWORD
from backend.auth import hash_password
from backend.database import SessionLocal, engine
from backend.migrations.versions.v0002_enhancements import upgrade
from backend.database import Base
from backend.models import (
    ChatConversation,
    LeaveBalance,
    LeaveDecisionHistory,
    LeaveRequest,
    LeaveStatus,
    LeaveType,
    ManagerBackupAssignment,
    User,
    UserRole,
)


POLICY_DEFAULTS = (
    {
        "code": "PAID",
        "name": "Paid Leave",
        "description": "General paid time off, separate from casual and sick leave.",
        "annual_entitlement": 15,
        "minimum_advance_working_days": 3,
        "paid": True,
        "retrospective_allowed": False,
        "balance_pool_key": "PAID",
    },
    {
        "code": "CASUAL",
        "name": "Casual Leave",
        "description": "Short personal requirements; advance notice where possible.",
        "annual_entitlement": 6,
        "paid": True,
        "balance_pool_key": "CASUAL",
    },
    {
        "code": "SICK",
        "name": "Sick Leave",
        "description": "Sick leave; configured demonstration policy permits retrospective requests.",
        "annual_entitlement": 12,
        "paid": True,
        "retrospective_allowed": True,
        "requires_document": True,
        "documentation_threshold_days": 3,
        "balance_pool_key": "SICK",
    },
    {
        "code": "MATERNITY",
        "name": "Maternity Leave",
        "description": "Eligibility and duration require approved HR policy and legal review.",
        "annual_entitlement": None,
        "entitlement_type": "ELIGIBILITY",
        "eligibility_criteria": "HR must verify applicable law and approved policy.",
        "requires_document": True,
        "balance_pool_key": "MATERNITY",
    },
    {
        "code": "LOSS_OF_PAY",
        "name": "Unpaid Leave",
        "description": "Unpaid leave; no annual balance cap is configured.",
        "annual_entitlement": None,
        "paid": False,
        "entitlement_type": "UNPAID",
        "balance_deduction": False,
    },
)


ACTIVE_POLICY_CODES = {policy["code"] for policy in POLICY_DEFAULTS}


def _migrate_paid_policy(db: Session) -> None:
    paid = db.scalar(select(LeaveType).where(LeaveType.code == "PAID"))
    planned = db.scalar(select(LeaveType).where(LeaveType.code == "PLANNED"))
    if paid is not None or planned is None:
        return

    paid_defaults = next(policy for policy in POLICY_DEFAULTS if policy["code"] == "PAID")
    planned.code = "PAID"
    for key, value in paid_defaults.items():
        setattr(planned, key, value)
    db.flush()
    planned_balances = db.scalars(
        select(LeaveBalance).where(LeaveBalance.pool_key == "PLANNED")
    ).all()
    for balance in planned_balances:
        existing = db.scalar(
            select(LeaveBalance).where(
                LeaveBalance.user_id == balance.user_id,
                LeaveBalance.pool_key == "PAID",
                LeaveBalance.period_start == balance.period_start,
                LeaveBalance.period_end == balance.period_end,
            )
        )
        if existing is None:
            balance.pool_key = "PAID"
        else:
            existing.used_leaves += balance.used_leaves
            existing.total_leaves = max(
                existing.total_leaves,
                balance.total_leaves,
                existing.used_leaves,
            )
            db.delete(balance)
    for request in db.scalars(
        select(LeaveRequest).where(LeaveRequest.balance_pool_key == "PLANNED")
    ):
        request.balance_pool_key = "PAID"


def _split_legacy_balances(
    db: Session,
    employees: list[User],
    policies: dict[str, LeaveType],
) -> None:
    year = date.today().year
    period_start = date(year, 1, 1)
    period_end = date(year, 12, 31)
    for employee in employees:
        legacy = db.scalar(
            select(LeaveBalance).where(
                LeaveBalance.user_id == employee.id,
                LeaveBalance.pool_key == "LEGACY_SHARED_20",
                LeaveBalance.period_start == period_start,
                LeaveBalance.period_end == period_end,
            )
        )
        if legacy is None:
            continue

        used_by_code = {"CASUAL": 0, "SICK": 0}
        legacy_requests = db.scalars(
            select(LeaveRequest)
            .join(LeaveType, LeaveRequest.leave_type_id == LeaveType.id)
            .where(
                LeaveRequest.user_id == employee.id,
                LeaveRequest.balance_pool_key == "LEGACY_SHARED_20",
                LeaveType.code.in_(used_by_code),
                LeaveRequest.start_date >= period_start,
                LeaveRequest.end_date <= period_end,
            )
        ).all()
        used_by_code = {"CASUAL": 0, "SICK": 0}
        for request in legacy_requests:
            policy = policies[request.leave_type.code]
            if request.status == LeaveStatus.MANAGER_APPROVED.value:
                used_by_code[request.leave_type.code] += request.balance_deducted

        for request in legacy_requests:
            policy = policies[request.leave_type.code]
            request.balance_pool_key = policy.balance_pool_key
        for code, used_leaves in used_by_code.items():
            policy = policies[code]
            balance = db.scalar(
                select(LeaveBalance).where(
                    LeaveBalance.user_id == employee.id,
                    LeaveBalance.pool_key == policy.balance_pool_key,
                    LeaveBalance.period_start == period_start,
                    LeaveBalance.period_end == period_end,
                )
            )
            if balance is None:
                balance = LeaveBalance(
                    user_id=employee.id,
                    pool_key=policy.balance_pool_key,
                    period_start=period_start,
                    period_end=period_end,
                    total_leaves=policy.annual_entitlement or used_leaves,
                    used_leaves=used_leaves,
                )
                db.add(balance)
            else:
                balance.used_leaves += used_leaves
                balance.total_leaves = max(
                    balance.total_leaves,
                    policy.annual_entitlement or 0,
                    balance.used_leaves,
                )

        db.flush()
        remaining_references = db.scalar(
            select(LeaveRequest.id).where(
                LeaveRequest.user_id == employee.id,
                LeaveRequest.balance_pool_key == "LEGACY_SHARED_20",
            )
        )
        if legacy.used_leaves == sum(used_by_code.values()) and remaining_references is None:
            db.delete(legacy)


def _get_or_create_user(
    db: Session,
    email: str,
    name: str,
    role: UserRole,
    manager_email: str | None = None,
) -> User:
    user = db.scalar(select(User).where(User.email == email))
    if user is not None:
        return user
    if not DEMO_PASSWORD:
        raise RuntimeError(
            "Set DEMO_PASSWORD in the local .env file before creating demo accounts."
        )
    manager = (
        db.scalar(select(User).where(User.email == manager_email))
        if manager_email
        else None
    )
    user = User(
        email=email,
        name=name,
        role=role.value,
        manager_id=manager.id if manager else None,
        password_hash=hash_password(DEMO_PASSWORD),
        is_active=True,
    )
    db.add(user)
    db.flush()
    return user


def seed_data(db: Session) -> None:
    _migrate_paid_policy(db)
    for policy in POLICY_DEFAULTS:
        existing = db.scalar(select(LeaveType).where(LeaveType.code == policy["code"]))
        if existing is None:
            db.add(LeaveType(**policy))
        elif existing.description.startswith("Legacy leave type;"):
            for key, value in policy.items():
                setattr(existing, key, value)

    db.flush()
    policies = {
        policy.code: policy
        for policy in db.scalars(
            select(LeaveType).where(LeaveType.code.in_(ACTIVE_POLICY_CODES))
        )
    }
    unpaid = policies["LOSS_OF_PAY"]
    unpaid.name = "Unpaid Leave"
    unpaid.description = "Unpaid leave; no annual balance cap is configured."
    unpaid.annual_entitlement = None
    unpaid.paid = False
    unpaid.entitlement_type = "UNPAID"
    unpaid.balance_deduction = False
    unpaid.balance_pool_key = None
    for policy in db.scalars(select(LeaveType)):
        policy.active = policy.code in ACTIVE_POLICY_CODES

    manager_one = _get_or_create_user(
        db, "manager.one@example.com", "Morgan Manager", UserRole.MANAGER
    )
    manager_two = _get_or_create_user(
        db, "manager.two@example.com", "Taylor Manager", UserRole.MANAGER
    )
    _get_or_create_user(
        db, "employee.one@example.com", "Alex Employee", UserRole.EMPLOYEE,
        "manager.one@example.com",
    )
    _get_or_create_user(
        db, "employee.two@example.com", "Jamie Employee", UserRole.EMPLOYEE,
        "manager.two@example.com",
    )
    employee_three = _get_or_create_user(
        db, "employee.three@example.com", "Riley Employee", UserRole.EMPLOYEE,
        "manager.one@example.com",
    )
    _get_or_create_user(
        db, "hr@example.com", "Harper HR", UserRole.HR
    )

    backup = db.scalar(
        select(ManagerBackupAssignment).where(
            ManagerBackupAssignment.manager_id == manager_one.id,
            ManagerBackupAssignment.backup_manager_id == manager_two.id,
        )
    )
    if backup is None:
        db.add(
            ManagerBackupAssignment(
                manager_id=manager_one.id,
                backup_manager_id=manager_two.id,
                assigned_by=manager_one.id,
                is_active=True,
            )
        )

    employees = db.scalars(
        select(User).where(User.role == UserRole.EMPLOYEE.value)
    ).all()
    _split_legacy_balances(db, employees, policies)
    for employee in employees:
        for code in ("PAID", "CASUAL", "SICK"):
            policy = policies[code]
            if policy.annual_entitlement is None:
                continue
            for year in (date.today().year, date.today().year + 1):
                period_start = date(year, 1, 1)
                period_end = date(year, 12, 31)
                existing_balance = db.scalar(
                    select(LeaveBalance).where(
                        LeaveBalance.user_id == employee.id,
                        LeaveBalance.pool_key == policy.balance_pool_key,
                        LeaveBalance.period_start == period_start,
                        LeaveBalance.period_end == period_end,
                    )
                )
                if existing_balance is None:
                    db.add(
                        LeaveBalance(
                            user_id=employee.id,
                            pool_key=policy.balance_pool_key,
                            period_start=period_start,
                            period_end=period_end,
                            total_leaves=policy.annual_entitlement,
                            used_leaves=0,
                        )
                    )

    pending = db.scalar(
        select(LeaveRequest.id).where(
            LeaveRequest.user_id == employee_three.id,
            LeaveRequest.reason == "Demonstration pending request (seeded)",
        )
    )
    if pending is None:
        paid = policies["PAID"]
        start = date(date.today().year + 1, 1, 12)
        db.add(
            LeaveRequest(
                user_id=employee_three.id,
                leave_type_id=paid.id,
                start_date=start,
                end_date=date(date.today().year + 1, 1, 14),
                total_days=3,
                reason="Demonstration pending request (seeded)",
                status="PENDING",
                original_manager_id=employee_three.manager_id,
                assigned_manager_id=employee_three.manager_id,
                balance_pool_key=paid.balance_pool_key,
                balance_deducted=0,
                submission_source="MANUAL",
            )
        )
    db.commit()


def main() -> None:
    upgrade(engine, Base)
    with SessionLocal() as db:
        seed_data(db)
    print("Sample users, policies, and selected demo balances are ready.")


if __name__ == "__main__":
    main()
