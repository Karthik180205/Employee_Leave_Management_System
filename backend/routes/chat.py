import json
import re
import secrets
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.auth import get_current_session, require_role
from backend.database import get_db
from backend.models import (
    ChatConversation,
    LeaveBalance,
    LeaveRequest,
    LeaveStatus,
    LeaveType,
    User,
    UserRole,
    UserSession,
)
from backend.schemas import (
    ChatConfirmRequest,
    ChatDraftUpdate,
    ChatIntent,
    ChatIntentExtraction,
    ChatMessageRequest,
    ChatResponse,
    ChatServiceStatus,
    LeaveRequestCreate,
)
from backend.services.chat_service import (
    extract_intent,
    fallback_intent,
    get_ollama_status,
    load_messages,
)
from backend.services.leave_service import (
    ValidatedLeave,
    submit_leave_request,
    validate_leave_submission,
)
from backend.services.policy_service import business_today

router = APIRouter(tags=["employee assistant"])
EmployeeUser = Annotated[User, Depends(require_role(UserRole.EMPLOYEE))]
CurrentSession = Annotated[UserSession, Depends(get_current_session)]
DatabaseSession = Annotated[Session, Depends(get_db)]


def _conversation(
    db: Session,
    user: User,
    session_record: UserSession,
) -> ChatConversation:
    conversation = db.scalar(
        select(ChatConversation).where(
            ChatConversation.user_session_id == session_record.id,
            ChatConversation.user_id == user.id,
        )
    )
    if conversation is None:
        conversation = ChatConversation(
            user_id=user.id,
            user_session_id=session_record.id,
            messages_json="[]",
        )
        db.add(conversation)
        db.commit()
        db.refresh(conversation)
    return conversation


def _format_balances(db: Session, user: User, year: int | None = None) -> str:
    selected_year = year or business_today().year
    year_start = date(selected_year, 1, 1)
    year_end = date(selected_year, 12, 31)
    policies = db.scalars(
        select(LeaveType)
        .where(LeaveType.active.is_(True))
        .order_by(LeaveType.name)
    ).all()
    details = []
    for policy in policies:
        if not policy.balance_deduction:
            if policy.entitlement_type == "UNPAID":
                details.append(f"{policy.name}: no annual balance cap")
            continue
        balance = db.scalar(
            select(LeaveBalance).where(
                LeaveBalance.user_id == user.id,
                LeaveBalance.pool_key == policy.balance_pool_key,
                LeaveBalance.period_start <= year_start,
                LeaveBalance.period_end >= year_end,
            )
        )
        if balance is None:
            if policy.entitlement_type == "ELIGIBILITY":
                details.append(f"{policy.name}: requires HR eligibility and an assigned balance")
            else:
                details.append(f"{policy.name}: no {selected_year} balance assigned")
            continue
        details.append(
            f"{policy.name}: {balance.total_leaves - balance.used_leaves} of "
            f"{balance.total_leaves} days available ({balance.used_leaves} used)"
        )
    if not details:
        return f"No {selected_year} leave policies are currently available."
    return f"{selected_year} calendar-year leave balances: " + "; ".join(details)


def _match_policy(db: Session, query: str | None) -> LeaveType | None:
    if not query:
        return None
    cleaned = query.strip().casefold()
    policies = db.scalars(select(LeaveType).where(LeaveType.active.is_(True))).all()
    exact_matches = [
        policy
        for policy in policies
        if cleaned in {policy.code.casefold(), policy.name.casefold()}
    ]
    if len(exact_matches) == 1:
        return exact_matches[0]
    matches = [
        policy
        for policy in policies
        if re.search(rf"(?<!\w){re.escape(cleaned)}(?!\w)", policy.name.casefold())
    ]
    return matches[0] if len(matches) == 1 else None


