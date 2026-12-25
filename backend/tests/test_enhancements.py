import json
import asyncio
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend import main
from backend.models import LeaveRequest, LeaveType
from backend.models import LeaveDocument
from backend.schemas import ChatIntent, ChatIntentExtraction
from backend.services import chat_service
from backend.services.chat_service import fallback_intent, load_messages
from backend.tests.conftest import login


@pytest.mark.parametrize(
    ("message", "intent"),
    [
        ("Apply for planned leave", ChatIntent.APPLY_LEAVE),
        ("Check my leave balance", ChatIntent.CHECK_LEAVE_BALANCE),
        ("Show my available leave types", ChatIntent.LIST_LEAVE_TYPES),
        ("Check my pending leave requests", ChatIntent.CHECK_PENDING_LEAVES),
        ("Show my upcoming leaves", ChatIntent.CHECK_UPCOMING_LEAVES),
        ("Explain sick leave conditions", ChatIntent.GET_LEAVE_POLICY),
        ("Who is my reporting manager?", ChatIntent.GET_REPORTING_MANAGER),
        ("Check my latest leave application status", ChatIntent.CHECK_LEAVE_STATUS),
    ],
)
def test_recommended_chat_prompts_have_offline_intents(
    message: str,
    intent: ChatIntent,
) -> None:
    assert fallback_intent(message).intent == intent


def test_chat_reports_the_assigned_manager_when_asked(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    employee_headers = login(client, "employee.one@example.com", "EmployeeOne123!")

    async def offline_extraction(message, _history):
        return fallback_intent(message)

    monkeypatch.setattr("backend.routes.chat.extract_intent", offline_extraction)
    response = client.post(
        "/api/chat/message",
        headers=employee_headers,
        json={"message": "Who is my reporting manager?"},
    )

    assert response.status_code == 200
    assert "reporting manager is" in response.json()["reply"].lower()


def test_chat_ollama_status_reports_the_configured_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {"models": [{"name": chat_service.OLLAMA_MODEL}]}

    class FakeClient:
        def __init__(self, timeout: float) -> None:
            assert timeout <= 3

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args) -> None:
            return None

        async def get(self, url: str) -> FakeResponse:
            assert url.endswith("/api/tags")
            return FakeResponse()

    monkeypatch.setattr(chat_service.httpx, "AsyncClient", FakeClient)
    result = asyncio.run(chat_service.get_ollama_status())

    assert result.ollama_available is True
    assert result.model_available is True
    assert result.configured_model == chat_service.OLLAMA_MODEL


def _future_dates() -> tuple[date, date]:
    start = date.today() + timedelta(days=1)
    if start.year != (date.today() + timedelta(days=2)).year:
        start = date(start.year, 1, 1) + timedelta(days=1)
    return start, start + timedelta(days=1)


