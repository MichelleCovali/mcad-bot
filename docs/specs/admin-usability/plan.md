# Administration usability and review tools

## Scope and compatibility

Port the cleanup feature's useful changes onto main snapshot `2af0f17`.
Keep the grouped admin navigation, published incident editor, AI progress
recovery, cost chart, Telegram access policy and all existing notification
formats and routes. Do not enable external workers, change default notification
formats, change moderation rights, modify incident selection or run live AI.
No database migration is needed.

1. Translate remaining Russian guides, update paths and describe safe local
   setup without changing operational behavior.
2. Serve frontend module and stylesheet MIME types explicitly, independent of
   Windows registry MIME mappings. Verify with a mocked incorrect guess.
3. Group AI search actions and run results so operators can distinguish
   paused, blocked, active, finished-with-gaps, and unknown coverage. Keep the
   full usage view and background request recovery, preserve drafts and controls.
4. Clarify who receives alerts, selected message format, configured vs tested
   connection, editor permissions and single-chat test destination. Retain all
   existing access controls and configuration. Organize Telegram into
   Connection & alerts and Users & access views, with the test action visible
   alongside bot diagnostics and explicit open/restricted mode choices. Keep
   access edits mounted when users switch views.
5. Keep the existing manual incident editor for verified additions; retire the
   branch-only read-only missed-event inbox and its API. Preserve the existing
   Telegram command, stored submissions and migrations.

## Verification checklist

- [x] English guides and local setup checked against current code and flags.
- [x] MIME regression and existing static/API behavior pass.
- [x] AI summary and remaining-gap UI tests pass; existing polling, usage,
  access and update regression tests pass.
- [x] Telegram routing descriptions and auth/access regression tests passed
  in the original integration.
- [x] Verify removal of the branch-only inbox without changing bot submissions,
  notification behavior or schema (54 targeted backend tests and 80 frontend
  tests passed). The full incident creation regression suite is checked below.
- [x] Original full isolated backend and frontend suites, build and Sites checks run.
- [x] Verify the revised Telegram render states, mode choices, connection and test gates,
  retained permissions and full regression suite, including manual incident creation.
- [ ] Browser walkthrough (desktop/mobile); Chromium binary and Playwright were
  unavailable in the local environment. Visual and interaction acceptance checks
  remain for the operator.

## Historical isolated verification results (before inbox removal)

Compared with main archive `2af0f17`: backend **581 passed**, 16 opt-in
skipped, 23 subtests passed, 8 dependency warnings. Frontend **82 passed**.
The production frontend build and four Sites checks passed. The new inbox
test submits links through the real command handler with external HTTP
blocked, checks admin/reviewer/anonymous access, pagination, and absence of
candidate/publication/delivery events. The frontend test proves links are
escaped text with no anchor or embedded content. Notification routing
remains unchanged; the API exposes two non-secret configuration fields.

The local API server started and returned health 200; no Chromium binary
was available, so no successful browser walkthrough or screenshot is claimed.
No live Telegram, paid AI, PostgreSQL, private workbook, or Docker/container
test was performed. These results do not prove worldwide discovery recall.
Use the Windows guide and CI before merge.


## Follow-up verification (inbox removal and Telegram usability)

- Isolated backend: **581 passed**, 16 opt-in skipped, 23 subtests passed,
  eight existing dependency warnings. The original bot submission is still saved,
  and the retired admin endpoint returns 404. Original manual incident creation,
  notification and access regression tests remain green.
- Frontend: **82 passed**. Static rendered-state checks cover the missing-token,
  disabled-worker, test result, webhook and busy states; explicit access mode
  choices; both view panels staying mounted; and absence of the removed inbox.
- Production build and all four Sites checks passed; the local isolated API
  returned health 200 and served `/admin` with HTTP 200.
- Still required: actual desktop/mobile interaction check including switching
  views with a partially edited access list, keyboard navigation, and confirming
  receipt of a dedicated test bot message. No live Telegram, paid AI, Postgres,
  private workbook or container test was performed in this follow-up.
