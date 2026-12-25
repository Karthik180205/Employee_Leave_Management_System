# Requirements Response

This document maps the supplied project requirements to implemented behavior and evidence. "Implemented" means the corresponding code path exists; it does not claim that every browser/device combination or external service has been tested.

| ID | Requirement | Implementation / reference | Evidence / limitation |
| --- | --- | --- | --- |
| R-01 | Role-based employee, manager, and HR workflows | Role dependencies in `backend/routes`; role-aware React routing/navigation | Full backend suite: 43 passed. |
| R-02 | Preserve the existing MOURI Tech identity | Existing `logo.webp` remains the only logo asset; login uses proportional sizing | UI screenshot verification recorded in [Test_Cases.md](./Test_Cases.md) after capture. |
| R-03 | Compact sidebar with full logo when expanded and collapsed | `Navbar.jsx`, `.sidebar-logo-full`, 232 px expanded / 168 px collapsed | Collapsed state must be visually checked in a browser; no cropped-logo element remains. |
| R-04 | Dedicated, spacious employee assistant | `AIAssistant.jsx`, `.assistant-page`, standalone chat layout | Browser checked with isolated synthetic data; see test record. |
| R-05 | Report actual Ollama and configured model availability | `GET /api/chat/status`, `get_ollama_status` | Status computation is unit-tested with a mocked local Ollama tags response. Real Ollama availability depends on the host. |
| R-06 | Support assistant Markdown, lists, and tables without raw HTML | `react-markdown` + `remark-gfm`, no raw-HTML plugin | Frontend lint/build pass; actual Markdown rendering is browser-checked where noted. |
| R-07 | Keep conversation scrolling independent and avoid yanking readers from older messages | Transcript scroll container and near-bottom check | Browser interaction evidence appears in the test record; automated React tests are not configured. |
| R-08 | Contextual suggestions and relevant post-submit links | State-specific suggestions; links to history, calendar, balance | Browser check is recorded in the test record. |
| R-09 | Editable chat request details with full policy context | `PATCH /api/chat/draft` and server revalidation; card shows duration, balance/entitlement, manager, policy | Added test covers valid edit, invalid edit retaining prior draft, and confirmation using the edited values. |
| R-10 | Required supporting documentation and explicit confirmation | Existing upload/confirm workflow; final submit calls the shared leave service | Backend tests cover required document and idempotent confirmation. |
| R-11 | Keep monthly calendar visible without events or after zero-result filters | Month dates generated independently of event list; full-grid export target | Earlier isolated browser checks cover empty month, filters, month navigation, leap year, cross-month events, modal, and timeline. Download-event capture itself was not verified. |
| R-12 | Preserve approval, balances, authentication, and role scope | Existing service layer and role dependencies retained; chat edits use shared validation | Full backend suite: 43 passed. |
| R-13 | Complete project/technical/API/UI/architecture/test documentation | Documents under `docs/`; README index | Documentation links and original BRD copy are checked before completion. |
| R-14 | Real, not synthesized, UI screenshots | Local app screenshots with seeded demo data only | Published only if the local browser capture can be written and checked. |

## Explicit constraints

- Root `Employee_Leave_Management_Detailed_BRD.pdf` remains the source BRD and is not rewritten. `docs/BRD.pdf` is an exact copy for the documentation set.
- Chat stores one conversation per authenticated session. New Chat and Clear Conversation both reset it; there is no archived multi-conversation picker.
- Ollama status is factual for the configured local service. A successful status check in tests uses a mock; an actual model must be installed and reachable on the target computer.
- No change was made to JWT/session policy, role permissions, approval workflow, entitlement defaults, or database records.
