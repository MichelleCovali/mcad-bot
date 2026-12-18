# Integration notes

Source archives: main `2af0f17e3f0ddc72b4395e182ffb112f57da76a9`;
old cleanup branch `9e5dacc1c4fb013be2da42b4451fa2de0ab56431`.
The earlier branch snapshot `850a18a` is a comparison reference, not a proven
Git common ancestor. ZIP downloads do not contain commit graphs. Comparing file
bytes against that reference found 13 changed files in the cleanup branch, ten
of which also changed in main; three were cleanup-only and 72 were main-only.

Use `feature/admin-usability-and-review-tools`, based on current main.
The old cleanup edits were ported selectively rather than replacing main files.
In particular, keep the newer AI background progress reconciliation, usage
chart, grouped navigation, published incident editor, Telegram access and
listed-editor rights, delivery history, and migrations 13/14. Keep all existing
notification types and delivery decisions. No migration or external service
activation is included. Keep the table and bot command introduced by
main's migration 14; the separate admin inbox was retired after manual review.

The older quick-action layout and separate generic Settings page were not
ported: main intentionally uses grouped sidebar navigation and already has
dedicated Telegram and published-incident pages. The new search views retain
all existing settings and cost details. Translation changes were updated
against current paths and server settings.

Reviewable commits:
1. Translate and align local administration guides with main.
2. Serve frontend module/style MIME types explicitly.
3. Clarify discovery status and separate activity, settings and costs.
4. Explain Telegram audiences and delivery configuration without changing alerts.
5. Present a read-only inbox for saved missed-event submissions (subsequently
   withdrawn in favor of the existing manual incident editor).
6. Remove the branch-only inbox, its API and frontend data client while preserving
   main’s Telegram submission command and table.
7. Separate connection and alerts from user access, make mode choices explicit,
   and retain every existing action and permission guard.

The scope, acceptance checks and verification boundaries are recorded in
[plan.md](plan.md). Further work should be separate: evaluate live AI accuracy
with a held-out labeled corpus, verify private editor actions using a dedicated
test bot. A separate submission workflow is out of scope.
