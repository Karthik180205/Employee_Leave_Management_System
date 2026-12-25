# Employee Leave Management System Implementation Plan

## Phase 1: BRD analysis

**Source:** `Employee_Leave_Management_Detailed_BRD.pdf`, BRD-ELMS-001, version 1.0, dated 24 December 2026. The source PDF is currently in the workspace root; it has not been copied or modified.

### Requirements summary

This is a local learning-project web application with two application roles:

- **Employee:** sign in, see their allocated/used/available shared leave balance, submit a request, and see only their own request history and statuses.
- **Manager:** sign in, see requests submitted by direct reports, and approve or reject only their pending requests.

The flow is: authenticate, submit a leave request, validate it on the server, save it as Pending, let the assigned manager decide, and show the resulting status and balance. Approval deducts leave exactly once; rejection does not deduct leave. Managers do not apply for leave.

### Business rules to enforce

- Each employee has one shared 20-calendar-day allocation for Casual and Sick leave; no accrual or annual reset.
- Only Casual and Sick leave types are seeded.
- Start date must be today or later; end date must be on or after start date. Duration is inclusive calendar days, including weekends.
- A trimmed reason is required and must be 1–500 characters.
- Reject overlaps with the same employee's Pending or Approved requests, regardless of type.
- Check available balance at submission and again at approval. Pending requests do not reserve days.
- Only the employee's assigned manager may decide a Pending request. Approved and Rejected requests cannot be decided again.
- Approval status and balance changes are atomic. Available balance is derived as allocated minus approved/used days.
- Use on-screen success and error messages. No separate notification storage or email/SMS is required.

### Data and screens

Implement the four specified tables: Users (including employee-to-manager relationship), Leave Types, Leave Requests, and one Leave Balance per employee. Use the BRD fields, foreign keys, unique email/type/balance constraints, and controlled role/status values.

Implement the five screens: Login, Employee Dashboard, Apply Leave, Manager Dashboard, and Leave History. Display actual API data, accessible validation and action feedback, loading and empty states, and status colors (Pending yellow, Approved green, Rejected red).

## Proposed implementation phases

1. **Requirement analysis (this phase):** inspect the workspace, review the complete BRD, and establish this requirement-to-module/test map. At the end of this phase, no application source files had yet been created.
2. **Project setup:** create the requested frontend/backend layout; use React JavaScript with Vite, Bootstrap, React Router and Axios, and Python FastAPI with SQLAlchemy, Pydantic, PyJWT, pwdlib/Argon2, SQLite and Pytest. Add environment examples, ignore rules, and startup configuration.
3. **Database and seed data:** define the four ORM tables and relationships, initialize SQLite during application setup, and seed synthetic users with two distinct manager/employee reporting relationships, both leave types, and 20-day balances. Never commit real credentials or secrets; synthetic demo-only account passwords are documented for the local learning app.
4. **Backend:** implement authentication and role dependencies; employee profile, balance, leave-type, submission and history APIs; manager team queue and decision APIs; server-side validation; and atomic approval/rejection behavior.
5. **Frontend:** implement authentication context and Axios configuration, role-protected routes, shared navigation/table/status components, and the five responsive screens.
6. **Integration:** connect every screen to the API, verify role-based redirects and authorization, and remove any temporary mock data.
7. **Testing and validation:** add focused backend tests and run the UAT scenarios below, including authorization, overlapping requests, balance revalidation and transaction rollback.
8. **Documentation:** document prerequisites, setup/start commands, sample demo accounts, API routes, business rules and test commands in the README.

### Proposed API-to-module mapping

