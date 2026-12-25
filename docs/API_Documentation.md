# API Documentation

This reference is derived from the FastAPI routes and their current OpenAPI schemas. The interactive schema is served at `/docs`; JSON is at `/openapi.json`. All business API paths below include the `/api` prefix.

## Base URL, authentication, and errors

- Local base: `http://localhost:8000/api`.
- All endpoints except `GET /health` and the login aliases require an authenticated session unless noted otherwise. Login sets the HttpOnly session cookie and CSRF cookie.
- Browser calls use `withCredentials`; POST/PUT/PATCH/DELETE calls (other than login) must echo the CSRF cookie value in `X-CSRF-Token`.
- Roles are enforced by FastAPI dependencies. Employee request/calendar/document data is scoped to the current employee; manager request/calendar/document access is scoped to assigned or delegated team requests; HR has organization-level access where the route allows it.
- Common errors: `401` unauthenticated/expired session; `403` role, CSRF, or eligibility failure; `404` missing/private resource; `409` overlapping/duplicate/stale workflow; `413` upload too large; `415` unsupported/mismatched document type; `422` request or policy validation; `500` unexpected server/database failure.
- Validation and authorization errors use a JSON response such as `{"detail":"..."}`. FastAPI schema validation may return an array of field errors in `detail`.
- Success response shapes named below are the OpenAPI Pydantic models unless a list/object/binary/204 is stated. Leave status values include `PENDING`, `MANAGER_APPROVED`, `MANAGER_REJECTED`, and `HR_REJECTED`.

## Authentication

| Method and path | Access | Request | Success |
| --- | --- | --- | --- |
| `POST /api/login` | Public | `LoginRequest` | `200 LoginResponse`; sets session/CSRF cookies |
| `POST /api/auth/login` | Public compatibility alias | `LoginRequest` | `200 LoginResponse`; sets cookies |
| `GET /api/me` | Authenticated | None | `200 UserResponse` |
| `GET /api/auth/me` | Authenticated compatibility alias | None | `200 UserResponse` |
| `GET /api/auth/session` | Authenticated | None | `200 SessionResponse` |
| `POST /api/logout` | Authenticated + CSRF | None | `204`; revokes current session |
| `POST /api/auth/logout` | Authenticated compatibility alias + CSRF | None | `204` |
| `POST /api/auth/change-password` | Authenticated + CSRF | `ChangePasswordRequest` | `204`; password change revokes current session |

## Employee

| Method and path | Access | Parameters/body | Success |
| --- | --- | --- | --- |
| `GET /api/leave-types` | Employee | None | `200 list[LeaveTypeResponse]` (active types) |
| `GET /api/leave-types/{leave_type_id}/policy` | Employee | Path `leave_type_id` | `200 LeaveTypeResponse` |
| `GET /api/leave-balance` | Employee | None | `200 LeaveBalanceResponse` |
| `GET /api/employee/profile` | Employee | None | `200 EmployeeProfileResponse` |
| `POST /api/leaves` | Employee + CSRF | `LeaveRequestCreate` | `201 LeaveRequestResponse` |
| `GET /api/leaves/my` | Employee | None | `200 list[LeaveRequestResponse]` |
| `GET /api/leaves/my/{request_id}` | Employee | Path `request_id`; own request only | `200 LeaveRequestResponse` |

## Manager

Both `/api/manager/leaves` and `/api/leaves/team` list authorized team requests. The `/api/manager/leaves/...` paths and unprefixed aliases below call the same manager decision service.