def _policy_mentioned(db: Session, message: str) -> LeaveType | None:
    words = {
        "PAID": ("paid", "annual"),
        "LOSS_OF_PAY": ("unpaid", "loss of pay"),
        "MATERNITY": ("maternity",),
        "CASUAL": ("casual",),
        "SICK": ("sick",),
    }
    lowered = message.casefold()
    for code, aliases in words.items():
        if any(
            re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", lowered)
            for alias in aliases
        ):
            policy = db.scalar(
                select(LeaveType).where(
                    LeaveType.code == code,
                    LeaveType.active.is_(True),
                )
            )
            if policy is not None:
                return policy
    return None


def _policy_summary(policy: LeaveType) -> str:
    details = [
        f"{policy.name}: {policy.description or 'No description provided.'}",
        f"Entitlement type: {policy.entitlement_type.lower()}.",
    ]
    if policy.annual_entitlement is not None:
        details.append(f"Annual entitlement: {policy.annual_entitlement} days.")
    if policy.max_days_per_request is not None:
        details.append(
            f"Maximum per request: {policy.max_days_per_request} days."
        )
    if policy.minimum_advance_working_days:
        details.append(
            f"Apply at least {policy.minimum_advance_working_days} working days ahead."
        )
    if policy.minimum_service_days is not None:
        details.append(
            f"Minimum service required: {policy.minimum_service_days} days."
        )
    if policy.eligibility_criteria:
        details.append(f"Eligibility: {policy.eligibility_criteria}")
    details.append(
        "Weekend days are counted."
        if policy.count_weekends
        else "Weekend days are excluded."
    )
    details.append(
        "Configured holidays are counted."
        if policy.count_holidays
        else "Configured holidays are excluded."
    )
    if not policy.retrospective_allowed:
        details.append("Retrospective requests are not allowed.")
    if policy.entitlement_type == "UNPAID":
        details.append("There is no annual balance cap.")
    if policy.requires_document:
        threshold = policy.documentation_threshold_days
        requirement = (
            f"Supporting documentation is required for requests of {threshold} or more days."
            if threshold
            else "Supporting documentation is required."
        )
        details.append(requirement)
    return " ".join(details)


def _make_leave_draft(
    db: Session,
    user: User,
    state: dict,
) -> tuple[LeaveRequestCreate | None, str, ValidatedLeave | None]:
    policy_id = state.get("leave_type_id")
    policy = db.get(LeaveType, policy_id) if policy_id is not None else None
    if policy is not None and not policy.active:
        policy = None
    if policy is None:
        names = ", ".join(
            db.scalars(
                select(LeaveType.name)
                .where(LeaveType.active.is_(True))
                .order_by(LeaveType.name)
            ).all()
        )
        return None, f"Which leave category do you need? Available options: {names}.", None
    if not state.get("start_date") or not state.get("end_date"):
        return (
            None,
            "What are the exact start and end dates? You can use YYYY-MM-DD.",
            None,
        )
    if not state.get("reason"):
        return None, "What reason should I include in the request?", None
    payload = LeaveRequestCreate(
        leave_type_id=policy.id,
        start_date=state["start_date"],
        end_date=state["end_date"],
        reason=state["reason"],
    )
    try:
        validated = validate_leave_submission(
            db,
            user,
            payload,
            allow_missing_document=True,
        )
    except HTTPException as error:
        return None, str(error.detail), None
    return payload, "Ready to review.", validated


def _application_summary(
    db: Session,
    user: User,
    payload: LeaveRequestCreate,
    validated: ValidatedLeave,
) -> dict:
    manager = db.get(User, user.manager_id) if user.manager_id else None
    balance = validated.balance
    event_entitlement = validated.event_entitlement
    return {
        "ready_to_submit": True,
        "leave_type_id": validated.policy.id,
        "leave_type": validated.policy.name,
        "start_date": payload.start_date.isoformat(),
        "end_date": payload.end_date.isoformat(),
        "total_days": validated.total_days,
        "reason": payload.reason,
        "requires_document": validated.requires_document,
        "available_balance": (
            balance.total_leaves - balance.used_leaves
            if balance is not None
            else None
        ),
        "projected_balance": (
            balance.total_leaves - balance.used_leaves - validated.total_days
            if balance is not None
            else None
        ),
        "balance_deduction": (
            validated.total_days if validated.policy.balance_deduction else 0
        ),
        "available_event_entitlement": (
            event_entitlement.granted_days - event_entitlement.used_days
            if event_entitlement is not None
            else None
        ),
        "projected_event_entitlement": (
            event_entitlement.granted_days
            - event_entitlement.used_days
            - validated.total_days
            if event_entitlement is not None
            else None
        ),
        "event_entitlement_deduction": (
            validated.total_days if event_entitlement is not None else 0
        ),
        "reporting_manager": manager.name if manager is not None else None,
        "policy_conditions": _policy_summary(validated.policy),
    }


