import os

os.environ.setdefault("JWT_SECRET", "test-only-signing-key-not-for-use")

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend import main
from backend.auth import hash_password
from backend.database import Base, get_db
from backend.models import LeaveBalance, LeaveType, User, UserRole


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestSession = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(bind=test_engine)
    monkeypatch.setattr(main, "engine", test_engine)

    def override_get_db():
        with TestSession() as db:
            yield db

    main.app.dependency_overrides[get_db] = override_get_db
    with TestClient(main.app) as test_client:
        with TestSession() as db:
            manager_one = User(
                name="Morgan Manager",
                email="manager.one@example.com",
                password_hash=hash_password("ManagerOne123!"),
                role=UserRole.MANAGER.value,
            )
            manager_two = User(
                name="Taylor Manager",
                email="manager.two@example.com",
                password_hash=hash_password("ManagerTwo123!"),
                role=UserRole.MANAGER.value,
            )
            db.add_all([manager_one, manager_two])
            db.flush()
            employee_one = User(
                name="Alex Employee",
                email="employee.one@example.com",
                password_hash=hash_password("EmployeeOne123!"),
                role=UserRole.EMPLOYEE.value,
                manager_id=manager_one.id,
            )
            employee_two = User(
                name="Jamie Employee",
                email="employee.two@example.com",
                password_hash=hash_password("EmployeeTwo123!"),
                role=UserRole.EMPLOYEE.value,
                manager_id=manager_two.id,
            )
            db.add_all([employee_one, employee_two])
            db.flush()
            hr_user = User(
                name="Harper HR",
                email="hr@example.com",
                password_hash=hash_password("HumanResources123!"),
                role=UserRole.HR.value,
            )
            db.add(hr_user)
            for employee in (employee_one, employee_two):
                for year in (date.today().year, date.today().year + 1):
                    db.add(
                        LeaveBalance(
                            user_id=employee.id,
                            pool_key="TEST_SHARED",
                            period_start=date(year, 1, 1),
                            period_end=date(year, 12, 31),
                            total_leaves=20,
                            used_leaves=0,
                        )
                    )
            db.add_all([
                LeaveType(
                    name="Casual",
                    code="CASUAL",
                    balance_pool_key="TEST_SHARED",
                    max_days_per_request=20,
                ),
                LeaveType(
                    name="Sick",
                    code="SICK",
                    balance_pool_key="TEST_SHARED",
                    max_days_per_request=20,
                    retrospective_allowed=True,
                ),
            ])
            db.commit()
        yield test_client

    main.app.dependency_overrides.clear()
    test_engine.dispose()


def login(client: TestClient, email: str, password: str) -> dict[str, str]:
    response = client.post("/api/login", json={"email": email, "password": password})
    assert response.status_code == 200
    session_cookie = client.cookies.get("leave_session")
    csrf_cookie = client.cookies.get("leave_csrf")
    assert session_cookie and csrf_cookie
    return {
        "Cookie": f"leave_session={session_cookie}; leave_csrf={csrf_cookie}",
        "X-CSRF-Token": csrf_cookie,
    }


from datetime import date
