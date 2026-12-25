# UI/UX Document

## Design intent

The interface is a restrained, responsive employee portal. It retains the existing white surface, pale neutral canvas, and teal accents. The logo asset remains the supplied horizontal MOURI Tech logo and is never edited, cropped, stretched, or replaced with a generated approximation.

## Visual tokens

| Token | Value | Use |
| --- | --- | --- |
| `--ink` | `#20313a` | Primary text |
| `--muted` | `#6d7b83` | Supporting text |
| `--line` | `#e6ebed` | Borders and separators |
| `--teal` | `#167568` | Primary accent |
| `--teal-deep` | `#10584f` | Active/hover emphasis |
| `--surface` | `#ffffff` | Cards, sidebar, forms |
| `--canvas` | `#f5f7f8` | Main page background |

Typography follows the Bootstrap/system UI stack. Controls use visible focus states, standard form labels, and an 8-pixel rhythm for gaps and padding. Status colors retain their distinct meaning: amber for pending, green for manager approval, and red shades for rejection.

## Navigation

- The expanded side navigation is 232 px; collapsed is 168 px so the original wordmark remains fully legible in both states.
- The sidebar is white with existing teal active-state styling. The collapsed rail hides text labels but keeps icon labels available to assistive technology and tooltips.
- Desktop collapse is persistent across page navigation/reload. Mobile uses a slide-in drawer, backdrop, close control, and Escape handling.
- The profile area retains the current user identity, role, password action, and confirmed sign-out.
- The mobile top bar uses the same original logo and retains the hamburger/menu controls.

## Assistant workspace

- The dedicated assistant uses the available page height. On desktop, the conversation and composer occupy a wide pane beside a distinct application panel; on narrow screens, the panes stack without clipping.
- The application panel keeps the active draft or submitted status visible beside the chat and links directly to application history.
- The heading shows whether Ollama is checking, ready, missing its configured model, unreachable with local-rule fallback available, or not checkable.
- Conversation content scrolls independently from the composer. New content follows automatically only near the bottom; otherwise, a Jump to latest button appears.
- Assistant Markdown/GFM supports paragraphs, lists, links, and horizontally scrollable tables. Raw HTML is not enabled.
- Suggestions are compact white chips with small teal/neutral line icons, not generic bright-blue buttons.
- The request review card uses an emphasized pale-teal surface in the application panel and presents counted duration, reason, balance effect, manager, policy details, and supporting-document control. Category/date/reason fields appear only in edit mode.
- Confirm and submit remains a separate, explicit action. A successful submission provides in-app links to history, calendar, and balances.
- New Chat and Clear Conversation are separate, clearly labeled actions; both require confirmation before resetting the session's single stored thread/draft. A submitted leave request remains unchanged.
- Keyboard behavior: Enter sends, Shift+Enter inserts a line break. Text fields have accessible labels; status/error messages announce through live regions.

## Calendar and dashboard

- Calendar weekday columns remain Monday–Sunday. Date cells are generated from the selected month/year regardless of event results.
- Weekends retain the muted neutral background; today retains the existing highlight; adjacent month dates are muted.
- Events preserve their existing status colors and details modal; multi-day events repeat on every covered day.
- Filters affect events, not the date grid. A no-match message supplements but never replaces the calendar.
- The timeline may use an empty state because it represents actual requests.
- Export controls are outside the captured calendar grid. PNG/PDF captures the complete selected-month grid; CSV uses the corresponding filtered table data.

## Sign-in, forms, and feedback

- The login logo scales proportionally in a white container without a simulated image card.
- Form validation remains server authoritative; client controls give immediate accessible labels and error context.
- Feedback uses category/rating/subject/description inputs and only displays the current user's entries to that user; HR receives review controls.
- Dashboard and table layouts remain role-specific. This enhancement does not alter approval workflow, balances, or authentication.

## Real application screenshots

No screenshots are currently published. Only include images captured from a running local application with synthetic demo data; do not interpret empty calendar cells as a missing calendar.
