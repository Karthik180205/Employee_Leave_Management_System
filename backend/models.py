from datetime import date, datetime, timezone
from enum import Enum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base


class UserRole(str, Enum):
    EMPLOYEE = "EMPLOYEE"
    MANAGER = "MANAGER"
    HR = "HR"


class LeaveStatus(str, Enum):
    PENDING = "PENDING"
    MANAGER_APPROVED = "MANAGER_APPROVED"
    MANAGER_REJECTED = "MANAGER_REJECTED"
    HR_REJECTED = "HR_REJECTED"


class FeedbackStatus(str, Enum):
    SUBMITTED = "SUBMITTED"
    UNDER_REVIEW = "UNDER_REVIEW"
    RESOLVED = "RESOLVED"


class FeedbackCategory(str, Enum):
    GENERAL = "GENERAL"
    APPLICATION_ISSUE = "APPLICATION_ISSUE"
    AI_CHATBOT = "AI_CHATBOT"
    UI_UX = "UI_UX"
    FEATURE_SUGGESTION = "FEATURE_SUGGESTION"
    LEAVE_MANAGEMENT = "LEAVE_MANAGEMENT"
    OTHER = "OTHER"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('EMPLOYEE', 'MANAGER', 'HR')", name="ck_users_role"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    manager_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    employment_start_date: Mapped[date | None] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    manager: Mapped["User | None"] = relationship(
        back_populates="direct_reports",
        remote_side=lambda: User.id,
        foreign_keys=lambda: User.manager_id,
    )
    direct_reports: Mapped[list["User"]] = relationship(
        back_populates="manager",
        foreign_keys=lambda: User.manager_id,
    )
    leave_balances: Mapped[list["LeaveBalance"]] = relationship(
        back_populates="employee",
        cascade="all, delete-orphan",
    )
    leave_requests: Mapped[list["LeaveRequest"]] = relationship(
        back_populates="employee",
        foreign_keys="LeaveRequest.user_id",
    )


