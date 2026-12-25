from datetime import date

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend import seed as seed_module
from backend.auth import verify_password
from backend.database import Base
from backend.models import (
    LeaveBalance,
    LeaveRequest,
    LeaveStatus,
    LeaveType,
    User,
    UserRole,
)
from backend.seed import ACTIVE_POLICY_CODES, POLICY_DEFAULTS, seed_data

TEST_DEMO_PASSWORD = "test-only-seed-passphrase"


@pytest.fixture(autouse=True)
def configure_demo_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(seed_module, "DEMO_PASSWORD", TEST_DEMO_PASSWORD)


def test_seed_creates_two_reporting_pairs_and_is_idempotent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    with Session(engine) as db:
        assert db.connection().exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
        seed_data(db)
        employee_hashes = {
            employee.email: employee.password_hash
            for employee in db.scalars(
                select(User).where(User.role == UserRole.EMPLOYEE.value)
            )
        }
        monkeypatch.setattr(seed_module, "DEMO_PASSWORD", "")
        seed_data(db)

        assert db.scalar(select(func.count(User.id))) == 6
        assert db.scalar(select(func.count(LeaveType.id))) == len(POLICY_DEFAULTS)
        assert set(
            db.scalars(
                select(LeaveType.code).where(LeaveType.active.is_(True))
            ).all()
        ) == ACTIVE_POLICY_CODES
        assert ACTIVE_POLICY_CODES == {
            "CASUAL",
            "SICK",
            "PAID",
            "LOSS_OF_PAY",
            "MATERNITY",
        }
        assert db.scalar(
            select(LeaveType.name).where(LeaveType.code == "LOSS_OF_PAY")
        ) == "Unpaid Leave"
        assert db.scalar(select(func.count(LeaveBalance.user_id))) == 18

        employees = db.scalars(
            select(User).where(User.role == UserRole.EMPLOYEE.value)
        ).all()
        assert len(employees) == 3
        assert all(employee.manager is not None for employee in employees)
        assert all(
            verify_password(TEST_DEMO_PASSWORD, employee.password_hash)
            for employee in employees
        )
        assert {
            employee.email: employee.password_hash for employee in employees
        } == employee_hashes
        assert all(len(employee.leave_balances) == 6 for employee in employees)
    engine.dispose()


def test_seed_requires_a_local_password_for_new_demo_accounts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(seed_module, "DEMO_PASSWORD", "")
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    with Session(engine) as db:
        with pytest.raises(RuntimeError, match="DEMO_PASSWORD"):
            seed_data(db)
        assert db.scalar(select(func.count(User.id))) == 0
    engine.dispose()


def test_seed_splits_legacy_balance_and_preserves_approved_usage() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    year = date.today().year
    with Session(engine, autoflush=False) as db:
        manager = User(
            name="Legacy Manager",
            email="manager.one@example.com",
            password_hash="manager-hash",
            role=UserRole.MANAGER.value,
        )
        db.add(manager)
        db.flush()
        employee = User(
            name="Legacy Employee",
            email="employee.one@example.com",
            password_hash="employee-hash",
            role=UserRole.EMPLOYEE.value,
            manager_id=manager.id,
        )
        casual = LeaveType(
            name="Casual Leave",
            code="CASUAL",
            annual_entitlement=6,
            balance_pool_key="CASUAL",
        )
        sick = LeaveType(
            name="Sick Leave",
            code="SICK",
            annual_entitlement=12,
            balance_pool_key="SICK",
            requires_document=True,
            documentation_threshold_days=3,
        )
        planned = LeaveType(
            name="Planned Leave",
            code="PLANNED",
            annual_entitlement=15,
            balance_pool_key="PLANNED",
        )
        db.add_all([employee, casual, sick, planned])
        db.flush()
        approved = LeaveRequest(
            user_id=employee.id,
            leave_type_id=casual.id,
            start_date=date(year, 2, 1),
            end_date=date(year, 2, 4),
            total_days=4,
            reason="Legacy approved request",
            status=LeaveStatus.MANAGER_APPROVED.value,
            manager_decided_by=manager.id,
            manager_decided_at=None,
            balance_pool_key="LEGACY_SHARED_20",
            balance_deducted=4,
        )
        pending = LeaveRequest(
            user_id=employee.id,
            leave_type_id=planned.id,
            start_date=date(year + 1, 1, 12),
            end_date=date(year + 1, 1, 14),
            total_days=3,
            reason="Legacy planned request",
            status=LeaveStatus.PENDING.value,
            original_manager_id=manager.id,
            assigned_manager_id=manager.id,
            balance_pool_key="PLANNED",
            balance_deducted=0,
        )
        db.add_all(
            [
                LeaveBalance(
                    user_id=employee.id,
                    pool_key="LEGACY_SHARED_20",
                    period_start=date(year, 1, 1),
                    period_end=date(year, 12, 31),
                    total_leaves=20,
                    used_leaves=4,
                ),
                LeaveBalance(
                    user_id=employee.id,
                    pool_key="PLANNED",
                    period_start=date(year + 1, 1, 1),
                    period_end=date(year + 1, 12, 31),
                    total_leaves=15,
                    used_leaves=0,
                ),
                approved,
                pending,
            ]
        )
        db.commit()

        seed_data(db)
        seed_data(db)

        balances = {
            balance.pool_key: balance
            for balance in db.scalars(
                select(LeaveBalance).where(
                    LeaveBalance.user_id == employee.id,
                    LeaveBalance.period_start == date(year, 1, 1),
                )
            )
        }
        assert set(balances) == {"CASUAL", "SICK", "PAID"}
        assert (balances["CASUAL"].total_leaves, balances["CASUAL"].used_leaves) == (6, 4)
        assert (balances["SICK"].total_leaves, balances["SICK"].used_leaves) == (12, 0)
        assert (balances["PAID"].total_leaves, balances["PAID"].used_leaves) == (15, 0)
        assert approved.status == LeaveStatus.MANAGER_APPROVED.value
        assert approved.balance_pool_key == "CASUAL"
        assert pending.leave_type_id == planned.id
        assert pending.balance_pool_key == "PAID"
        assert db.get(LeaveType, planned.id).code == "PAID"
        assert db.get(LeaveType, planned.id).name == "Paid Leave"
        assert db.scalar(
            select(LeaveBalance.id).where(
                LeaveBalance.user_id == employee.id,
                LeaveBalance.pool_key == "LEGACY_SHARED_20",
            )
        ) is None
    engine.dispose()