| Method and path | Access | Parameters/body | Success |
| --- | --- | --- | --- |
| `GET /api/manager/backup-managers` | Manager | None | `200 list[BackupAssignmentResponse]` |
| `GET /api/manager/leaves` | Manager | None | `200 list[LeaveRequestResponse]` |
| `GET /api/leaves/team` | Manager compatibility alias | None | `200 list[LeaveRequestResponse]` |
| `PUT /api/manager/leaves/{request_id}/approve` | Assigned/delegated manager + CSRF | Path `request_id` | `200 LeaveRequestResponse` |
| `PUT /api/leaves/{request_id}/approve` | Manager compatibility alias + CSRF | Path `request_id` | `200 LeaveRequestResponse` |
| `PUT /api/manager/leaves/{request_id}/reject` | Assigned/delegated manager + CSRF | Path `request_id`; `DecisionRequest` | `200 LeaveRequestResponse` |
| `PUT /api/leaves/{request_id}/reject` | Manager compatibility alias + CSRF | Path `request_id`; `DecisionRequest` | `200 LeaveRequestResponse` |
| `GET /api/manager/delegations` | Manager | None | `200 list[DelegationResponse]` |
| `POST /api/manager/delegations` | Primary manager + CSRF; HR backup assignment required | `DelegationCreateRequest` | `200 DelegationResponse` |
| `PUT /api/manager/delegations/{delegation_id}/end` | Manager + CSRF; own delegation | Path `delegation_id` | `200 DelegationResponse` |

## HR

| Method and path | Access | Query/path/body | Success |
| --- | --- | --- | --- |
| `GET /api/hr/dashboard` | HR | None | `200 HrDashboardResponse` |
| `GET /api/hr/employees` | HR | Optional query `role` | `200 list[EmployeeAdminResponse]` |
| `GET /api/hr/leaves` | HR | Optional `employee_id`, `manager_id`, `leave_type_id`, `status`, `start_date`, `end_date` | `200 list[LeaveRequestResponse]` |
| `PUT /api/hr/leaves/{request_id}/reject` | HR + CSRF | Path `request_id`; `DecisionRequest` with required reason | `200 LeaveRequestResponse` |
| `GET /api/hr/leave-policies` | HR | None | `200 list[LeaveTypeResponse]` |
| `POST /api/hr/leave-policies` | HR + CSRF | `LeaveTypeCreate` | `201 LeaveTypeResponse` |
| `PUT /api/hr/leave-policies/{policy_id}` | HR + CSRF | Path `policy_id`; `LeaveTypeCreate` | `200 LeaveTypeResponse` |
| `PUT /api/hr/employees/{employee_id}/manager` | HR + CSRF | Path `employee_id`; `EmployeeManagerMappingRequest` | `200 EmployeeAdminResponse` |
| `GET /api/hr/backup-assignments` | HR | None | `200 list[BackupAssignmentResponse]` |
| `POST /api/hr/backup-assignments` | HR + CSRF | `BackupAssignmentRequest` | `201 object {manager_id, backup_manager_id, active}` |
| `DELETE /api/hr/backup-assignments/{assignment_id}` | HR + CSRF | Path `assignment_id` | `200 object {removed}` |
| `GET /api/hr/delegations` | HR | None | `200 list[DelegationResponse]` |
| `POST /api/hr/delegations` | HR + CSRF | `DelegationCreateRequest` | `201 DelegationResponse` |
| `PUT /api/hr/leaves/{request_id}/assign-manager` | HR + CSRF | Path `request_id`; `ManagerAssignmentRequest` | `200 LeaveRequestResponse` |
| `PUT /api/hr/employees/{employee_id}/leave-balances` | HR + CSRF | Path `employee_id`; `BalanceAssignmentRequest` | `200 BalanceDetailResponse` |
| `POST /api/hr/employees/{employee_id}/eligibility` | HR + CSRF | Path `employee_id`; `EligibilityAssignmentRequest` | `201 object` |
| `POST /api/hr/employees/{employee_id}/event-entitlements` | HR + CSRF | Path `employee_id`; `EventEntitlementRequest` | `201 object` |
| `GET /api/hr/decision-history` | HR | Optional query `request_id` | `200 list` of decision-history records |
| `GET /api/hr/holidays` | HR | None | `200 list` of holidays |
| `POST /api/hr/holidays` | HR + CSRF | `HolidayCreateRequest` | `201 object` |
| `PUT /api/hr/holidays/{holiday_id}` | HR + CSRF | Path `holiday_id`; `HolidayCreateRequest` | `200 object` |
| `GET /api/hr/sessions` | HR | None | `200 list` of active sessions |
| `POST /api/hr/sessions/{session_id}/revoke` | HR + CSRF | Path `session_id`; `SessionRevocationRequest` | `200 object` |

