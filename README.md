# Employee Leave Management System

A local demonstration application for employee leave requests, manager decisions, and HR administration. It implements the original BRD plus the addenda in [docs/BRD_Addendum.md](./docs/BRD_Addendum.md) and [docs/UI_UX_Enhancement_Addendum.md](./docs/UI_UX_Enhancement_Addendum.md). This remains a learning/demo project, not a production HR system.

## Project documentation

- [Functional Document](./docs/Functional_Document.md) — roles, user journeys, policies, and feature behavior.
- [Technical Document](./docs/Technical_Document.md) — setup, configuration, security, database, and validation.
- [UI/UX Document](./docs/UI_UX_Document.md) — visual system, responsive navigation, assistant, and calendar interactions.
- [Architecture Document](./docs/Architecture_Document.md) — system context, data flow, and trust boundaries.
- [Requirements Response](./docs/Response_Document.md) — implementation and evidence mapping.
- [API Documentation](./docs/API_Documentation.md) — routes, authorization, parameters, request schemas, and success responses.
- [Test Cases](./docs/Test_Cases.md) — automated results and explicit manual-test limitations.
- [Original BRD PDF](./Employee_Leave_Management_Detailed_BRD.pdf) and [documentation copy](./docs/BRD.pdf).

## Features

- Employee, Manager, and HR roles with role-protected dashboards.
- Compact, collapsible role-aware side navigation with the complete supplied MOURI Tech logo in both states.
- Global page export to PNG and PDF, plus filtered, role-scoped table records to CSV.
- Leave request search, category/status/date filters, sorting, pagination, and an auditable decision timeline.
- Role-scoped monthly leave calendar and timeline for personal, assigned-team, or organization schedules, plus private feedback submission and HR review.
- Minimal responsive sign-in page with the original logo, accessible password visibility control, and loading/error feedback.
- Sidebar profile menu with confirmed sign-out and secure password changes; password changes revoke the current session.
- Role dashboards use responsive summary cards, status tables, and dismissible success/error notifications.
- Four standard leave choices—Casual, Sick, Paid, and Unpaid—plus Maternity with HR-managed eligibility and entitlement.
- Separate calendar-year balances for Casual (6 days), Sick (12 days), and Paid Leave (15 days); Unpaid has no annual balance cap. These are illustrative demo defaults, not legal entitlements.
- Employee leave submission, policy checks, leave history, supporting documents, and in-app notifications.
- Manager approval/rejection with a required rejection reason, HR rejection with balance restoration, and delegation to an HR-assigned backup manager.
- Single-active-session authentication using HttpOnly cookies and CSRF protection; successful password sign-in replaces the account's previous session, while logout and HR revocation are server-side.
- Employee assistant with Markdown/GFM responses, context-aware suggestions, near-bottom-only transcript scrolling, actual Ollama/model status, editable and server-revalidated request cards, and links to request history/calendar/balances. It reports per-category balances, collects leave category/dates/reason, requests policy-required documents, and submits only after explicit confirmation. A local rule-based flow supports basic applications and lookups when Ollama is unavailable.
- SQLite migration with a verified pre-migration backup and preservation of existing users, leave requests, decisions, and balances.

## Technology

- **Frontend:** React, Vite, Bootstrap, React Router, Axios, React Markdown/GFM
- **Backend:** Python, FastAPI, SQLAlchemy, Pydantic, PyJWT, Argon2
- **Database:** SQLite
- **Assistant:** Local Ollama (`llama3.2:3b` by default)
- **Tests:** Pytest and FastAPI TestClient

## Prerequisites

- Python 3.12 or later
- Node.js 20.19 or later and npm
- Windows PowerShell, a browser, and (optionally) Ollama

## Setup

Run from the workspace root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Set a private random value for `JWT_SECRET` and a strong, local-only `DEMO_PASSWORD` in `.env`; keep this file local and do not commit it. The seed script uses `DEMO_PASSWORD` only for new demo accounts and preserves existing account credentials. The default database is `backend\leave_management.db`. The first API startup performs the schema migration and stores a verified backup under `backend\backups\`. Review your existing database and backup before starting the enhanced version.

Install frontend packages and initialize the demo accounts/policies:

```powershell
npm.cmd --prefix frontend install
.\.venv\Scripts\python.exe -m backend.seed
```

Seeding is idempotent. It keeps existing account credentials and request history, archives legacy policy choices instead of deleting them, and carries recorded approved usage into the relevant category balances. Back up an existing database before reseeding. Set `DEMO_PASSWORD` before seeding a fresh database.

## Run locally

Start the backend in one PowerShell terminal:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --host localhost --port 8000
```