| API | Access and responsibility |
| --- | --- |
| `POST /api/login` | Authenticate credentials and issue a JWT. |
| `GET /api/me` | Return the authenticated user's safe profile and role. |
| `GET /api/leave-types` | Return the seeded leave types to authenticated users. |
| `GET /api/leave-balance` | Return the employee's allocated, used and derived available days. |
| `POST /api/leaves` | Employee-only submission; validate dates, reason, overlap and current available balance. |
| `GET /api/leaves/my` | Employee-only history for the authenticated employee. |
| `GET /api/leaves/team` | Manager-only requests belonging to that manager's direct reports. |
| `PUT /api/leaves/{id}/approve` | Assigned-manager-only decision on a Pending request; recheck balance and atomically update request and balance. |
| `PUT /api/leaves/{id}/reject` | Assigned-manager-only decision on a Pending request; update status without deducting balance. |

Use bearer JWTs in the Axios `Authorization` header rather than authentication cookies, with CORS restricted to the configured frontend origin. This avoids ambient-cookie CSRF for API actions; logout clears the client token and authentication state.

## Requirement traceability

| BRD requirement | Planned implementation | Planned verification |
| --- | --- | --- |
| FR-001, FR-002 | Login API, password verification, JWT and role-based frontend redirect | UAT-001, UAT-002; auth tests |
| FR-003 | Apply Leave form and request schema | UAT-003; leave API tests |
| FR-004 | Backend inclusive-day calculation, date, overlap and balance validation | UAT-004, UAT-005, UAT-006; leave API tests |
| FR-005 | Persist valid requests with unique IDs and Pending status | UAT-003; leave API tests |
| FR-006 | Manager team API scoped to direct reports | UAT-011; role/ownership tests |
| FR-007 | Manager-only pending decisions with approval-time balance recheck | UAT-007, UAT-008, UAT-009, UAT-010, UAT-011 |
| FR-008 | Employee-only history API and Leave History screen | UAT-012, UAT-013 |
| FR-009 | Balance API/dashboard; deduct only on successful approval | UAT-003, UAT-007–UAT-010 |
| FR-010 | Client logout clears token and auth state; protected routes require login | UAT-014 |
| BR-001–BR-004 | Seeded shared allocation; future-date and end-date validation; inclusive calendar-day duration | UAT-003, UAT-004; business-rule tests |
| BR-005–BR-007 | Pending initial status; assigned-manager decision; deduction only after approval | UAT-003, UAT-007, UAT-008, UAT-011 |
| BR-008–BR-010 | Submission/approval balance checks, non-reserving pending requests, no repeated decisions, overlap checks | UAT-005–UAT-010 |
| BR-011–BR-012 | Trimmed reason length validation and transactional decision update | Validation tests; UAT-015 |
| UI-001–UI-005 | Five specified screens and their role-specific content/actions | Manual UAT of each screen plus API tests |
| NFR-001–NFR-004 | Clear accessible feedback, server-side security, local-demo responsiveness, transaction rollback | UI checks, authorization tests, local load check, UAT-015 |

### UAT scenarios to execute

- **UAT-001–002:** valid login opens the correct dashboard; invalid password is denied.
- **UAT-003–006:** a valid three-day request is saved Pending without changing balance; invalid/past date ranges, overlapping requests, and requests exceeding available balance are rejected.
- **UAT-007–010:** approval deducts three days; rejection does not; a repeated decision cannot deduct again; approval is blocked if multiple pending requests now exceed the remaining balance.
- **UAT-011–014:** an unassigned manager cannot decide; employees see only their own history and cannot access another employee's record; logout requires login for protected pages.
- **UAT-015:** a simulated failure during approval leaves both request status and balance unchanged.

The BRD labels these as planned acceptance scenarios; none have been executed in this analysis phase.

## Scope and open points

The workspace currently contains only the root BRD PDF; no existing application files were found. The BRD's suggested Flask stack explicitly permits alternatives, so the requested FastAPI stack is compatible and will be used. The requested stack, rather than Flask, is the implementation target.

No unresolved business-rule contradiction prevents planning. The BRD does not prescribe a timezone for decision timestamps; the implementation should store timestamps consistently and display them in the local demo environment. Seed credentials are also unspecified; synthetic demo-only accounts are defined by the seed script and documented in the README.