## Notifications and documents

| Method and path | Access | Request | Success |
| --- | --- | --- | --- |
| `GET /api/notifications` | Any authenticated role; recipient-scoped | None | `200 list[NotificationResponse]` |
| `PUT /api/notifications/{notification_id}/read` | Authenticated + CSRF; own notification | Path `notification_id` | `200 NotificationResponse` |
| `PUT /api/notifications/read-all` | Authenticated + CSRF; own notifications | None | `200 object` |
| `POST /api/documents/upload` | Employee + CSRF | Multipart `file`; PDF/JPEG/PNG, max `MAX_DOCUMENT_SIZE_BYTES` | `201 DocumentResponse` |
| `GET /api/documents/{document_id}/download` | Authenticated; owner, HR, or authorized manager | Path `document_id` | `200` file response |

## AI leave assistant

Every assistant endpoint is employee-only. Writes also require CSRF.

| Method and path | Request | Success |
| --- | --- | --- |
| `GET /api/chat/status` | None | `200 ChatServiceStatus` |
| `GET /api/chat/history` | None | `200 ChatResponse` with transcript/draft/confirmation state |
| `POST /api/chat/clear` | None | `200 ChatResponse`; clears transcript and draft |
| `POST /api/chat/message` | `ChatMessageRequest` | `200 ChatResponse`; never submits a request |
| `PATCH /api/chat/draft` | `ChatDraftUpdate` | `200 ChatResponse`; active draft is revalidated |
| `POST /api/chat/cancel` | None | `200 ChatResponse`; cancels unsubmitted draft |
| `POST /api/chat/confirm` | `ChatConfirmRequest` | `200 ChatResponse`; explicit, idempotent submission |

## Leave calendar

Both calendar operations require authentication. Employee results are own requests, manager results are authorized team/delegation requests, and HR can view organization events. Employee/manager requests that include `employee_id` or `manager_id` receive `403`.

| Method and path | Parameters | Success |
| --- | --- | --- |
| `GET /api/leaves/calendar/leave-types` | None | `200 list[CalendarLeaveTypeOption]` |
| `GET /api/leaves/calendar` | Required `start_date`, `end_date`; optional `employee_id`, `manager_id`, `leave_type_id`, `status`, `include_rejected` | `200 list[LeaveCalendarResponse]` |

The date range must be valid and no greater than 367 inclusive days. Without an explicit `status`, pending and manager-approved requests are returned; `include_rejected=true` includes rejected states. Reasons and documents are not included in calendar responses.

## Feedback

| Method and path | Access | Query/body | Success |
| --- | --- | --- | --- |
| `POST /api/feedback` | Any authenticated role + CSRF | `FeedbackCreate` | `201 FeedbackResponse` |
| `GET /api/feedback/my` | Any authenticated role; own submissions | None | `200 list[FeedbackResponse]` |
| `GET /api/hr/feedback` | HR | Optional `category`, `rating` (1-5), `user_role`, `status` | `200 list[FeedbackResponse]` |
| `PATCH /api/hr/feedback/{feedback_id}` | HR + CSRF | Path `feedback_id`; `FeedbackReview` | `200 FeedbackResponse` |

## Health

| Method and path | Access | Success |
| --- | --- | --- |
| `GET /health` | Public | `200 {"status":"ok"}` |

## Request schemas

Required fields are marked `*`. Pydantic rejects malformed values with `422`. Business rules may additionally return `400`, `403`, `404`, or `409`.

