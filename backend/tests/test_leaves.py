from datetime import date, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.exc import OperationalError

from backend import main
from backend.models import LeaveBalance, LeaveRequest
from backend.tests.conftest import login


def request_payload(
    client: TestClient,
    headers: dict[str, str],
    offset: int = 10,
    duration: int = 3,
    leave_type: str = "Casual",
    reason: str = "Family plans",
) -> dict:
    leave_types = client.get("/api/leave-types", headers=headers).json()
    leave_type_id = next(item["id"] for item in leave_types if item["name"] == leave_type)
    start = date.today() + timedelta(days=offset)
    end = start + timedelta(days=duration - 1)
    return {
        "leave_type_id": leave_type_id,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "reason": reason,
    }


def submit(client: TestClient, headers: dict[str, str], payload: dict):
    return client.post("/api/leaves", headers=headers, json=payload)


def available_for_year(response: dict, year: int) -> dict:
    return next(
        balance
        for balance in response["balances"]
        if balance["period_start"][:4] == str(year)
    )


def test_submission_counts_inclusive_days_and_rejects_overlaps(client: TestClient) -> None:
    headers = login(client, "employee.one@example.com", "EmployeeOne123!")
    manager_headers = login(client, "manager.one@example.com", "ManagerOne123!")
    payload = request_payload(client, headers, duration=3)

    response = submit(client, headers, payload)
    assert response.status_code == 201, response.text
    assert response.json()["total_days"] == 3
    assert response.json()["status"] == "PENDING"
    assert client.get("/api/leave-balance", headers=headers).json()["available_leaves"] == 20

    overlap = dict(payload)
    overlap["leave_type_id"] = next(
        item["id"]
        for item in client.get("/api/leave-types", headers=headers).json()
        if item["name"] == "Sick"
    )
    assert submit(client, headers, overlap).status_code == 409
    assert client.put(
        f"/api/leaves/{response.json()['id']}/approve",
        headers=manager_headers,
    ).status_code == 200
    assert submit(client, headers, overlap).status_code == 409


def test_submission_rejects_invalid_dates_empty_reason_and_excess_duration(
    client: TestClient,
) -> None:
    headers = login(client, "employee.one@example.com", "EmployeeOne123!")
    base = request_payload(client, headers)

    past = {**base, "start_date": (date.today() - timedelta(days=1)).isoformat()}
    assert submit(client, headers, past).status_code == 422

    reversed_dates = {**base, "end_date": (date.today() + timedelta(days=9)).isoformat()}
    assert submit(client, headers, reversed_dates).status_code == 422

    empty_reason = {**base, "reason": "   "}
    assert submit(client, headers, empty_reason).status_code == 422

    too_long = {**base, "reason": "x" * 501}
    assert submit(client, headers, too_long).status_code == 422

    excessive = request_payload(client, headers, offset=50, duration=21)
    assert submit(client, headers, excessive).status_code == 422