def test_hr_configures_backup_and_manager_activates_delegation(
    client: TestClient,
) -> None:
    hr_headers = login(client, "hr@example.com", "HumanResources123!")
    primary_headers = login(client, "manager.one@example.com", "ManagerOne123!")
    backup_headers = login(client, "manager.two@example.com", "ManagerTwo123!")
    employee_headers = login(client, "employee.one@example.com", "EmployeeOne123!")

    hr_employees = client.get("/api/hr/employees", headers=hr_headers)
    assert hr_employees.status_code == 200
    assert client.post("/api/hr/backup-assignments", headers=hr_headers, json={
        "manager_id": 1,
        "backup_manager_id": 2,
    }).status_code == 201

    start = date.today()
    end = start + timedelta(days=3)
    scheduled = client.post(
        "/api/hr/delegations",
        headers=hr_headers,
        json={
            "manager_id": 1,
            "backup_manager_id": 2,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
        },
    )
    assert scheduled.status_code == 201, scheduled.text
    delegation = scheduled.json()
    assert delegation["active"] is False

    activated = client.post(
        "/api/manager/delegations",
        headers=primary_headers,
        json={
            "manager_id": 1,
            "backup_manager_id": 2,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
        },
    )
    assert activated.status_code == 200, activated.text
    assert activated.json()["active"] is True
    assert activated.json()["activated_by_id"] == 1

    leave_start, leave_end = _future_dates()
    casual = next(
        item
        for item in client.get("/api/leave-types", headers=employee_headers).json()
        if item["code"] == "CASUAL"
    )
    submitted = client.post(
        "/api/leaves",
        headers=employee_headers,
        json={
            "leave_type_id": casual["id"],
            "start_date": leave_start.isoformat(),
            "end_date": leave_end.isoformat(),
            "reason": "Delegation workflow check",
        },
    )
    assert submitted.status_code == 201, submitted.text
    request_id = submitted.json()["id"]

    team = client.get("/api/leaves/team", headers=backup_headers)
    assert team.status_code == 200
    assert request_id in {item["id"] for item in team.json()}
    approved = client.put(
        f"/api/leaves/{request_id}/approve",
        headers=backup_headers,
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "MANAGER_APPROVED"
    assert client.get("/api/notifications", headers=backup_headers).status_code == 200


def test_chat_confirmation_is_explicit_and_idempotent(
    client: TestClient,
    monkeypatch,
) -> None:
    employee_headers = login(client, "employee.one@example.com", "EmployeeOne123!")
    start, end = _future_dates()

    async def fixed_extraction(_message, _history):
        return ChatIntentExtraction(
            intent=ChatIntent.APPLY_LEAVE,
            leave_type="Casual",
            start_date=start,
            end_date=end,
            reason="Prepared in chat",
        )

    monkeypatch.setattr("backend.routes.chat.extract_intent", fixed_extraction)
    draft = client.post(
        "/api/chat/message",
        headers=employee_headers,
        json={"message": "Please prepare two days of casual leave"},
    )
    assert draft.status_code == 200, draft.text
    body = draft.json()
    assert body["confirmation_id"]
    assert body["submitted_request_id"] is None

    confirmation = {
        "confirmation_id": body["confirmation_id"],
        "supporting_document_ids": [],
    }
    submitted = client.post(
        "/api/chat/confirm",
        headers=employee_headers,
        json=confirmation,
    )
    assert submitted.status_code == 200, submitted.text
    repeated = client.post(
        "/api/chat/confirm",
        headers=employee_headers,
        json=confirmation,
    )
    assert repeated.status_code == 200
    assert repeated.json()["submitted_request_id"] == submitted.json()["submitted_request_id"]

    with main.engine.connect() as connection:
        assert connection.execute(
            select(func.count(LeaveRequest.id)).where(
                LeaveRequest.submission_source == "CHATBOT"
            )
        ).scalar_one() == 1


def test_chat_draft_edit_is_validated_and_used_when_confirmed(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    employee_headers = login(client, "employee.one@example.com", "EmployeeOne123!")
    start, end = _future_dates()

    async def fixed_extraction(_message, _history):
        return ChatIntentExtraction(
            intent=ChatIntent.APPLY_LEAVE,
            leave_type="Casual",
            start_date=start,
            end_date=end,
            reason="Prepared in chat",
        )

    monkeypatch.setattr("backend.routes.chat.extract_intent", fixed_extraction)
    draft_response = client.post(
        "/api/chat/message",
        headers=employee_headers,
        json={"message": "Please prepare casual leave"},
    )
    assert draft_response.status_code == 200, draft_response.text
    draft = draft_response.json()
    application = draft["pending_application"]
    assert application["total_days"] > 0
    assert application["balance_deduction"] == application["total_days"]
    assert application["available_balance"] is not None
    assert application["reporting_manager"]
    assert application["policy_conditions"]

    leave_types = client.get("/api/leave-types", headers=employee_headers)
    casual = next(item for item in leave_types.json() if item["code"] == "CASUAL")
    edited_start = start + timedelta(days=1)
    edited_end = end + timedelta(days=1)
    edited = client.patch(
        "/api/chat/draft",
        headers=employee_headers,
        json={
            "confirmation_id": draft["confirmation_id"],
            "leave_type_id": casual["id"],
            "start_date": edited_start.isoformat(),
            "end_date": edited_end.isoformat(),
            "reason": "Updated after reviewing the request",
        },
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["pending_application"]["start_date"] == edited_start.isoformat()
    assert edited.json()["pending_application"]["reason"] == "Updated after reviewing the request"

    invalid_edit = client.patch(
        "/api/chat/draft",
        headers=employee_headers,
        json={
            "confirmation_id": draft["confirmation_id"],
            "leave_type_id": casual["id"],
            "start_date": "2000-01-01",
            "end_date": "2000-01-02",
            "reason": "This date should fail validation",
        },
    )
    assert invalid_edit.status_code == 422
    current = client.get("/api/chat/history", headers=employee_headers).json()
    assert current["pending_application"]["start_date"] == edited_start.isoformat()

    submitted = client.post(
        "/api/chat/confirm",
        headers=employee_headers,
        json={
            "confirmation_id": draft["confirmation_id"],
            "supporting_document_ids": [],
        },
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["submitted_request_id"]
    assert client.get("/api/chat/history", headers=employee_headers).json()[
        "pending_application"
    ] is None
    with Session(main.engine) as db:
        request = db.get(LeaveRequest, submitted.json()["submitted_request_id"])
        assert request is not None
        assert request.start_date == edited_start
        assert request.reason == "Updated after reviewing the request"


def test_chat_fallback_collects_application_details_without_ollama(
    client: TestClient,
    monkeypatch,
) -> None:
    employee_headers = login(client, "employee.one@example.com", "EmployeeOne123!")

    async def offline_extraction(message, _history):
        return fallback_intent(message)

    monkeypatch.setattr("backend.routes.chat.extract_intent", offline_extraction)
    start = client.post(
        "/api/chat/message",
        headers=employee_headers,
        json={"message": "I want to apply for leave"},
    )
    assert start.status_code == 200
    assert start.json()["pending_application"]["ready_to_submit"] is False
    assert "leave category" in start.json()["pending_application"]["missing_fields"]

    category = client.post(
        "/api/chat/message",
        headers=employee_headers,
        json={"message": "Sick leave"},
    )
    assert category.status_code == 200
    assert category.json()["pending_application"]["leave_type"] == "Sick"

    dates = _future_dates()
    date_response = client.post(
        "/api/chat/message",
        headers=employee_headers,
        json={"message": f"{dates[0].isoformat()} to {dates[1].isoformat()}"},
    )
    assert date_response.status_code == 200
    assert "reason" in date_response.json()["pending_application"]["missing_fields"]

    ready = client.post(
        "/api/chat/message",
        headers=employee_headers,
        json={"message": "Reason is a seasonal flu"},
    )
    assert ready.status_code == 200
    assert ready.json()["pending_application"]["ready_to_submit"] is True
    assert ready.json()["confirmation_id"]

    submitted = client.post(
        "/api/chat/confirm",
        headers=employee_headers,
        json={
            "confirmation_id": ready.json()["confirmation_id"],
            "supporting_document_ids": [],
        },
    )
    assert submitted.status_code == 200, submitted.text


def test_chat_reports_leave_balances_by_policy_and_requested_year(
    client: TestClient,
    monkeypatch,
) -> None:
    employee_headers = login(client, "employee.one@example.com", "EmployeeOne123!")

    async def offline_extraction(message, _history):
        return fallback_intent(message)

    monkeypatch.setattr("backend.routes.chat.extract_intent", offline_extraction)
    year = date.today().year
    response = client.post(
        "/api/chat/message",
        headers=employee_headers,
        json={"message": f"Show my leave balances for {year}"},
    )
    assert response.status_code == 200
    reply = response.json()["reply"]
    assert f"{year} calendar-year leave balances" in reply
    assert "Casual" in reply
    assert "Sick" in reply


def test_clearing_chat_removes_messages_and_unsubmitted_draft(
    client: TestClient,
    monkeypatch,
) -> None:
    employee_headers = login(client, "employee.one@example.com", "EmployeeOne123!")

    async def offline_extraction(message, _history):
        return fallback_intent(message)

    monkeypatch.setattr("backend.routes.chat.extract_intent", offline_extraction)
    started = client.post(
        "/api/chat/message",
        headers=employee_headers,
        json={"message": "I want to apply for leave"},
    )
    assert started.status_code == 200
    assert started.json()["pending_application"]["ready_to_submit"] is False

    cleared = client.post("/api/chat/clear", headers=employee_headers)
    assert cleared.status_code == 200
    assert cleared.json()["messages"] == []
    assert cleared.json()["pending_application"] is None

    history = client.get("/api/chat/history", headers=employee_headers)
    assert history.status_code == 200
    assert history.json()["messages"] == []
    assert history.json()["pending_application"] is None


def test_chat_history_retains_complete_conversation_for_export() -> None:
    messages = [
        {"role": "user" if index % 2 == 0 else "assistant", "content": str(index)}
        for index in range(24)
    ]
    assert load_messages(json.dumps(messages)) == messages


def test_chat_requires_documents_in_chat_before_confirming(
    client: TestClient,
    monkeypatch,
    tmp_path,
) -> None:
    employee_headers = login(client, "employee.one@example.com", "EmployeeOne123!")
    monkeypatch.setattr("backend.routes.documents.DOCUMENT_STORAGE_DIR", tmp_path)
    with Session(main.engine) as db:
        policy = db.scalar(select(LeaveType).where(LeaveType.code == "SICK"))
        policy.requires_document = True
        policy.documentation_threshold_days = 3
        db.commit()
        policy_id = policy.id
    start = _future_dates()[0]
    end = start + timedelta(days=2)

    async def sick_leave_extraction(_message, _history):
        raise AssertionError("A clear leave application should not need Ollama.")

    monkeypatch.setattr("backend.routes.chat.extract_intent", sick_leave_extraction)
    draft = client.post(
        "/api/chat/message",
        headers=employee_headers,
        json={
            "message": (
                f"I need sick leave from {start.isoformat()} to {end.isoformat()} "
                "because seasonal flu"
            )
        },
    )
    assert draft.status_code == 200, draft.text
    assert draft.json()["pending_application"]["requires_document"] is True
    assert "Attach it here in chat" in draft.json()["reply"]

    confirmation = {
        "confirmation_id": draft.json()["confirmation_id"],
        "supporting_document_ids": [],
    }
    without_document = client.post(
        "/api/chat/confirm",
        headers=employee_headers,
        json=confirmation,
    )
    assert without_document.status_code == 422

    upload = client.post(
        "/api/documents/upload",
        headers=employee_headers,
        files={"file": ("medical-proof.pdf", b"%PDF-1.7\nproof", "application/pdf")},
    )
    assert upload.status_code == 201, upload.text
    confirmation["supporting_document_ids"] = [upload.json()["id"]]
    submitted = client.post(
        "/api/chat/confirm",
        headers=employee_headers,
        json=confirmation,
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["submitted_request_id"]
    with Session(main.engine) as db:
        assert db.get(LeaveType, policy_id).requires_document is True


def test_hr_rejection_restores_manager_approved_balance(
    client: TestClient,
) -> None:
    employee_headers = login(client, "employee.one@example.com", "EmployeeOne123!")
    manager_headers = login(client, "manager.one@example.com", "ManagerOne123!")
    hr_headers = login(client, "hr@example.com", "HumanResources123!")
    start, end = _future_dates()
    policy = next(
        item
        for item in client.get("/api/leave-types", headers=employee_headers).json()
        if item["code"] == "CASUAL"
    )
    request = client.post(
        "/api/leaves",
        headers=employee_headers,
        json={
            "leave_type_id": policy["id"],
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "reason": "HR rejection restoration",
        },
    )
    assert request.status_code == 201, request.text
    request_id = request.json()["id"]
    approved = client.put(
        f"/api/leaves/{request_id}/approve",
        headers=manager_headers,
    )
    assert approved.status_code == 200
    assert approved.json()["balance_deducted"] == 2
    rejected = client.put(
        f"/api/hr/leaves/{request_id}/reject",
        headers=hr_headers,
        json={"reason": "Policy review requires changes"},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "HR_REJECTED"
    assert rejected.json()["hr_rejection_reason"] == "Policy review requires changes"
    history = client.get("/api/leaves/my", headers=employee_headers).json()
    assert history[0]["status"] == "HR_REJECTED"
    hr_name = client.get("/api/me", headers=hr_headers).json()["name"]
    assert history[0]["hr_reviewer_name"] == hr_name
    balances = client.get("/api/leave-balance", headers=employee_headers).json()["balances"]
    period = next(item for item in balances if item["period_start"].startswith(str(start.year)))
    assert period["used_leaves"] == 0


def test_hr_can_revoke_an_active_session_and_csrf_is_required(
    client: TestClient,
) -> None:
    employee_headers = login(client, "employee.one@example.com", "EmployeeOne123!")
    hr_headers = login(client, "hr@example.com", "HumanResources123!")
    sessions = client.get("/api/hr/sessions", headers=hr_headers)
    assert sessions.status_code == 200
    employee_session = next(
        item for item in sessions.json()
        if item["user_id"] == 3
    )
    revoked = client.post(
        f"/api/hr/sessions/{employee_session['session_id']}/revoke",
        headers=hr_headers,
        json={"reason": "Test revocation"},
    )
    assert revoked.status_code == 200
    assert client.get("/api/me", headers=employee_headers).status_code == 401
    assert client.post(
        "/api/hr/sessions/not-a-session/revoke",
        headers={"Cookie": hr_headers["Cookie"]},
        json={"reason": "Missing CSRF test"},
    ).status_code == 403


def test_uploads_are_type_checked_private_and_size_limited(
    client: TestClient,
    monkeypatch,
    tmp_path,
) -> None:
    employee_headers = login(client, "employee.one@example.com", "EmployeeOne123!")
    monkeypatch.setattr("backend.routes.documents.DOCUMENT_STORAGE_DIR", tmp_path)
    uploaded = client.post(
        "/api/documents/upload",
        headers=employee_headers,
        files={"file": ("proof.pdf", b"%PDF-1.7\nprivate test document", "application/pdf")},
    )
    assert uploaded.status_code == 201, uploaded.text
    document = uploaded.json()
    assert "storage_key" not in document
    download = client.get(
        f"/api/documents/{document['id']}/download",
        headers=employee_headers,
    )
    assert download.status_code == 200
    assert download.content.startswith(b"%PDF-")

    other_employee = login(client, "employee.two@example.com", "EmployeeTwo123!")
    assert client.get(
        f"/api/documents/{document['id']}/download",
        headers=other_employee,
    ).status_code == 404

    mismatched = client.post(
        "/api/documents/upload",
        headers=employee_headers,
        files={"file": ("not-a-pdf.pdf", b"not a pdf", "application/pdf")},
    )
    assert mismatched.status_code == 415

    monkeypatch.setattr("backend.routes.documents.MAX_DOCUMENT_SIZE_BYTES", 8)
    oversized = client.post(
        "/api/documents/upload",
        headers=employee_headers,
        files={"file": ("large.pdf", b"%PDF-1.7\nlarge payload", "application/pdf")},
    )
    assert oversized.status_code == 413


def test_required_document_is_attached_and_visible_to_assigned_manager(
    client: TestClient,
    monkeypatch,
    tmp_path,
) -> None:
    hr_headers = login(client, "hr@example.com", "HumanResources123!")
    employee_headers = login(client, "employee.one@example.com", "EmployeeOne123!")
    monkeypatch.setattr("backend.routes.documents.DOCUMENT_STORAGE_DIR", tmp_path)
    policy_response = client.post(
        "/api/hr/leave-policies",
        headers=hr_headers,
        json={
            "name": "Documented Leave",
            "code": "DOCUMENTED",
            "annual_entitlement": 10,
            "balance_pool_key": "DOCUMENTED",
            "requires_document": True,
            "retrospective_allowed": True,
        },
    )
    assert policy_response.status_code == 201, policy_response.text
    policy_id = policy_response.json()["id"]
    start, end = _future_dates()
    year = start.year
    balance = client.put(
        "/api/hr/employees/3/leave-balances",
        headers=hr_headers,
        json={
            "leave_type_id": policy_id,
            "total_leaves": 10,
            "period_start": date(year, 1, 1).isoformat(),
            "period_end": date(year, 12, 31).isoformat(),
        },
    )
    assert balance.status_code == 200, balance.text
    overlapping_balance = client.put(
        "/api/hr/employees/3/leave-balances",
        headers=hr_headers,
        json={
            "leave_type_id": policy_id,
            "total_leaves": 5,
            "period_start": date(year, 7, 1).isoformat(),
            "period_end": date(year + 1, 6, 30).isoformat(),
        },
    )
    assert overlapping_balance.status_code == 409
    uploaded = client.post(
        "/api/documents/upload",
        headers=employee_headers,
        files={"file": ("proof.pdf", b"%PDF-1.7\nproof", "application/pdf")},
    )
    assert uploaded.status_code == 201, uploaded.text
    document_id = uploaded.json()["id"]
    without_document = client.post(
        "/api/leaves",
        headers=employee_headers,
        json={
            "leave_type_id": policy_id,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "reason": "Document is required",
        },
    )
    assert without_document.status_code == 422
    submitted = client.post(
        "/api/leaves",
        headers=employee_headers,
        json={
            "leave_type_id": policy_id,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "reason": "Document is required",
            "supporting_document_ids": [document_id],
        },
    )
    assert submitted.status_code == 201, submitted.text
    with main.engine.connect() as connection:
        assert connection.execute(
            select(LeaveDocument.leave_request_id).where(LeaveDocument.id == document_id)
        ).scalar_one() == submitted.json()["id"]
    manager_headers = login(client, "manager.one@example.com", "ManagerOne123!")
    manager_download = client.get(
        f"/api/documents/{document_id}/download",
        headers=manager_headers,
    )
    assert manager_download.status_code == 200
