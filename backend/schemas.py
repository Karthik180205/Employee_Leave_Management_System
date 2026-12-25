from datetime import date, datetime, timezone
from enum import Enum

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_serializer,
    field_validator,
    model_validator,
)

from backend.models import LeaveStatus, UserRole
from backend.models import FeedbackCategory, FeedbackStatus


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=8, max_length=256)


class UserResponse(BaseModel):
    id: int
    name: str
    email: EmailStr
    role: UserRole
    manager_id: int | None = None

    model_config = ConfigDict(from_attributes=True)


class EmployeeProfileResponse(BaseModel):
    user: UserResponse
    manager_name: str | None
    backup_manager_name: str | None
    active_delegation_end: date | None


class LoginResponse(BaseModel):
    expires_in: int
    user: UserResponse


class SessionResponse(BaseModel):
    user: UserResponse
    expires_at: datetime


class LeaveTypeResponse(BaseModel):
    id: int
    name: str
    code: str
    description: str
    annual_entitlement: int | None
    max_days_per_request: int | None
    minimum_advance_working_days: int
    minimum_service_days: int | None
    paid: bool
    eligibility_criteria: str | None
    requires_document: bool
    documentation_threshold_days: int | None
    retrospective_allowed: bool
    carry_forward_allowed: bool
    maximum_carry_forward_days: int | None
    accrues_over_time: bool
    balance_deduction: bool
    entitlement_type: str
    count_weekends: bool
    count_holidays: bool
    balance_pool_key: str | None
    event_limit_per_year: int | None
    active: bool

    model_config = ConfigDict(from_attributes=True)


class LeaveTypeCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Z0-9_]+$")
    description: str = Field(default="", max_length=4000)
    annual_entitlement: int | None = Field(default=None, ge=0)
    max_days_per_request: int | None = Field(default=None, gt=0)
    minimum_advance_working_days: int = Field(default=0, ge=0)
    minimum_service_days: int | None = Field(default=None, ge=0)
    paid: bool = True
    eligibility_criteria: str | None = Field(default=None, max_length=4000)
    requires_document: bool = False
    documentation_threshold_days: int | None = Field(default=None, gt=0)
    retrospective_allowed: bool = False
    carry_forward_allowed: bool = False
    maximum_carry_forward_days: int | None = Field(default=None, ge=0)
    accrues_over_time: bool = False
    balance_deduction: bool = True
    entitlement_type: str = Field(
        default="ANNUAL",
        pattern=r"^(ANNUAL|EVENT|EARNED|UNPAID|ELIGIBILITY)$",
    )
    count_weekends: bool = True
    count_holidays: bool = True
    balance_pool_key: str | None = Field(default=None, max_length=80)
    event_limit_per_year: int | None = Field(default=None, gt=0)
    active: bool = True

    @model_validator(mode="after")
    def validate_balance_configuration(self) -> "LeaveTypeCreate":
        if self.balance_deduction and not self.balance_pool_key:
            raise ValueError(
                "A balance pool key is required when this policy deducts leave balance."
            )
        return self


class LeaveBalanceItem(BaseModel):
    pool_key: str
    period_start: date
    period_end: date
    total_leaves: int
    used_leaves: int
    available_leaves: int


class LeaveBalanceResponse(BaseModel):
    total_leaves: int
    used_leaves: int
    available_leaves: int
    balances: list[LeaveBalanceItem] = []


class LeaveRequestCreate(BaseModel):
    leave_type_id: int = Field(gt=0)
    start_date: date
    end_date: date
    reason: str = Field(min_length=1, max_length=500)
    event_reference: str | None = Field(default=None, max_length=160)
    supporting_document_ids: list[int] = Field(default_factory=list, max_length=5)

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Reason is required.")
        if len(cleaned) > 500:
            raise ValueError("Reason must be no more than 500 characters.")
        return cleaned

    @field_validator("event_reference")
    @classmethod
    def clean_event_reference(cls, value: str | None) -> str | None:
        return value.strip() if value and value.strip() else None