Do not add registration, HR administration, leave cancellation, holidays, half-days, accrual/reset, attachments, multi-level approvals, email/SMS, payroll, attendance, advanced reporting, or production infrastructure.

## Implementation completion status

Phases 2–8 were completed after approval. The frontend and backend are integrated, SQLite tables and sample data were generated through the seed setup, and no production credentials were added.

Validation completed:

- `.\.venv\Scripts\python.exe -m pytest backend\tests -q` — **10 passed**.
- `npm.cmd --prefix frontend run build` — **passed**.
- `npm.cmd --prefix frontend run lint` — **passed with no lint findings**.
- Live smoke check — FastAPI health, employee login and 20-day balance succeeded; Vite returned HTTP 200; browser checks reached the employee and manager dashboards.

Pytest emitted two upstream deprecation warnings from the installed FastAPI/Starlette TestClient stack; they did not affect test results. The browser check confirmed role-based employee and manager dashboard routing. The logout/protected-route redirect is implemented; it was not separately automated as a browser test.

---

## Enhancement analysis and implementation plan

**Source:** User-provided AI-assisted leave-management enhancement requirements, reviewed alongside the existing BRD, application, README, and SQLite database. The enhancement requirements supersede conflicting original requirements; unaffected requirements remain in scope.

### Existing project findings

- The working app uses React/Vite/Bootstrap/React Router/Axios, FastAPI/SQLAlchemy/Pydantic, SQLite, PyJWT, Argon2, and Pytest. `httpx` is already declared in the backend dependencies.
- There are no separate project docs beyond this plan and the README; no database migration mechanism currently exists.
- The existing authentication returns a bearer JWT to the browser and stores it in `localStorage`; sessions cannot currently be revoked server-side.
- Current roles are Employee and Manager. Existing leave states are `Pending`, `Approved`, and `Rejected`; approvals deduct leave and manager rejections do not.
- The existing SQLite database has 4 users (2 employees and 2 managers), 2 leave types, 2 balances, and 2 decided requests (one Approved, one Rejected). The approved request totals 4 days and the corresponding employee's used balance is 4 days. Both legacy decisions have a timestamp and deciding-user ID.
- The approved MOURI Tech logo is available as `logo.webp` in the workspace root and is used on the login screen without modifying its source asset.
- Local Ollama is installed and responding at `http://localhost:11434`; it has `llama3.2:3b` and `qwen2.5:3b` available. The application is configured for the local `llama3.2:3b` model and the live balance-intent response was verified through the frontend.

### Requirement conflicts and preservation rules

| Existing BRD behavior | Enhancement behavior | Plan |
| --- | --- | --- |
| Employee and Manager roles | Adds HR | Extend role model and route guards; keep backend permission checks authoritative. |
| Casual/Sick share one fixed 20-day balance | A configurable catalogue with policy-specific entitlements | Replace the fixed demo allocation with persisted configurable policies/entitlement pools; do not silently assign every policy to every employee. |
| Pending/Approved/Rejected states | PENDING, MANAGER_APPROVED, MANAGER_REJECTED, HR_REJECTED | Migrate legacy `Approved` to `MANAGER_APPROVED` and legacy `Rejected` to `MANAGER_REJECTED`; preserve IDs, dates, reasons, actor attribution, and balances. |
| Manager decides all pending requests | HR can reject only manager-approved requests, restore that request's recorded deduction, and cannot approve | Add separate manager and HR decision services and atomic, constrained status transitions. |
| Logout clears client token | Server session, single independent login, revocation, secure HttpOnly cookie and CSRF controls | Move auth state to a SQLite-backed session and HttpOnly cookie; retain multi-tab use of that cookie and explicitly revoke it on logout. |
| No notifications or chatbot | In-app notifications and an Ollama-backed transactional employee assistant | Add a notification store and a separately authenticated, employee-only chatbot; LLM output never authorizes or executes actions. |
| No delegation or HR administration | Backup delegation, HR assignment and policy/mapping management | Add date-limited delegation and HR-only configuration endpoints; HR never approves leave. |