def _collecting_application(db: Session, state: dict) -> dict:
    policy_id = state.get("leave_type_id")
    policy = db.get(LeaveType, policy_id) if policy_id is not None else None
    if policy is not None and not policy.active:
        policy = None
    missing = []
    if policy is None:
        missing.append("leave category")
    if not state.get("start_date"):
        missing.append("start date")
    if not state.get("end_date"):
        missing.append("end date")
    if not state.get("reason"):
        missing.append("reason")
    return {
        "ready_to_submit": False,
        "leave_type": policy.name if policy else None,
        "start_date": state.get("start_date"),
        "end_date": state.get("end_date"),
        "reason": state.get("reason"),
        "missing_fields": missing,
        "requires_document": False,
    }


def _saved_pending_application(
    db: Session,
    conversation: ChatConversation,
) -> dict | None:
    if conversation.submitted_request_id is not None:
        return None
    if not conversation.draft_json:
        return None
    saved = json.loads(conversation.draft_json)
    if saved.get("mode") == "collecting":
        return _collecting_application(db, saved)
    if not conversation.confirmation_id:
        return None
    policy = db.get(LeaveType, saved.get("leave_type_id"))
    if policy is None:
        return None
    application = {
        "ready_to_submit": True,
        "leave_type_id": policy.id,
        "leave_type": policy.name,
        "start_date": saved["start_date"],
        "end_date": saved["end_date"],
        "reason": saved["reason"],
        "requires_document": bool(
            saved.get("requires_document", policy.requires_document)
        ),
    }
    for field in (
        "total_days",
        "available_balance",
        "projected_balance",
        "balance_deduction",
        "available_event_entitlement",
        "projected_event_entitlement",
        "event_entitlement_deduction",
        "reporting_manager",
        "policy_conditions",
    ):
        if field in saved:
            application[field] = saved[field]
    return application


def _request_data(leave_request: LeaveRequest) -> dict:
    return {
        "id": leave_request.id,
        "status": leave_request.status,
        "start_date": leave_request.start_date.isoformat(),
        "end_date": leave_request.end_date.isoformat(),
        "total_days": leave_request.total_days,
    }


def _update_application_state(
    db: Session,
    extracted: ChatIntentExtraction,
    message: str,
    existing: dict | None,
) -> dict:
    fallback = fallback_intent(message)
    state = (
        dict(existing)
        if existing and existing.get("mode") == "collecting"
        else {"mode": "collecting"}
    )
    policy = _policy_mentioned(db, message)
    if policy is None:
        policy = _match_policy(db, extracted.leave_type or fallback.leave_type)
    if policy is not None:
        state["leave_type_id"] = policy.id
    if fallback.start_date and fallback.end_date:
        state["start_date"] = fallback.start_date.isoformat()
        state["end_date"] = fallback.end_date.isoformat()
    elif fallback.start_date:
        if state.get("start_date") and not state.get("end_date"):
            state["end_date"] = fallback.start_date.isoformat()
        else:
            state["start_date"] = fallback.start_date.isoformat()
    else:
        for field in ("start_date", "end_date"):
            value = getattr(extracted, field)
            if value is not None:
                state[field] = value.isoformat()
    reason = fallback.reason or extracted.reason
    if (
        reason is None
        and existing
        and existing.get("mode") == "collecting"
        and existing.get("leave_type_id")
        and existing.get("start_date")
        and existing.get("end_date")
        and not existing.get("reason")
    ):
        reason = message.strip()
    if reason:
        state["reason"] = reason
    return state


def _requested_year(message: str) -> int | None:
    match = re.search(r"\b(20\d{2})\b", message)
    return int(match.group(1)) if match else None


