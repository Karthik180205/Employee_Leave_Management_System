from fastapi.testclient import TestClient
from backend.tests.conftest import login


def feedback_payload() -> dict:
    return {
        "category": "UI_UX",
        "rating": 4,
        "subject": "Calendar navigation",
        "description": "It would help to see upcoming requests in one view.",
    }


def test_feedback_is_private_to_submitter_and_hr_can_review(
    client: TestClient,
) -> None:
    employee = login(client, "employee.one@example.com", "EmployeeOne123!")
    other_employee = login(client, "employee.two@example.com", "EmployeeTwo123!")
    hr = login(client, "hr@example.com", "HumanResources123!")
    submitted = client.post("/api/feedback", headers=employee, json=feedback_payload())
    assert submitted.status_code == 201, submitted.text
    entry_id = submitted.json()["id"]
    assert submitted.json()["status"] == "SUBMITTED"
    assert client.get("/api/feedback/my", headers=other_employee).json() == []
    assert client.get("/api/hr/feedback", headers=employee).status_code == 403
    assert client.patch(
        f"/api/hr/feedback/{entry_id}",
        headers=employee,
        json={"status": "RESOLVED"},
    ).status_code == 403

    all_feedback = client.get(
        "/api/hr/feedback",
        headers=hr,
        params={"category": "UI_UX", "rating": 4, "user_role": "EMPLOYEE"},
    )
    assert all_feedback.status_code == 200
    assert [item["id"] for item in all_feedback.json()] == [entry_id]

    reviewed = client.patch(
        f"/api/hr/feedback/{entry_id}",
        headers=hr,
        json={
            "status": "UNDER_REVIEW",
            "hr_response": "Thank you. We are reviewing this suggestion.",
        },
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "UNDER_REVIEW"
    assert reviewed.json()["reviewer_name"] == "Harper HR"
    own_history = client.get("/api/feedback/my", headers=employee)
    assert own_history.json()[0]["hr_response"] == "Thank you. We are reviewing this suggestion."

    resolved = client.patch(
        f"/api/hr/feedback/{entry_id}",
        headers=hr,
        json={"status": "RESOLVED"},
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "RESOLVED"
    assert resolved.json()["hr_response"] == "Thank you. We are reviewing this suggestion."


def test_feedback_validates_fields_and_stores_nothing_on_invalid_submission(
    client: TestClient,
) -> None:
    employee = login(client, "employee.one@example.com", "EmployeeOne123!")
    invalid_rating = client.post(
        "/api/feedback",
        headers=employee,
        json={**feedback_payload(), "rating": 6},
    )
    assert invalid_rating.status_code == 422
    blank_description = client.post(
        "/api/feedback",
        headers=employee,
        json={**feedback_payload(), "description": "  "},
    )
    assert blank_description.status_code == 422
    assert client.get("/api/feedback/my", headers=employee).json() == []
