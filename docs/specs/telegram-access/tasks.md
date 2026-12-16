# Verification

- [x] Check admin-only read, update and bot identity checks with synthetic API clients. Test invalid IDs, concurrent edits and persistence.
- [x] Check subscription commands, queue creation, cancellation before retry, publication deduplication and private review with fake Telegram clients.
- [x] Run isolated backend and frontend checks and inspect the local desktop and narrow layouts of the dedicated Telegram sidebar page.
- [x] Document activation and recovery for operators. Verify no real secrets or recipient IDs are staged.
- [x] Check the delivery summary for empty queues, mixed delivery outcomes and cancelled recipients.

## Local verification

The isolated backend suite passed 506 tests and 23 subtests using SQLite and a
disposable PostgreSQL 17 cluster. Eight SQLite datetime deprecation warnings
remain. The frontend passed 67 tests, the production build and four hosting
checks. Browser checks covered keyboard navigation, validation, previewing the
audience, saving, reloading and layouts from 320 to 1380 pixels wide. All local
notification tests used synthetic clients. No live alert was sent.

## Release checks

Verify the stored open-mode access policy and active subscriptions after deployment.
Keep personal IDs out of Git and test fixtures. Record the authorized single-chat
connection test separately from automated incident delivery.