@router.get("/chat/status", response_model=ChatServiceStatus)
async def chat_service_status(user: EmployeeUser) -> ChatServiceStatus:
    return await get_ollama_status()


@router.get("/chat/history", response_model=ChatResponse)
def get_chat_history(
    user: EmployeeUser,
    session_record: CurrentSession,
    db: DatabaseSession,
) -> ChatResponse:
    conversation = _conversation(db, user, session_record)
    messages = load_messages(conversation.messages_json)
    return ChatResponse(
        conversation_id=conversation.id,
        reply="",
        intent=ChatIntent.UNKNOWN,
        pending_application=_saved_pending_application(db, conversation),
        confirmation_id=conversation.confirmation_id,
        submitted_request_id=conversation.submitted_request_id,
        messages=messages,
    )


@router.post("/chat/clear", response_model=ChatResponse)
def clear_chat_history(
    user: EmployeeUser,
    session_record: CurrentSession,
    db: DatabaseSession,
) -> ChatResponse:
    conversation = _conversation(db, user, session_record)
    conversation.messages_json = "[]"
    conversation.draft_json = None
    conversation.confirmation_id = None
    conversation.submitted_request_id = None
    db.commit()
    return ChatResponse(
        conversation_id=conversation.id,
        reply="",
        intent=ChatIntent.UNKNOWN,
        messages=[],
    )


