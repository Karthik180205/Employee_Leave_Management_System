# Functional Document

## Purpose and scope

The Employee Leave Management System (ELMS) is a local demonstration application for employee leave requests, manager decisions, and HR administration. It implements the original requirements and the enhancements recorded in [BRD_Addendum.md](./BRD_Addendum.md) and [UI_UX_Enhancement_Addendum.md](./UI_UX_Enhancement_Addendum.md). It is not a production HR service and its seeded entitlements are examples, not legal advice.

## User roles

| Role | Main capabilities |
| --- | --- |
| Employee | View active leave types, current balances, profile/manager, own requests and calendar; submit requests and supporting documents; use the assistant; submit and review own feedback. |
| Manager | View requests in the assigned team or an active delegation; approve or reject assigned requests; view team calendar; activate/end HR-assigned backup delegations. |
| HR | View organization requests and dashboard; configure policies, balances, eligibility, event entitlements, holidays, and manager mappings; assign backups, schedule delegations, reassign requests, reject manager-approved requests, review feedback, and revoke sessions. |

Authorization is enforced by the API, not by hiding frontend controls alone. Calendar and document access are additionally scoped to the signed-in user and authorized reporting relationships.

## Employee workflows

### Sign-in and account

1. Sign in with a seeded or existing account.
2. The API sets an HttpOnly session cookie and a CSRF cookie. State-changing calls send the CSRF value in `X-CSRF-Token`.
3. The profile menu supports a password change and confirmed sign-out. A password change invalidates the active session.
4. Successful password sign-in replaces the account's previous active session.

There is no public registration or password-reset/email flow.

### Leave request

1. Select an active leave policy and a start/end date.
2. Review counted duration and any balance/policy constraints.
3. Enter a reason and attach the required PDF/JPEG/PNG documents.
4. Submit. The API validates dates, annual period, overlap, duration, balance, eligibility, required documents, and manager assignment.
5. Requests with a manager are routed to that manager. Requests without one remain pending for HR assignment.
6. Review status, decisions, and rejection reasons in leave history; the application sends in-app notifications for workflow events.

Pending requests do not reserve balance. Approval rechecks and deducts balance atomically. HR rejection of a manager-approved request restores the recorded balance/entitlement atomically.

### Calendar and timeline

- The monthly calendar always renders the selected month, including months with no events and months where filters match zero events. Dates come from the selected month/year; events are separately fetched, filtered, and mapped to each inclusive date.
- The grid starts Monday and ends Sunday, includes adjacent-month dates where required, highlights weekends and today, and supports previous/next/today navigation.
- Multi-day requests appear on each covered date, including across month boundaries. Selecting an event opens the existing request-details modal.
- Employee, manager, and HR calendar data follows role scope. Rejected requests are excluded by default and can be included with the filter.
- The timeline represents actual requests and may show an empty state. Calendar image/PDF export targets the complete selected grid; CSV export remains based on the page's exportable data table.

### AI Leave Assistant

1. The page checks the configured local Ollama service and model and shows the resulting availability. If Ollama is unavailable, the constrained rule-based fallback can still perform supported lookups and gather basic request details.
2. Suggested prompts provide supported balance, leave-type, manager, policy, status, and upcoming-leave actions. Assistant replies support safe Markdown/GFM formatting; raw HTML is not rendered.
3. A request is a draft, not an application. The dedicated assistant keeps the conversation beside an application panel; its review card shows leave type, dates, counted days, reason, applicable balance/event entitlement and projected remainder, reporting manager, policy conditions, and document requirements.
4. The employee may edit the type, dates, and reason. Saving sends the changed fields to the API for the same validation used by the manual form.
5. Required documents are uploaded in chat. The employee must explicitly confirm; the API validates again and creates the request idempotently.
6. After submission, links lead to request history, the leave calendar, and balances.
7. New Chat and Clear Conversation reset the session's single conversation and discard an unsubmitted draft only after confirmation. They do not remove submitted leave requests. The data model does not offer an archive of multiple chat threads.

## Manager workflow

1. View requests routed to the manager or an active backup delegation.
2. Approve or reject. Rejection requires a reason.
3. Every decision is recorded in decision history. The service rechecks balance at approval and sends in-app notifications.
4. Activate or end a delegation only for a backup assigned by HR. HR can pre-schedule an inactive delegation.

## HR workflow

- Review organization totals, requests, decision history, and requests needing a manager assignment.
- Assign an active manager to an employee or reassign an eligible pending request.
- Create/update policy configuration, assign date-bounded balances, eligibility, event entitlements, and holidays.
- Assign backup managers; schedule delegations and review active sessions.
- Revoke an active session with an audit reason.
- Review feedback submissions and record a status and/or HR response.

Policy edits affect future validation. Existing request records, decisions, and user records are retained by the migration process. Review database backups before running a migration or reseeding.

## Leave-policy behavior

- A request must have an end date on or after its start date and fit within one calendar-year entitlement period.
- The selected policy controls weekends/holidays counted, balance deduction, per-request maximum, minimum notice/service, retrospective requests, eligibility, event entitlement, document threshold, and active state.
- Pending or manager-approved requests cannot overlap for the same employee.
- The demo catalogue is Casual, Sick, Paid, Unpaid, and HR-gated Maternity. Seed values are illustrative. Maternity has no default eligibility or balance; HR must configure them.
- The seeded demo pools are 6 Casual, 12 Sick, and 15 Paid days; Unpaid has no annual cap. Sick requests of at least three counted days and all Maternity requests require documents by default.
- The API—not the chat extraction model—makes all policy and workflow decisions.

## Feedback and export

Authenticated users submit a category, 1-to-5 rating, subject, and description, then view their own feedback and HR responses. HR filters and reviews organization feedback. Exports are generated in the browser; CSV exports filtered table records, while PNG/PDF exports are page-specific.

## User interface references

No application screenshots are currently published. The screen layout and interaction rules are detailed in [UI_UX_Document.md](./UI_UX_Document.md).
