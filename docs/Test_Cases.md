# Test Cases and Verification Record

## Automated checks

| Command / suite | Coverage | Recorded result |
| --- | --- | --- |
| `.\.venv\Scripts\python.exe -m pytest backend\tests -q` | Auth/session/CSRF, role checks, leave validation/decisions, balances, delegation, documents, assistant, calendar authorization, feedback, migration, seed | **43 passed**; four existing Starlette deprecation warnings; no failures. |
| `npm.cmd --prefix frontend run lint` | Oxlint frontend source | **Passed**. |
| `npm.cmd --prefix frontend run build` | Production Vite bundle | **Passed**; Vite reports a non-fatal >500 kB chunk advisory. |

The tests use synthetic accounts and isolated/in-memory or temporary databases. The suite does not run migrations against the user's real database.

## Focused backend tests

| Test | Coverage | Result |
| --- | --- | --- |
| `test_chat_ollama_status_reports_the_configured_model` | Ollama tags response identifies the configured model | Passed with a mocked local tags response; does not claim that Ollama is installed on this host. |
| `test_chat_draft_edit_is_validated_and_used_when_confirmed` | Request facts, manager/policy details, valid edit, invalid edit preserving the previous draft, edited data used at explicit submit, no stale pending card after submit | Passed. |
| `test_chat_confirmation_is_explicit_and_idempotent` | No implicit application creation; repeated confirmation creates one request | Passed. |
| `test_chat_requires_documents_in_chat_before_confirming` | Policy-required file must be uploaded before confirmation | Passed. |
| `test_calendar_includes_rejected_only_when_requested_and_validates_date_range` | Default status selection and range errors | Passed. |
| `test_leave_calendar_is_scoped_to_employee_and_authorized_team` | Employee and manager scope | Passed. |

Other workflow tests are listed by the full test suite under `backend/tests/test_auth.py`, `test_leaves.py`, `test_enhancements.py`, `test_calendar.py`, `test_feedback.py`, `test_migrations.py`, `test_security.py`, and `test_seed.py`.

## Browser/manual acceptance

| ID | Scenario | Result |
| --- | --- | --- |
| UI-01 | Expanded and collapsed sidebar both show the complete original logo and preserve the white/teal theme | Verified in the running preview at 1440 px: expanded/collapsed widths were 232/168 px and the complete logo remained visible. No screenshot published because saved captures distorted the viewport. |
| UI-02 | Assistant page fills the viewport, shows actual Ollama/model status, and retains a visible composer while transcript scrolls | Partially verified: Ollama status, draft card, transcript, and composer were visible at 1440 × 1000. Viewport fill and transcript scrolling were not separately verified; saved captures distorted the viewport. |
| UI-03 | Assistant Markdown links/lists/tables render without raw HTML | Build/lint passed; interactive renderer check not completed. |
| UI-04 | Edit a draft and confirm; invalid changes do not overwrite the last valid draft | Valid draft edit and revalidation exercised in the local browser; the request was not submitted. Backend integration test covers invalid-edit preservation. |
| UI-05 | Assistant keeps chat/composer beside the application panel on desktop and stacks clearly on narrow screens | Verified with synthetic browser data at 1440 × 1000, 900 × 900, and 390 × 844. Draft, empty, and submitted panels rendered; edit form and history link worked; no horizontal overflow. No request was submitted. |
| CAL-01 | Empty month, zero-result filters, leap/non-leap February, Today, December-January navigation, multi-day/cross-month events, event modal, and timeline | Passed in earlier isolated browser verification. |
| EXP-01 | Downloaded calendar PNG/PDF contains the entire selected month's calendar | Not verified: browser automation did not surface the download event in the earlier run. |
| EXP-02 | CSV export contains the full filtered table data | Not tested in the current verification record. |
| MOB-01 | Mobile navigation drawer and assistant layout at narrow viewport | Not tested in the current verification record. |
| OLL-01 | Real host Ollama daemon/model availability and live natural-language extraction | Not tested here; status endpoint is tested with a mocked tags response. |

Do not mark a manual scenario Passed unless it was exercised in a real running application. Incomplete or viewport-distorted screenshots were removed and are not published.

## Running the checks

Run from the repository root in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests -q
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend run build
```
