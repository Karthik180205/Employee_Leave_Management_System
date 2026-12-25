# Technical Document

## Runtime and stack

| Layer | Implementation |
| --- | --- |
| Frontend | React 19, Vite, React Router, Axios, Bootstrap, `react-markdown`, `remark-gfm` |
| API | Python, FastAPI, Pydantic, SQLAlchemy |
| Persistence | SQLite by default |
| Authentication | Cookie-based JWT session, server-side session record, Argon2 password hashes, CSRF header validation |
| Assistant | Configurable local Ollama HTTP API with a rule-based fallback |
| Exports | Browser-side PNG/PDF generation and CSV table export |
| Validation | Pytest / FastAPI TestClient, Oxlint, Vite production build |

See [API_Documentation.md](./API_Documentation.md) for the current operation inventory and request shapes.

## Prerequisites

- Windows 10/11 with PowerShell.
- Python 3.12 or newer.
- Node.js 20.19 or newer and npm.
- Optional: local Ollama and the configured model.

## Setup and run (PowerShell)

From the repository root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
npm.cmd --prefix frontend install
.\.venv\Scripts\python.exe -m backend.seed
```

Edit `.env` and replace `JWT_SECRET` with a private random value. Keep `.env` and production data out of source control. The default database is `backend\leave_management.db`. The API startup runs versioned schema upgrades and stores a verified backup under `backend\backups\`. Review the backup and database before migrating an existing installation.

Terminal 1:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --host localhost --port 8000
```

Terminal 2:

```powershell
Set-Location frontend
npm.cmd run dev -- --host localhost --port 5173
```

Open `http://localhost:5173`. API health is `http://localhost:8000/health`; interactive OpenAPI documentation is `http://localhost:8000/docs`.

## Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `JWT_SECRET` | Empty (API startup fails) | Private signing key. Never use the sample placeholder in an operational deployment. |
| `JWT_EXPIRE_MINUTES` | `60` | Session/JWT lifetime. |
| `FRONTEND_ORIGINS` | `http://localhost:5173` | Comma-separated CORS origins allowed to send credentials. |
| `DATABASE_URL` | `sqlite:///backend/leave_management.db` | SQLAlchemy connection URL. |
| `BUSINESS_TIMEZONE` | `Asia/Kolkata` | Business-date calculation timezone. |
| `SESSION_COOKIE_NAME` | `leave_session` | HttpOnly session-cookie name. |
| `CSRF_COOKIE_NAME` | `leave_csrf` | CSRF-cookie name; echoed as `X-CSRF-Token` for writes. |
| `SESSION_COOKIE_SECURE` | `false` | Set `true` when served over HTTPS. |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Local Ollama base URL. |
| `OLLAMA_MODEL` | `llama3.2:3b` | Model used for extraction and status checks. |
| `OLLAMA_TIMEOUT_SECONDS` | `60` | Request timeout for intent extraction; the status check is capped at 3 seconds. |
| `DOCUMENT_STORAGE_DIR` | `backend/private_documents` | Private file-storage directory outside the frontend static root. |
| `MAX_DOCUMENT_SIZE_BYTES` | `10485760` | Maximum upload size (10 MiB by default). |
| `VITE_API_BASE_URL` | `http://localhost:8000/api` | Frontend API base URL; set in `frontend/.env.local` when needed. |

## Database, migrations, and seeding

- SQLAlchemy models are in `backend/models.py`; the default engine/session is in `backend/database.py`.
- Startup runs `backend/migrations/versions/v0002_enhancements.py` and the additive feedback migration `v0003_feedback.py`.
- Migration code creates and integrity-checks a backup before its legacy-table rebuild and preserves existing users, requests, decisions, and balances.
- `python -m backend.seed` is idempotent for demo accounts and policies. It preserves existing credentials and history, consolidates legacy employee-facing policies, and migrates recorded approved usage to the matching seeded pools.
- Before production use, define a migration/backup/restore procedure and protect both SQLite and uploaded files. Tests use isolated temporary/in-memory databases; they do not migrate or seed the user's operational database.

## Authentication and request security

1. The login endpoint verifies the password hash and creates a server-side session.
2. The JWT is held in an HttpOnly cookie; the CSRF cookie is readable by the frontend.
3. `frontend/src/services/api.js` sends credentials and echoes the decoded CSRF cookie as `X-CSRF-Token` for POST/PUT/PATCH/DELETE (except public login).
4. Middleware rejects a missing or mismatched CSRF token. Role dependencies enforce employee, manager, and HR access; data services additionally scope records by ownership/reporting assignment.
5. Successful login replaces the user's previous active session. Logout/password change/HR revocation invalidate server-side session state.

Errors use an explicit JSON `detail` response where applicable. Typical status codes are 401 (not signed in), 403 (role/CSRF/eligibility), 404 (not found or deliberately hidden private resource), 409 (workflow conflict/duplicate), 413 (upload size), 415 (document type/signature), and 422 (validation).

## Assistant flow

- `backend/services/chat_service.py` performs bounded local Ollama extraction and safe fallback parsing. Its status helper queries `/api/tags` with a maximum three-second timeout and reports both daemon and configured-model availability.
- `backend/routes/chat.py` stores a session-scoped transcript/draft; only employees can call these routes.
- `validate_leave_submission` in `backend/services/leave_service.py` is authoritative for both initial and edited drafts. The chat confirmation route calls `submit_leave_request` with a stable confirmation ID for idempotency.
- A pending draft is not a leave request. Required documents must be uploaded and passed to confirmation. Confirmation revalidates policy/balance/overlap and associates documents.
- The current model stores one conversation per authenticated session. New Chat and Clear Conversation reset it; no archived thread picker exists.
- `frontend/src/components/EmployeeChat.jsx` safely renders Markdown/GFM without enabling raw HTML. Scroll follow is conditional on the reader being near the transcript bottom.

## Frontend build and test commands

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests -q
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend run build
```

`npm run lint` is Oxlint. There is no separate React component-test script in this repository. API behavior is covered with FastAPI TestClient; UI behavior needs browser/manual verification. Record unrun cases as Not tested in [Test_Cases.md](./Test_Cases.md).

## Known limitations

- This is a local learning/demo application, not a certified HR/payroll product.
- Demo leave entitlements, document thresholds, dates, and credentials are synthetic and must be reviewed by HR.
- No public account creation, password recovery email, SMS delivery, or production hosting/monitoring controls are included.
- Ollama is local and optional. The application uses a rule-based fallback when it or its model is unavailable.
- The assistant supports one active conversation per authenticated session and has no archived conversation browser.
- PNG/PDF and CSV export generation is client-side; the exact download behavior depends on the browser. The calendar grid itself is the image/PDF target.
- The frontend build currently reports a non-fatal large-chunk advisory; lint and build still complete successfully.
