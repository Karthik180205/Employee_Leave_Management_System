# BRD Addendum: HR, Policy, Workflow, and Employee Assistant

This addendum extends BRD-ELMS-001 and records the enhancement behavior implemented in the application. The selected entitlement period is the calendar year (January 1 through December 31).

## Roles and responsibilities

- **Employee:** view available leave types and balances, submit requests, attach supporting documents, view status/rejection reasons, receive in-app notifications, and use the assistant.
- **Manager:** review requests assigned to the manager or routed to an active delegated backup; approve or reject with a reason; schedule/activate/end a delegation only for an HR-assigned backup.
- **HR:** review organization requests, reject manager-approved requests with a reason, assign an alternate manager, configure policies/entitlements/holidays, maintain employee-manager mapping and backup assignments, and revoke active sessions with an audit reason.

## Policy and balance rules

Leave type policy fields control the balance pool, annual and per-request limits, leave duration counting, notice and service requirements, retrospective requests, eligibility, documentation, carry-forward configuration, accrual metadata, and active/inactive state. A balance-deducting policy must have a pool key. HR assigns employee balances for explicit date periods; the database enforces nonnegative balances and the used-days ceiling.

Requests must be contained in one calendar-year period. Their counted days follow the selected leave type's weekend and holiday settings. Pending and manager-approved requests cannot overlap. Pending requests do not reserve balance. Approval rechecks and deducts balance atomically; HR rejection of an approved request restores the recorded balance and event entitlement atomically.

The demo seed consolidates the employee-facing catalogue to Casual, Sick, Paid, and Unpaid, with Maternity available only after HR records eligibility and an entitlement. The current demo annual limits are 6 Casual, 12 Sick, and 15 Paid days; Unpaid has no balance cap. Sick requests of three or more days and all Maternity requests require documents by default. HR can configure the document thresholds and balances; these demo values are not legal or company-policy recommendations.

When an existing shared legacy balance is migrated by the demo seed, recorded approved Casual/Sick usage is moved to the matching calendar-year pools and the original request records are retained. The source database should be backed up before reseeding. Legacy categories are marked inactive rather than deleted so older requests remain readable.

## Approval, mapping, and delegation

New requests are assigned to the employee's mapped manager. If no manager is assigned, the request remains pending and is surfaced to HR for reassignment. Existing pending requests retain their original assignment when a reporting line changes; HR can explicitly reassign a pending request.

HR first assigns an eligible backup manager and may schedule an inactive delegation. The primary manager activates the delegation. During its active date range, the backup can decide pending requests for the primary manager; after ending or expiry, the primary manager is the approver again. Circular backup chains and overlapping schedules are rejected.

Every decision/reassignment is recorded in decision history. Employees and relevant managers receive in-app notifications. HR can inspect organization requests, decision history, holidays, and active sessions.

## Authentication and documents

Authentication uses an HttpOnly, SameSite cookie with one active session per account. A successful password sign-in from a new browser replaces and revokes that account's previous session; different accounts can remain signed in independently. A separate readable CSRF cookie is echoed in `X-CSRF-Token` for state-changing requests. Logout revokes the server session; HR revocations record actor, target user, timestamp, and reason.

Employees can upload PDF, JPEG, or PNG supporting documents (10 MB default maximum). Files are stored outside the static frontend directory with opaque storage keys. The API validates the declared type against the file signature and checks ownership/role before downloads. Documents required by a policy must be attached to a request before submission.

## Assistant

The employee assistant uses a local Ollama model when available and a constrained local parser for basic intents when it is not. It reports per-category balances for the requested year and collects category, dates, and reason through follow-up questions. It identifies documentation requirements from the selected HR policy, provides an upload control in chat, and blocks confirmation until required files are attached. It does not approve requests or submit a draft from conversational text. Submission requires an explicit confirmation endpoint and stable idempotency key and reuses the same validation, balance, notification, and manager-routing service as the application form.

The assistant status indicator is backed by an authenticated health check of the configured Ollama `/api/tags` endpoint and identifies whether the configured model is installed. Unavailability is reported explicitly; it does not imply that the local rule-based assistant is unavailable. Ready-to-submit cards include counted duration, applicable balance or event entitlement, projected balance after approval, reporting manager, and policy conditions. Employees can edit the leave type, dates, and reason; the server reruns the same leave validation before saving those changes and again on confirmation. Required documents remain an explicit upload-and-confirm step.

Chat history and a pending draft are scoped to the authenticated session. New Chat and Clear Conversation reset that session's single conversation and discard an unsubmitted draft after confirmation; submitted requests are not changed. The application does not provide an archived multi-conversation browser.

## Calendar and feedback

The leave calendar presents a month grid and a date-based timeline. Employees see only their own leave requests, managers see requests they are authorized to decide (including active delegations), and HR can view organization requests and filter by employee or manager. By default, the calendar includes pending and manager-approved requests; rejected requests can be selected explicitly. Calendar responses omit employee-submitted reasons and supporting documents.

Authenticated users can submit a categorized, 1-to-5-star feedback entry and review their own submissions and HR responses. HR can filter all feedback by category, rating, author role, and status, then update its review status and response. Feedback is private to its author and authorized HR reviewers.

## Migration and demo data

The startup migration creates a verified SQLite backup before rebuilding legacy tables, maps legacy statuses to the new workflow, retains user IDs/password hashes and request decision details, and records the applied schema version. The migration test validates backup integrity, foreign keys, preserved decisions, and balances. The application does not migrate or seed a real database as part of the test suite.

Demo policies and demo accounts are synthetic examples only. Leave entitlements and legally sensitive policy settings require HR approval before operational use.
