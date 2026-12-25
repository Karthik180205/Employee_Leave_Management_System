from datetime import date, timedelta

from fastapi.testclient import TestClient

from backend.tests.conftest import login


def submit_request(
    client: TestClient,
    headers: dict[str, str],
    start: date,
    leave_type: str = "Casual",
) -> dict:
    policy = next(
        item
        for item in client.get("/api/leave-types", headers=headers).json()
        if item["name"] == leave_type
    )
    response = client.post(
        "/api/leaves",
        headers=headers,
        json={
            "leave_type_id": policy["id"],
            "start_date": start.isoformat(),
            "end_date": (start + timedelta(days=1)).isoformat(),
            "reason": "Private reason must not appear in calendar events",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_leave_calendar_is_scoped_to_employee_and_authorized_team(
    client: TestClient,
) -> None:
    employee_one = login(client, "employee.one@example.com", "EmployeeOne123!")
    employee_two = login(client, "employee.two@example.com", "EmployeeTwo123!")
    manager_one = login(client, "manager.one@example.com", "ManagerOne123!")
    manager_two = login(client, "manager.two@example.com", "ManagerTwo123!")
    hr = login(client, "hr@example.com", "HumanResources123!")
    leave_type_options = client.get(
        "/api/leaves/calendar/leave-types",
        headers=manager_one,
    )
    assert leave_type_options.status_code == 200
    assert {item["name"] for item in leave_type_options.json()} == {"Casual", "Sick"}
    start = date.today() + timedelta(days=12)
    first = submit_request(client, employee_one, start)
    second = submit_request(client, employee_two, start + timedelta(days=4), "Sick")
    params = {
        "start_date": start.isoformat(),
        "end_date": (start + timedelta(days=10)).isoformat(),
    }

    employee_events = client.get("/api/leaves/calendar", headers=employee_one, params=params)
    assert employee_events.status_code == 200
    assert [event["id"] for event in employee_events.json()] == [first["id"]]
    assert employee_events.json()[0]["employee_name"] is None
    assert "Private reason" not in employee_events.text

    manager_events = client.get("/api/leaves/calendar", headers=manager_one, params=params)
    assert [event["id"] for event in manager_events.json()] == [first["id"]]
    other_manager_events = client.get(
        "/api/leaves/calendar",
        headers=manager_two,
        params=params,
    )
    assert [event["id"] for event in other_manager_events.json()] == [second["id"]]
    assert client.get(
        "/api/leaves/calendar",
        headers=manager_one,
        params={**params, "employee_id": 4},
    ).status_code == 403

    organization_events = client.get("/api/leaves/calendar", headers=hr, params=params)
    assert {event["id"] for event in organization_events.json()} == {first["id"], second["id"]}
    sick_type_id = next(
        item["id"] for item in leave_type_options.json() if item["name"] == "Sick"
    )
    type_filtered = client.get(
        "/api/leaves/calendar",
        headers=hr,
        params={**params, "leave_type_id": sick_type_id},
    )
    assert [event["id"] for event in type_filtered.json()] == [second["id"]]
    filtered = client.get(
        "/api/leaves/calendar",
        headers=hr,
        params={**params, "employee_id": second["user_id"]},
    )
    assert [event["id"] for event in filtered.json()] == [second["id"]]


def test_calendar_includes_rejected_only_when_requested_and_validates_date_range(
    client: TestClient,
) -> None:
    employee = login(client, "employee.one@example.com", "EmployeeOne123!")
    manager = login(client, "manager.one@example.com", "ManagerOne123!")
    start = date.today() + timedelta(days=20)
    request = submit_request(client, employee, start)
    rejected = client.put(
        f"/api/leaves/{request['id']}/reject",
        headers=manager,
        json={"reason": "Coverage"},
    )
    assert rejected.status_code == 200
    params = {"start_date": start.isoformat(), "end_date": (start + timedelta(days=1)).isoformat()}

    assert client.get("/api/leaves/calendar", headers=employee, params=params).json() == []
    rejected_response = client.get(
        "/api/leaves/calendar",
        headers=employee,
        params={**params, "status": "MANAGER_REJECTED"},
    )
    assert rejected_response.status_code == 200
    assert rejected_response.json()[0]["status"] == "MANAGER_REJECTED"
    assert rejected_response.json()[0]["manager_rejection_reason"] == "Coverage"
    assert client.get(
        "/api/leaves/calendar",
        headers=employee,
        params={"start_date": params["end_date"], "end_date": params["start_date"]},
    ).status_code == 422