| Schema | Fields |
| --- | --- |
| `LoginRequest` | `email*` (email), `password*` (1-256 chars). |
| `ChangePasswordRequest` | `current_password*` (1-256), `new_password*` (8-256). |
| `LeaveRequestCreate` | `leave_type_id*` (>0), `start_date*`, `end_date*`, `reason*` (1-500), optional `event_reference` (<=160), `supporting_document_ids` (up to 5). |
| `DecisionRequest` | `reason` (required by rejection endpoints; max 1000; non-empty after trimming). |
| `DelegationCreateRequest` | `manager_id*`, `backup_manager_id*`, `start_date*`, `end_date*`. |
| `LeaveTypeCreate` | `name*` (2-80), `code*` (2-40, uppercase letters/digits/underscore), `description` (<=4000), `annual_entitlement` (>=0/null), `max_days_per_request` (>0/null), `minimum_advance_working_days` (>=0), `minimum_service_days` (>=0/null), `paid`, `eligibility_criteria`, `requires_document`, `documentation_threshold_days` (>0/null), `retrospective_allowed`, `carry_forward_allowed`, `maximum_carry_forward_days` (>=0/null), `accrues_over_time`, `balance_deduction`, `entitlement_type` (`ANNUAL|EVENT|EARNED|UNPAID|ELIGIBILITY`), `count_weekends`, `count_holidays`, `balance_pool_key`, `event_limit_per_year` (>0/null), `active`. Balance deduction requires a pool key. |
| `EmployeeManagerMappingRequest` | `manager_id` (active Manager ID or null). |
| `BackupAssignmentRequest` | `manager_id*`, `backup_manager_id*`; both must be different, active Managers. |
| `ManagerAssignmentRequest` | `manager_id*`; must identify an eligible active Manager. |
| `BalanceAssignmentRequest` | `leave_type_id*`, `total_leaves*` (>=0), `period_start*`, `period_end*`. |
| `EligibilityAssignmentRequest` | `leave_type_id*`, `effective_from*`, optional `effective_until`, `active`, optional `notes` (<=1000). |
| `EventEntitlementRequest` | `leave_type_id*`, `event_reference*` (1-160), `granted_days*` (>0). |
| `HolidayCreateRequest` | `holiday_date*`, `name*` (2-120), `active`. |
| `SessionRevocationRequest` | `reason*` (1-500, non-empty after trimming). |
| `ChatMessageRequest` | `message*` (1-2000, non-empty after trimming). |
| `ChatDraftUpdate` | `confirmation_id*` (20-64), `leave_type_id*` (>0), `start_date*`, `end_date*`, `reason*` (1-500). |
| `ChatConfirmRequest` | `confirmation_id*` (20-64), `supporting_document_ids` (up to 5). |
| `FeedbackCreate` | `category*` (`GENERAL`, `APPLICATION_ISSUE`, `AI_CHATBOT`, `UI_UX`, `FEATURE_SUGGESTION`, `LEAVE_MANAGEMENT`, `OTHER`), `rating*` (1-5), `subject*` (3-160), `description*` (5-4000). |
| `FeedbackReview` | Optional `status` (`SUBMITTED`, `UNDER_REVIEW`, `RESOLVED`) and/or `hr_response` (<=4000); at least one must be supplied. |

## Important response shapes

- `UserResponse`: `id`, `name`, `email`, `role`, optional `manager_id`.
- `SessionResponse`: `user`, `expires_at`.
- `LeaveBalanceResponse`: aggregate `total_leaves`, `used_leaves`, `available_leaves`, plus dated per-pool `balances`.
- `LeaveRequestResponse`: request ID, employee, policy, dates, counted total, status, reasons/manager/HR decision data, documents and timestamps per schema.
- `ChatResponse`: `conversation_id`, `reply`, `intent`, optional `pending_application`, `confirmation_id`, `submitted_request_id`, `submitted_status`, and `messages`.
- `ChatServiceStatus`: `ollama_available`, `model_available`, `configured_model`, `message`.
- `LeaveCalendarResponse`: request/date/type/status and authorized employee/decision summary; no employee reason or file contents.
- `FeedbackResponse`: entry, author role/name, category/rating/text, status, reviewer/response, and timestamps.

For exact nested response fields, enum values, and generated error schemas, use the running application's OpenAPI JSON rather than relying on this short response summary.