Preserve all existing valid users, password hashes, requests, decision details, manager mappings, and balance values. The observed four approved days match the stored usage; keep the balance at four used days during the legacy status/policy migration.

### Proposed implementation phases

1. **Analysis (complete):** inspect current source, requirements, dependencies, assets, local Ollama, and live database contents; document compatibility, preservation, and questions before application edits.
2. **Backup and schema migration:** stop the application before migration; make and verify a timestamped SQLite online backup. Introduce a numbered, repeatable migration with version tracking and rollback/error handling. Add HR, policy catalogue, entitlement pools/balances, sessions, manager delegations, decision history, notifications, chatbot state/idempotency, and only the supporting-record tables needed by enabled policies. Rebuild SQLite tables in a transaction only where changed constraints require it. Preserve all existing primary keys and map legacy statuses/records without inventing historic decisions.
3. **Policy and leave services:** seed illustrative, configurable demo policy rows; implement shared policy/date/balance/overlap validation and entitlement accounting. Use the configured `Asia/Kolkata` timezone, configurable annual entitlement period, optional holiday calendar, and policy-specific calendar/working-day rules. Keep event-based and earned leave separate from ordinary annual allocations. Keep manual and chatbot submission on the same service.
4. **Authentication and authorization:** add HR, safe role redirects, a unique active server-side session per user, JWT session ID/role validation, expiry cleanup, server logout/revocation, HttpOnly cookie authentication, and CSRF protection. Do not invalidate an existing session on duplicate login; permit different users and same-browser tabs. Add an HR-audited recovery/revocation route for abandoned sessions.
5. **Leave decisions and notifications:** record immutable decision history; support manager approve/reject with reasoned rejection, HR rejection of manager-approved requests only, exact restoration of the recorded deduction, atomic updates, and recipient-scoped notifications. Reject HR approval, HR rejection of pending requests, manager override of HR decisions, duplicates, self-approval, and unauthorized alternate-manager decisions.
6. **Delegation and HR controls:** support HR-managed eligible backup assignments, manager activation with bounded start/end dates, expiry, routing of existing/new pending work, escalation/assignment when no active backup exists, and audit history. Preserve the primary manager mapping and identify the actual decision maker.
7. **Frontend enhancements:** replace placeholder login brand only when the approved logo is supplied; maintain a single role-aware login, add employee chatbot/policies/status and rejection reason views, manager delegation/decision views, HR policy/mapping/review dashboard, and authorized notification views.
8. **Ollama assistant:** call the local Ollama chat API from FastAPI using configured base URL, model, and timeout. Validate structured intent through Pydantic, retain per-session conversation state, ask for missing details, show policy-backed summaries, require explicit confirmation, revalidate and submit through the shared leave service, and prevent duplicate confirmations. Restrict supported operations to an allowlist and return the specified manual-form fallback when Ollama is unavailable. Use mocked responses for deterministic tests; run a separate live test only against the available local Ollama service.
9. **Compatibility, testing, and docs:** keep existing route callers functional while migrating the frontend to cookie auth; update API schemas/routes together. Test legacy backup/migration data preservation, all listed UATs, authorization, race/replay handling, CSRF/session expiry, policy calculations, document access when applicable, notifications, and Ollama error cases. Update README, create the requested BRD addendum, and document demonstration-only policies and remaining limitations.

### Planned API/module mapping