def test_approval_and_rejection_update_balance_once(client: TestClient) -> None:
    employee_headers = login(client, "employee.one@example.com", "EmployeeOne123!")
    manager_headers = login(client, "manager.one@example.com", "ManagerOne123!")
    request = submit(client, employee_headers, request_payload(client, employee_headers)).json()

    approved = client.put(
        f"/api/leaves/{request['id']}/approve",
        headers=manager_headers,
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "MANAGER_APPROVED"
    assert approved.json()["manager_decided_at"].endswith("Z")
    manager_name = client.get("/api/me", headers=manager_headers).json()["name"]
    assert approved.json()["manager_decider_name"] == manager_name
    balance = client.get("/api/leave-balance", headers=employee_headers).json()
    request_year = int(request["start_date"][:4])
    assert available_for_year(balance, request_year)["used_leaves"] == 3
    assert available_for_year(balance, request_year)["available_leaves"] == 17

    repeated = client.put(
        f"/api/leaves/{request['id']}/approve",
        headers=manager_headers,
    )
    assert repeated.status_code == 409
    balance = client.get("/api/leave-balance", headers=employee_headers).json()
    assert available_for_year(balance, request_year)["used_leaves"] == 3

    another = submit(
        client,
        employee_headers,
        request_payload(client, employee_headers, offset=20, leave_type="Sick"),
    ).json()
    rejected = client.put(
        f"/api/leaves/{another['id']}/reject",
        headers=manager_headers,
        json={"reason": "Insufficient coverage"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "MANAGER_REJECTED"
    latest_balance = client.get("/api/leave-balance", headers=employee_headers).json()
    assert available_for_year(latest_balance, request_year)["used_leaves"] == 3


def test_approval_uses_balance_configuration_from_submission(client: TestClient) -> None:
    employee_headers = login(client, "employee.one@example.com", "EmployeeOne123!")
    manager_headers = login(client, "manager.one@example.com", "ManagerOne123!")
    hr_headers = login(client, "hr@example.com", "HumanResources123!")
    request = submit(
        client,
        employee_headers,
        request_payload(client, employee_headers, duration=2),
    ).json()

    policy = next(
        item
        for item in client.get("/api/hr/leave-policies", headers=hr_headers).json()
        if item["name"] == "Casual"
    )
    policy["balance_deduction"] = False
    updated = client.put(
        f"/api/hr/leave-policies/{policy['id']}",
        headers=hr_headers,
        json=policy,
    )
    assert updated.status_code == 200

    approved = client.put(
        f"/api/leaves/{request['id']}/approve",
        headers=manager_headers,
    )
    assert approved.status_code == 200
    assert approved.json()["balance_deducted"] == 2
    balance = client.get("/api/leave-balance", headers=employee_headers).json()
    assert available_for_year(balance, int(request["start_date"][:4]))["used_leaves"] == 2


def test_approval_rechecks_balance_for_pending_requests(client: TestClient) -> None:
    employee_headers = login(client, "employee.one@example.com", "EmployeeOne123!")
    manager_headers = login(client, "manager.one@example.com", "ManagerOne123!")
    first = submit(
        client,
        employee_headers,
        request_payload(client, employee_headers, offset=10, duration=12),
    ).json()
    second = submit(
        client,
        employee_headers,
        request_payload(client, employee_headers, offset=30, duration=12, leave_type="Sick"),
    ).json()

    assert client.put(
        f"/api/leaves/{first['id']}/approve",
        headers=manager_headers,
    ).status_code == 200
    blocked = client.put(
        f"/api/leaves/{second['id']}/approve",
        headers=manager_headers,
    )
    assert blocked.status_code == 409
    balance = client.get("/api/leave-balance", headers=employee_headers).json()
    assert available_for_year(balance, int(first["start_date"][:4]))["used_leaves"] == 12
    assert client.get("/api/leaves/my", headers=employee_headers).json()[0]["status"] == "PENDING"


def test_only_assigned_manager_can_decide_and_history_is_private(client: TestClient) -> None:
    employee_one = login(client, "employee.one@example.com", "EmployeeOne123!")
    employee_two = login(client, "employee.two@example.com", "EmployeeTwo123!")
    manager_two = login(client, "manager.two@example.com", "ManagerTwo123!")
    request = submit(client, employee_one, request_payload(client, employee_one)).json()

    denied = client.put(
        f"/api/leaves/{request['id']}/approve",
        headers=manager_two,
    )
    assert denied.status_code == 403
    assert client.get("/api/leaves/my", headers=employee_two).json() == []
    assert client.get("/api/leaves/team", headers=manager_two).json() == []
    assert client.put("/api/leaves/9999/approve", headers=manager_two).status_code == 404


def test_failed_approval_rolls_back_status_and_balance(client: TestClient) -> None:
    employee_headers = login(client, "employee.one@example.com", "EmployeeOne123!")
    manager_headers = login(client, "manager.one@example.com", "ManagerOne123!")
    request = submit(client, employee_headers, request_payload(client, employee_headers)).json()

    def fail_request_update(_conn, _cursor, statement, parameters, _context, _executemany):
        if statement.lstrip().startswith("UPDATE leave_requests"):
            raise OperationalError(statement, parameters, RuntimeError("simulated failure"))

    event.listen(main.engine, "before_cursor_execute", fail_request_update)
    try:
        failed = client.put(
            f"/api/leaves/{request['id']}/approve",
            headers=manager_headers,
        )
    finally:
        event.remove(main.engine, "before_cursor_execute", fail_request_update)

    assert failed.status_code == 500
    assert client.get("/api/leave-balance", headers=employee_headers).json()["used_leaves"] == 0
    assert client.get("/api/leaves/my", headers=employee_headers).json()[0]["status"] == "PENDING"