class LeaveType(Base):
    __tablename__ = "leave_types"
    __table_args__ = (
        CheckConstraint(
            "entitlement_type IN ('ANNUAL', 'EVENT', 'EARNED', 'UNPAID', 'ELIGIBILITY')",
            name="ck_leave_type_entitlement",
        ),
        CheckConstraint(
            "annual_entitlement IS NULL OR annual_entitlement >= 0",
            name="ck_leave_type_annual_entitlement",
        ),
        CheckConstraint(
            "max_days_per_request IS NULL OR max_days_per_request > 0",
            name="ck_leave_type_max_request",
        ),
        CheckConstraint(
            "maximum_carry_forward_days IS NULL OR maximum_carry_forward_days >= 0",
            name="ck_leave_type_carry_forward",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    annual_entitlement: Mapped[int | None] = mapped_column(Integer)
    max_days_per_request: Mapped[int | None] = mapped_column(Integer)
    minimum_advance_working_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    minimum_service_days: Mapped[int | None] = mapped_column(Integer)
    paid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    eligibility_criteria: Mapped[str | None] = mapped_column(Text)
    requires_document: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    documentation_threshold_days: Mapped[int | None] = mapped_column(Integer)
    retrospective_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    carry_forward_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    maximum_carry_forward_days: Mapped[int | None] = mapped_column(Integer)
    accrues_over_time: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    balance_deduction: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    entitlement_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="ANNUAL"
    )
    count_weekends: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    count_holidays: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    balance_pool_key: Mapped[str | None] = mapped_column(String(80))
    event_limit_per_year: Mapped[int | None] = mapped_column(Integer)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    requests: Mapped[list["LeaveRequest"]] = relationship(back_populates="leave_type")


class LeaveBalance(Base):
    __tablename__ = "leave_balances"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "pool_key",
            "period_start",
            "period_end",
            name="uq_leave_balance_user_pool_period",
        ),
        CheckConstraint("total_leaves >= 0", name="ck_balance_total_nonnegative"),
        CheckConstraint(
            "used_leaves >= 0 AND used_leaves <= total_leaves",
            name="ck_balance_used_in_range",
        ),
        CheckConstraint("period_end >= period_start", name="ck_balance_period_order"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    pool_key: Mapped[str] = mapped_column(String(80), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    total_leaves: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    used_leaves: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    employee: Mapped[User] = relationship(back_populates="leave_balances")


class LeaveRequest(Base):
    __tablename__ = "leave_requests"
    __table_args__ = (
        CheckConstraint("total_days > 0", name="ck_leave_request_positive_days"),
        CheckConstraint("end_date >= start_date", name="ck_leave_request_date_order"),
        CheckConstraint(
            "status IN ('PENDING', 'MANAGER_APPROVED', 'MANAGER_REJECTED', 'HR_REJECTED')",
            name="ck_leave_request_status",
        ),
        CheckConstraint("balance_deducted >= 0", name="ck_leave_deducted_nonnegative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    leave_type_id: Mapped[int] = mapped_column(ForeignKey("leave_types.id"), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    total_days: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=LeaveStatus.PENDING.value)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    original_manager_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    assigned_manager_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    manager_decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    manager_decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    manager_rejection_reason: Mapped[str | None] = mapped_column(String(1000))
    hr_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hr_reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    hr_rejection_reason: Mapped[str | None] = mapped_column(String(1000))
    balance_pool_key: Mapped[str | None] = mapped_column(String(80))
    event_entitlement_id: Mapped[int | None] = mapped_column(
        ForeignKey("leave_event_entitlements.id")
    )
    chat_confirmation_id: Mapped[str | None] = mapped_column(
        String(64), unique=True
    )
    balance_deducted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    submission_source: Mapped[str] = mapped_column(String(20), nullable=False, default="MANUAL")
    event_reference: Mapped[str | None] = mapped_column(String(160))
    requires_manager_assignment: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )

    employee: Mapped[User] = relationship(
        back_populates="leave_requests",
        foreign_keys=[user_id],
    )
    leave_type: Mapped[LeaveType] = relationship(back_populates="requests")
    manager_decider: Mapped[User | None] = relationship(foreign_keys=[manager_decided_by])
    hr_reviewer: Mapped[User | None] = relationship(foreign_keys=[hr_reviewed_by])

    @property
    def employee_name(self) -> str:
        return self.employee.name

    @property
    def manager_decider_name(self) -> str | None:
        return self.manager_decider.name if self.manager_decider else None

    @property
    def hr_reviewer_name(self) -> str | None:
        return self.hr_reviewer.name if self.hr_reviewer else None


class UserSession(Base):
    __tablename__ = "user_sessions"
    __table_args__ = (
        Index(
            "uq_user_sessions_one_active_user",
            "user_id",
            unique=True,
            sqlite_where=text("is_active = 1"),
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    jwt_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    revocation_reason: Mapped[str | None] = mapped_column(String(500))


class SessionRevocationAudit(Base):
    __tablename__ = "session_revocation_audit"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_session_id: Mapped[str] = mapped_column(
        ForeignKey("user_sessions.id"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    revoked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ManagerBackupAssignment(Base):
    __tablename__ = "manager_backup_assignments"
    __table_args__ = (
        UniqueConstraint("manager_id", "backup_manager_id", name="uq_manager_backup_pair"),
        CheckConstraint("manager_id != backup_manager_id", name="ck_no_self_backup"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    manager_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    backup_manager_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    assigned_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class ManagerDelegation(Base):
    __tablename__ = "manager_delegations"
    __table_args__ = (
        CheckConstraint("manager_id != backup_manager_id", name="ck_delegation_not_self"),
        CheckConstraint("end_date >= start_date", name="ck_delegation_date_order"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    manager_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    backup_manager_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    assigned_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    activated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class LeaveDecisionHistory(Base):
    __tablename__ = "leave_decision_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    leave_request_id: Mapped[int] = mapped_column(
        ForeignKey("leave_requests.id"), nullable=False, index=True
    )
    previous_status: Mapped[str | None] = mapped_column(String(24))
    new_status: Mapped[str] = mapped_column(String(24), nullable=False)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str | None] = mapped_column(String(1000))
    source: Mapped[str] = mapped_column(String(40), nullable=False, default="APPLICATION")


class InAppNotification(Base):
    __tablename__ = "in_app_notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    leave_request_id: Mapped[int | None] = mapped_column(ForeignKey("leave_requests.id"))
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    message: Mapped[str] = mapped_column(String(1000), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class HolidayDate(Base):
    __tablename__ = "holiday_dates"
    __table_args__ = (UniqueConstraint("holiday_date", name="uq_holiday_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    holiday_date: Mapped[date] = mapped_column(Date, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class LeaveEventEntitlement(Base):
    __tablename__ = "leave_event_entitlements"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "leave_type_id",
            "event_reference",
            name="uq_employee_leave_event",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    leave_type_id: Mapped[int] = mapped_column(ForeignKey("leave_types.id"), nullable=False)
    event_reference: Mapped[str] = mapped_column(String(160), nullable=False)
    granted_days: Mapped[int] = mapped_column(Integer, nullable=False)
    used_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class EmployeePolicyEligibility(Base):
    __tablename__ = "employee_policy_eligibility"
    __table_args__ = (
        UniqueConstraint("user_id", "leave_type_id", name="uq_employee_policy_eligibility"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    leave_type_id: Mapped[int] = mapped_column(ForeignKey("leave_types.id"), nullable=False)
    approved_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_until: Mapped[date | None] = mapped_column(Date)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(String(1000))


class FeedbackEntry(Base):
    __tablename__ = "feedback"
    __table_args__ = (
        CheckConstraint(
            "category IN ('GENERAL', 'APPLICATION_ISSUE', 'AI_CHATBOT', "
            "'UI_UX', 'FEATURE_SUGGESTION', 'LEAVE_MANAGEMENT', 'OTHER')",
            name="ck_feedback_category",
        ),
        CheckConstraint("rating BETWEEN 1 AND 5", name="ck_feedback_rating"),
        CheckConstraint(
            "status IN ('SUBMITTED', 'UNDER_REVIEW', 'RESOLVED')",
            name="ck_feedback_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    subject: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(String(4000), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=FeedbackStatus.SUBMITTED.value, index=True
    )
    hr_response: Mapped[str | None] = mapped_column(String(4000))
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class LeaveDocument(Base):
    __tablename__ = "leave_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    leave_request_id: Mapped[int | None] = mapped_column(ForeignKey("leave_requests.id"))
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class ChatConversation(Base):
    __tablename__ = "chat_conversations"
    __table_args__ = (UniqueConstraint("user_session_id", name="uq_chat_per_session"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    user_session_id: Mapped[str] = mapped_column(
        ForeignKey("user_sessions.id"), nullable=False
    )
    messages_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    draft_json: Mapped[str | None] = mapped_column(Text)
    confirmation_id: Mapped[str | None] = mapped_column(String(64))
    submitted_request_id: Mapped[int | None] = mapped_column(ForeignKey("leave_requests.id"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