class LeaveRequestResponse(BaseModel):
    id: int
    user_id: int
    employee_name: str
    leave_type: LeaveTypeResponse
    start_date: date
    end_date: date
    total_days: int
    reason: str
    status: LeaveStatus
    created_at: datetime
    updated_at: datetime
    original_manager_id: int | None
    assigned_manager_id: int | None
    manager_decided_at: datetime | None
    manager_decided_by: int | None
    manager_decider_name: str | None
    manager_rejection_reason: str | None
    hr_reviewed_at: datetime | None
    hr_reviewed_by: int | None
    hr_reviewer_name: str | None
    hr_rejection_reason: str | None
    balance_deducted: int
    submission_source: str
    requires_manager_assignment: bool

    model_config = ConfigDict(from_attributes=True)

    @field_serializer("created_at", "updated_at", "manager_decided_at", "hr_reviewed_at")
    def serialize_timestamps(self, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class LeaveCalendarResponse(BaseModel):
    id: int
    employee_id: int
    employee_name: str | None
    leave_type_id: int
    leave_type: str
    start_date: date
    end_date: date
    total_days: int
    status: LeaveStatus
    manager_decided_at: datetime | None
    manager_decider_name: str | None
    manager_rejection_reason: str | None
    hr_reviewed_at: datetime | None
    hr_reviewer_name: str | None
    hr_rejection_reason: str | None


class CalendarLeaveTypeOption(BaseModel):
    id: int
    name: str


class FeedbackCreate(BaseModel):
    category: FeedbackCategory
    rating: int = Field(ge=1, le=5)
    subject: str = Field(min_length=3, max_length=160)
    description: str = Field(min_length=5, max_length=4000)

    @field_validator("subject", "description")
    @classmethod
    def clean_feedback_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field is required.")
        return cleaned


class FeedbackReview(BaseModel):
    status: FeedbackStatus | None = None
    hr_response: str | None = Field(default=None, max_length=4000)

    @field_validator("hr_response")
    @classmethod
    def clean_hr_response(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None

    @model_validator(mode="after")
    def require_a_change(self) -> "FeedbackReview":
        if self.status is None and self.hr_response is None:
            raise ValueError("Provide a status change or HR response.")
        return self


class FeedbackResponse(BaseModel):
    id: int
    user_id: int
    user_name: str
    user_role: UserRole
    category: FeedbackCategory
    rating: int
    subject: str
    description: str
    status: FeedbackStatus
    hr_response: str | None
    reviewed_by: int | None
    reviewer_name: str | None
    created_at: datetime
    updated_at: datetime


class DecisionRequest(BaseModel):
    reason: str | None = Field(default=None, min_length=1, max_length=1000)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("A rejection reason is required.")
        return cleaned


class ManagerAssignmentRequest(BaseModel):
    manager_id: int = Field(gt=0)


class EmployeeManagerMappingRequest(BaseModel):
    manager_id: int | None


class BackupAssignmentRequest(BaseModel):
    manager_id: int = Field(gt=0)
    backup_manager_id: int = Field(gt=0)


class BalanceAssignmentRequest(BaseModel):
    leave_type_id: int = Field(gt=0)
    total_leaves: int = Field(ge=0)
    period_start: date
    period_end: date


class BalanceDetailResponse(BaseModel):
    pool_key: str
    period_start: date
    period_end: date
    total_leaves: int
    used_leaves: int
    available_leaves: int


class BackupAssignmentResponse(BaseModel):
    id: int
    manager_id: int
    backup_manager_id: int
    assigned_by: int
    created_at: datetime
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class DelegationCreateRequest(BaseModel):
    manager_id: int = Field(gt=0)
    backup_manager_id: int = Field(gt=0)
    start_date: date
    end_date: date

    @field_validator("end_date")
    @classmethod
    def valid_date_order(cls, value: date, info) -> date:
        start = info.data.get("start_date")
        if start is not None and value < start:
            raise ValueError("Delegation end date must be on or after its start date.")
        return value


class DelegationResponse(BaseModel):
    id: int
    manager_id: int
    backup_manager_id: int
    start_date: date
    end_date: date
    assigned_by: int
    active: bool
    activated_at: datetime | None
    activated_by_id: int | None
    ended_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class NotificationResponse(BaseModel):
    id: int
    leave_request_id: int | None
    event_type: str
    message: str
    created_at: datetime
    read_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class HrDashboardResponse(BaseModel):
    total_employees: int
    total_managers: int
    total_requests: int
    pending_requests: int
    manager_approved_requests: int
    manager_rejected_requests: int
    hr_rejected_requests: int
    requests_requiring_assignment: int


class ChatIntent(str, Enum):
    APPLY_LEAVE = "APPLY_LEAVE"
    CHECK_LEAVE_BALANCE = "CHECK_LEAVE_BALANCE"
    CHECK_LEAVE_STATUS = "CHECK_LEAVE_STATUS"
    CHECK_PENDING_LEAVES = "CHECK_PENDING_LEAVES"
    CHECK_UPCOMING_LEAVES = "CHECK_UPCOMING_LEAVES"
    GET_REPORTING_MANAGER = "GET_REPORTING_MANAGER"
    GET_LEAVE_POLICY = "GET_LEAVE_POLICY"
    LIST_LEAVE_TYPES = "LIST_LEAVE_TYPES"
    CONFIRM_APPLICATION = "CONFIRM_APPLICATION"
    CANCEL_APPLICATION = "CANCEL_APPLICATION"
    GENERAL_HELP = "GENERAL_HELP"
    UNKNOWN = "UNKNOWN"


class ChatIntentExtraction(BaseModel):
    intent: ChatIntent
    leave_type: str | None = Field(default=None, max_length=80)
    start_date: date | None = None
    end_date: date | None = None
    reason: str | None = Field(default=None, max_length=500)
    event_reference: str | None = Field(default=None, max_length=160)
    missing_fields: list[str] = Field(default_factory=list, max_length=5)
    clarification_question: str | None = Field(default=None, max_length=500)


class ChatMessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)

    @field_validator("message")
    @classmethod
    def clean_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Enter a message.")
        return cleaned


class ChatConfirmRequest(BaseModel):
    confirmation_id: str = Field(min_length=20, max_length=64)
    supporting_document_ids: list[int] = Field(default_factory=list, max_length=5)


class ChatDraftUpdate(BaseModel):
    confirmation_id: str = Field(min_length=20, max_length=64)
    leave_type_id: int = Field(gt=0)
    start_date: date
    end_date: date
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Reason is required.")
        return cleaned


class ChatResponse(BaseModel):
    conversation_id: int | None = None
    reply: str
    intent: ChatIntent = ChatIntent.UNKNOWN
    pending_application: dict | None = None
    confirmation_id: str | None = None
    submitted_request_id: int | None = None
    submitted_status: LeaveStatus | None = None
    messages: list[dict[str, str]] = Field(default_factory=list)


class ChatServiceStatus(BaseModel):
    ollama_available: bool
    model_available: bool
    configured_model: str
    message: str


class DocumentResponse(BaseModel):
    id: int
    leave_request_id: int | None
    original_name: str
    content_type: str
    size_bytes: int
    uploaded_at: datetime

    model_config = ConfigDict(from_attributes=True)


class HolidayCreateRequest(BaseModel):
    holiday_date: date
    name: str = Field(min_length=2, max_length=120)
    active: bool = True


class EmployeeAdminResponse(BaseModel):
    id: int
    name: str
    email: EmailStr
    role: UserRole
    manager_id: int | None
    employment_start_date: date | None
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class SessionRevocationRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def clean_revocation_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("A revocation reason is required.")
        return cleaned


class EligibilityAssignmentRequest(BaseModel):
    leave_type_id: int = Field(gt=0)
    effective_from: date
    effective_until: date | None = None
    active: bool = True
    notes: str | None = Field(default=None, max_length=1000)


class EventEntitlementRequest(BaseModel):
    leave_type_id: int = Field(gt=0)
    event_reference: str = Field(min_length=1, max_length=160)
    granted_days: int = Field(gt=0)