- **Authentication:** `/api/auth/login`, `/logout`, `/me`, `/session`; server-side active-session checks and role dependencies.
- **Employee:** keep compatible leave type, balance, submission and personal history APIs; add policy details, own-request details and employee profile/manager/eligible-policy data.
- **Manager:** assigned/delegated queue, approve/reject-with-reason, and delegation status/configuration.
- **HR:** cross-organization dashboard and filtered records, reject manager-approved only, policies, employee-manager/backup assignments, delegation management, and alternate-manager assignment. There will be no HR approval endpoint.
- **Chatbot:** per-active-session history, message, explicit confirm and cancel; authenticated Employee only.
- **Notifications:** recipient-scoped list and read endpoints. No email, SMS, cloud model, or external LLM.

### Migration plan for existing database

1. Identify the running API process and stop it before writing the database.
2. Use SQLite's backup API to create a verified backup before the first schema write; never delete or replace the source database as a shortcut.
3. Record and validate schema version; migrate in a transaction and test against a copy of the real database before applying it to the working file.
4. Preserve user IDs/password hashes/mappings, leave type and request IDs, exact request dates/reasons/day counts, recorded actor/time, and balance values. Migrate statuses only according to the explicit mapping above.
5. Store legacy decision-history entries using their existing actor/timestamp where available. Do not synthesize missing historical decision facts.
6. Add policy/entitlement records without resetting existing balances. Associate legacy balances/requests to a shared legacy entitlement pool so the existing 4-day used balance remains auditable and accurate.
7. Verify row counts, foreign keys, status counts, balance totals, and login before restarting the app. Keep the pre-migration backup until all migration tests pass.

### Blocking items and decisions

- **Brand asset:** `logo.webp` is present and used on the login screen; keep its original aspect ratio and do not claim the app is an officially deployed company product.
- **Annual entitlement period:** user selected the **calendar year (January–December)**. Store explicit entitlement-period start/end dates so later policy changes do not reinterpret existing balances.
- Other eligibility amounts remain explicitly configurable demo placeholders subject to approved HR policy and applicable law. No statutory entitlement should be inferred. Policy defaults should be labeled as illustrative, and policies requiring documents must not appear as submit-ready until a secure document flow exists.
- The local Ollama service/model is available for development. The app must still start and manual leave must still work when Ollama is unavailable; the fallback path is implemented and deterministic assistant behavior is covered by tests.

No application code, schema, database rows, or logo files were changed as part of the enhancement analysis itself. The implementation and validation completed afterward are recorded below.

### Implementation completion and verification

- Implemented all three roles, role-protected employee/manager/HR routes, calendar-year policy pools, date/holiday/document/eligibility validation, manager decisions, HR rejection with recorded-balance restoration, recipient-scoped notifications, backup assignments/delegations, manager mapping, HR entitlements, HR session revocation/audit, private uploads, and the Ollama chat workflow with explicit idempotent confirmation.
- Added versioned migration support through schema version 3. The actual local database was migrated only after stopping its previous API process. A verified pre-migration SQLite backup was created; afterward the database passed `integrity_check` and `foreign_key_check`, contained 3 employees, 2 managers, 1 HR account, 21 policies, and retained both original decided requests and the original used balance. One synthetic pending request was added by idempotent demo seeding.
- Backend validation: `18 passed` with Pytest. The tests include migration preservation and legacy pending-balance repair, cookie/CSRF/session checks, role enforcement, backup delegation and decisions, HR rejection restoration, immutable submission-time balance handling, non-overlapping balance periods, private upload type/size/ownership checks, required-document submission, and chatbot idempotency.
- Frontend validation: production build succeeded and Oxlint completed without warnings.
- Runtime checks: the local API health endpoint responded and OpenAPI listed 52 routes; employee and HR dashboards rendered in the browser; Ollama returned a live employee balance response.
- Local services are running at `http://localhost:5173` and `http://localhost:8000`. Remaining operational tasks are to replace demo credentials/policies before any real use and maintain local database/document backups.
- Known scope limits: accrual and carry-forward fields are configurable but do not trigger automatic processing; some HR eligibility, event-entitlement, and decision-history operations are API-only; email/SMS delivery and production deployment hardening are not included.