@router.post("/chat/message", response_model=ChatResponse)
async def send_chat_message(
    payload: ChatMessageRequest,
    user: EmployeeUser,
    session_record: CurrentSession,
    db: DatabaseSession,
) -> ChatResponse:
    conversation = _conversation(db, user, session_record)
    history = load_messages(conversation.messages_json)
    existing_state = (
        json.loads(conversation.draft_json)
        if conversation.draft_json
        else None
    )
    local_extraction = fallback_intent(payload.message)
    collecting = bool(existing_state and existing_state.get("mode") == "collecting")
    if local_extraction.intent != ChatIntent.GENERAL_HELP or collecting:
        extraction = local_extraction
    else:
        extraction = await extract_intent(payload.message, history)
    reply: str
    pending_application = None
    confirmation_id = None
    intent = extraction.intent
    if collecting and intent not in {
        ChatIntent.CHECK_LEAVE_BALANCE,
        ChatIntent.CHECK_LEAVE_STATUS,
        ChatIntent.CHECK_PENDING_LEAVES,
        ChatIntent.CHECK_UPCOMING_LEAVES,
        ChatIntent.GET_REPORTING_MANAGER,
        ChatIntent.GET_LEAVE_POLICY,
        ChatIntent.LIST_LEAVE_TYPES,
        ChatIntent.CANCEL_APPLICATION,
    }:
        intent = ChatIntent.APPLY_LEAVE
    if intent == ChatIntent.CHECK_LEAVE_BALANCE:
        reply = _format_balances(db, user, _requested_year(payload.message))
    elif intent == ChatIntent.LIST_LEAVE_TYPES:
        policies = db.scalars(
            select(LeaveType)
            .where(LeaveType.active.is_(True))
            .order_by(LeaveType.name)
        ).all()
        reply = "Available leave types: " + ", ".join(
            policy.name for policy in policies
        )
    elif intent == ChatIntent.GET_LEAVE_POLICY:
        policy = _match_policy(db, extraction.leave_type)
        reply = (
            _policy_summary(policy)
            if policy is not None
            else "Tell me the exact leave type or code so I can look up its policy."
        )
    elif intent == ChatIntent.CHECK_LEAVE_STATUS:
        requests = db.scalars(
            select(LeaveRequest)
            .where(LeaveRequest.user_id == user.id)
            .order_by(LeaveRequest.created_at.desc(), LeaveRequest.id.desc())
            .limit(5)
        ).all()
        reply = (
            "Your recent requests: "
            + "; ".join(
                f"#{item.id} {item.status.replace('_', ' ').lower()} "
                f"({item.start_date} to {item.end_date})"
                for item in requests
            )
            if requests
            else "You have not submitted any leave requests."
        )
    elif intent in {
        ChatIntent.CHECK_PENDING_LEAVES,
        ChatIntent.CHECK_UPCOMING_LEAVES,
    }:
        statement = (
            select(LeaveRequest)
            .where(
                LeaveRequest.user_id == user.id,
                LeaveRequest.status.in_(
                    [LeaveStatus.PENDING.value, LeaveStatus.MANAGER_APPROVED.value]
                ),
                LeaveRequest.start_date >= business_today(),
            )
            .order_by(LeaveRequest.start_date, LeaveRequest.id)
        )
        if intent == ChatIntent.CHECK_PENDING_LEAVES:
            statement = statement.where(LeaveRequest.status == LeaveStatus.PENDING.value)
        requests = db.scalars(statement).all()
        reply = (
            ("Your pending leave requests: " if intent == ChatIntent.CHECK_PENDING_LEAVES else "Your upcoming leave: ")
            + "; ".join(
                f"#{item.id} {item.status.replace('_', ' ').lower()} "
                f"({item.start_date} to {item.end_date})"
                for item in requests
            )
            if requests
            else (
                "You have no upcoming pending leave requests."
                if intent == ChatIntent.CHECK_PENDING_LEAVES
                else "You have no upcoming pending or approved leave requests."
            )
        )
    elif intent == ChatIntent.GET_REPORTING_MANAGER:
        manager = db.get(User, user.manager_id) if user.manager_id else None
        reply = (
            f"Your reporting manager is {manager.name}."
            if manager is not None
            else "No reporting manager is currently assigned to your profile."
        )
    elif intent == ChatIntent.APPLY_LEAVE:
        state = _update_application_state(
            db,
            extraction,
            payload.message,
            existing_state,
        )
        draft, reply, validated = _make_leave_draft(db, user, state)
        if draft is not None:
            assert validated is not None
            pending_application = _application_summary(db, user, draft, validated)
            confirmation_id = secrets.token_urlsafe(24)
            conversation.draft_json = json.dumps(
                {
                    "leave_type_id": draft.leave_type_id,
                    "start_date": draft.start_date.isoformat(),
                    "end_date": draft.end_date.isoformat(),
                    "reason": draft.reason,
                    **pending_application,
                }
            )
            conversation.confirmation_id = confirmation_id
            conversation.submitted_request_id = None
            reply = (
                "Please review the request below. "
                "I will submit it only after you confirm."
            )
            if pending_application["requires_document"]:
                reply += (
                    " This request needs supporting documentation. "
                    "Attach it here in chat before confirming."
                )
        else:
            conversation.draft_json = json.dumps(state)
            conversation.confirmation_id = None
            conversation.submitted_request_id = None
            pending_application = _collecting_application(db, state)
    elif intent == ChatIntent.CANCEL_APPLICATION:
        conversation.draft_json = None
        conversation.confirmation_id = None
        conversation.submitted_request_id = None
        reply = "The pending chat leave request has been cancelled."
    elif intent == ChatIntent.CONFIRM_APPLICATION:
        reply = "Use the explicit Confirm button on the displayed draft to submit it."
    else:
        reply = (
            "I can show leave balances, policies, and request status, or prepare a leave "
            "request for your review. Use the application form to upload documents."
        )

    history.extend(
        [
            {"role": "user", "content": payload.message},
            {"role": "assistant", "content": reply},
        ]
    )
    conversation.messages_json = json.dumps(history)
    db.commit()
    if pending_application is None:
        pending_application = _saved_pending_application(db, conversation)
    if (
        confirmation_id is None
        and pending_application is not None
        and pending_application.get("ready_to_submit")
    ):
        confirmation_id = conversation.confirmation_id
    return ChatResponse(
        conversation_id=conversation.id,
        reply=reply,
        intent=intent,
        pending_application=pending_application,
        confirmation_id=confirmation_id,
    )


