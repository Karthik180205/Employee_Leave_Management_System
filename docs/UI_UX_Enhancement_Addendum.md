# UI/UX Enhancement Addendum

This addendum records account and assistant-interface behavior added to the existing learning/demo application. It does not replace the original business requirements document.

## Account and navigation

- The shared role-aware sidebar preserves the white-and-teal appearance, responsive drawer, hamburger collapse control, and icon tooltips while collapsed. Its state persists across page navigation and reloads.
- The navigation uses a compact expanded width and a wider icon-only collapsed rail. Both states show the complete supplied MOURI Tech logo proportionally; no cropped substitute is used. The existing white-and-teal colors are unchanged.
- The sidebar profile menu provides Change password and Sign out. Sign out asks for confirmation and uses the existing server-side session logout.
- Password changes require the current password and an eight-character minimum for the new password. The backend verifies and hashes credentials, prevents reusing the current password, revokes the active session, and clears its cookies. The user returns to sign in.
- Employee, Manager, and HR dashboard summary cards display role-appropriate icons; operation results use dismissible success/error notifications.
- The sign-in screen uses the unchanged MOURI Tech logo with its original aspect ratio, responsive sizing, password visibility control, and accessible loading/error feedback.
- Authenticated pages provide a shared PNG/PDF export menu and CSV export for structured tables. Exports omit controls and temporary alerts; CSV includes every matching filtered record, including records beyond the visible table page.
- Page exports are placed beside each page heading. Calendar and timeline leave markers remain visible in image/PDF exports while filters, navigation controls, and the event-details dialog are omitted.
- Leave request tables provide search, leave-type/status/date filters, sorting, matching-record counts, and pagination. The request timeline uses stored submission and decision timestamps, actor names, and recorded rejection reasons.
- The Leave Calendar navigation provides a monthly grid and timeline with role-scoped events and filters; the Feedback page provides submission/history for all signed-in roles and review tools for HR.

## Leave assistant

- The dedicated assistant uses a tall workspace with an independently scrollable transcript and a composer that remains available. It follows new messages only when the reader is already near the bottom and provides a Jump to latest control otherwise. Enter sends; Shift+Enter inserts a newline.
- Assistant messages render Markdown and GitHub-flavored tables/lists without enabling raw HTML. Suggested prompts are compact, icon-supported actions for supported balance, category, request-status, and policy lookups.
- The assistant reports the actual configured Ollama connection and model availability. The interface explicitly distinguishes an unavailable model from the local rule-based assistance fallback.
- A ready-to-submit request card presents category, dates, counted duration, reason, balance or event-entitlement effects, reporting manager, policy conditions, and required documents. Employees can edit category/dates/reason; the API revalidates the updated request and confirmation reruns authoritative validation.
- New Chat and Clear Conversation both reset the session's single active conversation after confirmation; an unsubmitted draft is discarded and existing submitted leave records are unaffected. The current data model does not archive multiple chat threads.
- Export downloads the complete current transcript as a high-resolution PNG generated in the browser. The image contains chat text only, not credentials or session tokens.
- After submission, the assistant provides links to the request history, leave calendar, and employee balance page.
- Recommended questions include read-only balance, category, request-status, policy, and reporting-manager lookups; post-submission suggestions focus on status, history, and remaining balance.

## API additions

- `POST /api/auth/change-password` — verifies the current password, stores a securely hashed replacement, and revokes the current session.
- `POST /api/chat/clear` — clears the current session's transcript and pending draft.
- `GET /api/chat/status` — employee-only, short-timeout check of Ollama and the configured model.
- `PATCH /api/chat/draft` — employee-only, updates a pending chat request after the normal leave-policy validation.
- `POST /api/chat/cancel` — cancels the current unsubmitted chat draft.
- `POST /api/chat/confirm` — submits only the draft matching the active confirmation ID; idempotent for a repeated confirmation.
- `GET /api/leaves/calendar` — returns date-overlapping, role-authorized calendar events and supports date, status, and leave-type filters; HR may also filter by employee or manager.
- `GET /api/leaves/calendar/leave-types` — returns active leave type names for calendar filters.
- `POST /api/feedback` and `GET /api/feedback/my` — submit feedback and retrieve the current user's feedback history.
- `GET /api/hr/feedback` and `PATCH /api/hr/feedback/{id}` — HR-only feedback filtering and review.

Both endpoints use the existing authenticated session and CSRF protections. No new frontend package is required for PNG export.
