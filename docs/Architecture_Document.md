# Architecture Document

## System context

```mermaid
flowchart LR
  Employee[Employee browser]
  Manager[Manager browser]
  HR[HR browser]
  React[React + Vite UI]
  API[FastAPI application]
  Auth[JWT cookie + session / CSRF]
  Services[Leave, policy, decision, chat, feedback services]
  DB[(SQLite database)]
  Files[(Private document directory)]
  Ollama[Optional local Ollama]

  Employee --> React
  Manager --> React
  HR --> React
  React -->|credentialed JSON + CSRF| API
  API --> Auth
  API --> Services
  Services --> DB
  Services --> Files
  Services -. intent extraction / health status .-> Ollama
```

## Components

### Frontend

- React entry point and route tree: `frontend/src`.
- Shared role-aware navigation: `frontend/src/components/Navbar.jsx`.
- Axios client and CSRF/401 handling: `frontend/src/services/api.js`.
- Role pages use API responses and route state; the API remains the authorization boundary.
- `EmployeeChat.jsx` owns transcript, loading/status state, request-card editing, document upload, explicit confirmation, and navigation links.
- `LeaveCalendar.jsx` owns selected-month navigation and date-grid generation; events are fetched and filtered separately.
- Browser-only page export targets the page or the specific calendar grid as configured by each page.

### Backend

`backend/main.py` registers authentication, employee, manager, HR, notification, document, assistant, calendar, and feedback routers under `/api`. It also runs the versioned startup migrations, credentialed CORS, CSRF middleware, and database-error handling.

```mermaid
flowchart TD
  Browser[React client]
  Middleware[CORS / CSRF / error middleware]
  AuthRoutes[Auth routes]
  RoleRoutes[Employee / Manager / HR routes]
  FeatureRoutes[Chat / Calendar / Feedback / Documents]
  Policy[Policy + leave validation]
  Decisions[Decision / delegation services]
  Models[SQLAlchemy models]
  DB[(SQLite)]
  Private[(Private uploads)]
  AI[Local Ollama or fallback]

  Browser --> Middleware
  Middleware --> AuthRoutes
  Middleware --> RoleRoutes
  Middleware --> FeatureRoutes
  RoleRoutes --> Policy
  RoleRoutes --> Decisions
  FeatureRoutes --> Policy
  Policy --> Models
  Decisions --> Models
  Models --> DB
  FeatureRoutes --> Private
  FeatureRoutes -.-> AI
```

### Persistence

Principal entities include users, server sessions, leave types/policies, date-bounded balances, requests, supporting documents, decision history, notifications, manager-backup assignments/delegations, eligibility, event entitlements, holidays, feedback, and session-scoped chat conversations. Foreign keys and service-level authorization preserve data relationships and access boundaries.

## Authentication and authorization flow

```mermaid
sequenceDiagram
  participant UI as Browser UI
  participant API as FastAPI
  participant Auth as Auth/session service
  participant DB as SQLite
  UI->>API: POST /api/login (email/password)
  API->>Auth: verify Argon2 hash / replace active session
  Auth->>DB: persist session
  API-->>UI: HttpOnly session + CSRF cookies
  UI->>API: authenticated request + credentials
  API->>Auth: verify JWT and server-side session
  API->>API: verify X-CSRF-Token on writes
  API->>API: enforce role and record scope
  API-->>UI: authorized response or explicit HTTP error
```

## Leave request and decision flow

```mermaid
sequenceDiagram
  participant E as Employee
  participant API as FastAPI
  participant S as Leave service
  participant DB as SQLite
  participant M as Assigned manager
  E->>API: POST /api/leaves or /api/chat/confirm
  API->>S: validate dates, policy, overlap, balance, docs
  S->>DB: store pending request and decision record
  API-->>E: pending request
  M->>API: approve or reject with reason
  API->>S: authorize assigned/delegated manager
  S->>DB: recheck balance; record decision; update balance atomically
  API-->>M: updated request
  API-->>E: in-app notification
```

## Assistant flow

```mermaid
sequenceDiagram
  participant E as Employee
  participant UI as Assistant page
  participant API as Chat route
  participant AI as Ollama / fallback
  participant Leave as Leave validation
  participant DB as SQLite
  UI->>API: GET /api/chat/status and /history
  API->>AI: short-timeout /api/tags status
  UI->>API: POST /api/chat/message
  API->>AI: extract intent when available
  API->>Leave: validate draft with missing document allowed
  API->>DB: save session-scoped transcript/draft
  API-->>UI: review card with balance, manager, policy, docs
  E->>UI: edit fields and save
  UI->>API: PATCH /api/chat/draft
  API->>Leave: revalidate changed request
  E->>UI: attach required documents and explicitly confirm
  UI->>API: POST /api/chat/confirm
  API->>Leave: validate and submit idempotently
  API->>DB: persist request and attach documents
  API-->>UI: request ID/status
```

## Trust boundaries and data flow

- Browser to API: credentialed same-origin/CORS HTTP; production should use HTTPS and `SESSION_COOKIE_SECURE=true`.
- API to SQLite: local DB URL; protect file/backup and filesystem permissions.
- API to private uploads: opaque generated storage key, never served as static files, download requires owner or authorized manager/HR access.
- API to Ollama: configured local HTTP service. User text is data to the extraction prompt; the extraction result does not submit or approve a request.
- CSV/PNG/PDF generation occurs in the browser. Do not export sensitive information to an untrusted location.

## Deployment shape and limits

The supported development topology is a Vite dev server and one local FastAPI process using SQLite. The application lacks production-scale deployment controls, observability, password recovery, and archived multi-thread chat. Review the security, retention, availability, concurrency, and legal-policy needs before deployment beyond a local demo.