@router.patch("/chat/draft", response_model=ChatResponse)
def update_chat_draft(
    payload: ChatDraftUpdate,
    user: EmployeeUser,
    session_record: CurrentSession,
    db: DatabaseSession,
) -> ChatResponse:
    conversation = _conversation(db, user, session_record)
    if (
        conversation.confirmation_id != payload.confirmation_id
        or conversation.submitted_request_id is not None
        or not conversation.draft_json
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This draft is no longer active. Review the current request.",
        )

    draft_state = json.loads(conversation.draft_json)
    if draft_state.get("mode") == "collecting":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Complete the missing request details before editing the draft.",
        )

    request_payload = LeaveRequestCreate(
        leave_type_id=payload.leave_type_id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        reason=payload.reason,
    )
    validated = validate_leave_submission(
        db,
        user,
        request_payload,
        allow_missing_document=True,
    )
    application = _application_summary(db, user, request_payload, validated)
    conversation.draft_json = json.dumps(application)
    history = load_messages(conversation.messages_json)
    reply = "Draft updated and revalidated. Review the changes before submitting."
    history.append({"role": "assistant", "content": reply})
    conversation.messages_json = json.dumps(history[-20:])
    db.commit()
    return ChatResponse(
        conversation_id=conversation.id,
        reply=reply,
        intent=ChatIntent.APPLY_LEAVE,
        pending_application=application,
        confirmation_id=conversation.confirmation_id,
        messages=history,
    )


@router.post("/chat/cancel", response_model=ChatResponse)
def cancel_chat_draft(
    user: EmployeeUser,
    session_record: CurrentSession,
    db: DatabaseSession,
) -> ChatResponse:
    conversation = _conversation(db, user, session_record)
    conversation.draft_json = None
    conversation.confirmation_id = None
    conversation.submitted_request_id = None
    reply = "The pending chat leave request has been cancelled."
    history = load_messages(conversation.messages_json)
    history.append({"role": "assistant", "content": reply})
    conversation.messages_json = json.dumps(history[-20:])
    db.commit()
    return ChatResponse(
        conversation_id=conversation.id,
        reply=reply,
        intent=ChatIntent.CANCEL_APPLICATION,
    )


@router.post("/chat/confirm", response_model=ChatResponse)
def confirm_chat_leave_request(
    payload: ChatConfirmRequest,
    user: EmployeeUser,
    session_record: CurrentSession,
    db: DatabaseSession,
) -> ChatResponse:
    conversation = _conversation(db, user, session_record)
    if conversation.confirmation_id != payload.confirmation_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This confirmation is no longer active. Review the current draft.",
        )
    if conversation.submitted_request_id is not None:
        leave_request = db.scalar(
            select(LeaveRequest)
            .options(joinedload(LeaveRequest.leave_type))
            .where(LeaveRequest.id == conversation.submitted_request_id)
        )
        if leave_request is not None:
            return ChatResponse(
                conversation_id=conversation.id,
                reply=f"Request #{leave_request.id} was already submitted.",
                intent=ChatIntent.CONFIRM_APPLICATION,
                submitted_request_id=leave_request.id,
                submitted_status=LeaveStatus(leave_request.status),
            )
    if not conversation.draft_json:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="There is no pending chat leave request to confirm.",
        )
    draft = json.loads(conversation.draft_json)
    request_payload = LeaveRequestCreate(
        leave_type_id=draft["leave_type_id"],
        start_date=draft["start_date"],
        end_date=draft["end_date"],
        reason=draft["reason"],
        supporting_document_ids=payload.supporting_document_ids,
    )
    leave_request = submit_leave_request(
        db,
        user,
        request_payload,
        submission_source="CHATBOT",
        idempotency_key=conversation.confirmation_id,
    )
    conversation.submitted_request_id = leave_request.id
    history = load_messages(conversation.messages_json)
    reply = f"Leave request #{leave_request.id} submitted for manager review."
    history.append({"role": "assistant", "content": reply})
    conversation.messages_json = json.dumps(history[-20:])
    db.commit()
    return ChatResponse(
        conversation_id=conversation.id,
        reply=reply,
        intent=ChatIntent.CONFIRM_APPLICATION,
        submitted_request_id=leave_request.id,
        submitted_status=LeaveStatus(leave_request.status),
    )