Start the frontend in a second terminal:

```powershell
Set-Location frontend
npm.cmd run dev -- --host localhost --port 5173
```

- Web application: http://localhost:5173
- API health: http://localhost:8000/health
- API docs: http://localhost:8000/docs

If the API uses a different address, set `VITE_API_BASE_URL` in `frontend/.env.local` (include the `/api` suffix). Keep the frontend origin in `FRONTEND_ORIGINS` in `.env`.

### Optional local assistant

Install/start Ollama and make the configured model available:

```powershell
ollama pull llama3.2:3b
```

Configure `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, and `OLLAMA_TIMEOUT_SECONDS` in `.env` if needed. If Ollama is unavailable, the assistant can still gather a category, ISO dates, and reason through follow-up questions; it uses the same server-side validation and still requires the employee to attach any required document and explicitly confirm.

## Demo accounts

Synthetic demo-only credentials (do not reuse outside this local application):

| Role | Email |
| --- | --- |
| Manager | `manager.one@example.com` |
| Employee | `employee.one@example.com` |
| Manager | `manager.two@example.com` |
| Employee | `employee.two@example.com` |
| Employee | `employee.three@example.com` |
| HR | `hr@example.com` |

Passwords are stored as Argon2 hashes. Demo policies are illustrative; HR must confirm legal and company policy before real use.

## API overview

All application endpoints use `/api`. Authentication is cookie-based; write requests require the CSRF cookie value in `X-CSRF-Token`.

| Area | Endpoint examples |
| --- | --- |
| Authentication | `POST /api/login`, `GET /api/me`, `POST /api/logout`, `POST /api/auth/change-password` |
| Employee | `GET /api/leave-types`, `GET /api/leave-balance`, `POST /api/leaves`, `GET /api/leaves/my` |
| Documents | `POST /api/documents/upload`, `GET /api/documents/{id}/download` |
| Manager | `GET /api/leaves/team`, `PUT /api/leaves/{id}/approve`, `PUT /api/leaves/{id}/reject`, `/api/manager/delegations` |
| HR | `/api/hr/dashboard`, `/api/hr/employees`, `/api/hr/leaves`, `/api/hr/leave-policies`, `/api/hr/backup-assignments` |
| Notifications | `GET /api/notifications`, `PUT /api/notifications/{id}/read` |
| Assistant | `GET /api/chat/status`, `GET /api/chat/history`, `POST /api/chat/message`, `PATCH /api/chat/draft`, `POST /api/chat/confirm`, `POST /api/chat/cancel`, `POST /api/chat/clear` |
| Calendar | `GET /api/leaves/calendar` (date range, status, and leave type; HR can also filter by employee or manager), `GET /api/leaves/calendar/leave-types` |
| Feedback | `POST /api/feedback`, `GET /api/feedback/my`; HR review at `GET /api/hr/feedback` and `PATCH /api/hr/feedback/{id}` |

## Operational notes

- Uploads are limited to PDF/JPEG/PNG files, 10 MB per file by default, stored outside the static web root, and served only after an ownership/role check. `DOCUMENT_STORAGE_DIR` and `MAX_DOCUMENT_SIZE_BYTES` are configurable.
- SQLite and uploaded documents are local private data. Back up and protect both directories.
- The default calendar-year pools are illustrative, not legal advice. Sick requests of three or more days require supporting documentation by default; Maternity requires HR eligibility, a balance, and documentation. HR can change document thresholds and entitlements.
- Maternity has no automatic/default entitlement. HR must review the applicable company policy, record employee eligibility, and assign an annual balance before it can be requested.
- The system has no public account registration, email/SMS delivery, or production hosting controls. Review access, retention, privacy, and recovery requirements before production use.
- The assistant keeps one conversation per authenticated session. New Chat and Clear Conversation reset that thread and any unsubmitted draft; the application does not currently archive multiple conversations.
- The monthly calendar always displays the full selected month even when no events match. Calendar PNG/PDF export targets the complete month grid; downloaded-file behavior can vary by browser.

## Validation

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests -q
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run lint
```

The recorded full backend result is 43 passing tests. The frontend lint and production build pass; the build currently emits a non-fatal large-chunk advisory. Browser/download limitations and untested cases are listed in [docs/Test_Cases.md](./docs/Test_Cases.md).

