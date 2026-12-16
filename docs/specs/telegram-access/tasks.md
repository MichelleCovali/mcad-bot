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

## Bot menu and editorial decisions

- [x] Verify keyboard rendering, command compatibility and private navigation with synthetic Telegram updates.
- [x] Verify missed link persistence, validation, cancellation, isolation and replay safety on an upgraded database.
- [x] Verify private Accept creates a public record only for eligible reports, blocked actions cannot publish, and explained rejection and legitimate updates still work.
- [x] Run isolated release checks. Record live settings and menu checks on the release PR without publishing any real draft or sending a test broadcast.
- [x] Verify several private editors, unlisted subscribers, opt-out, revocation, stale or forged decisions, duplicate suppression and accurate administrative disclosures.

The release suite passed 594 backend tests and 23 subtests with an isolated
PostgreSQL database, SQLite and the local workbook. Eight existing SQLite
datetime warnings remain. All 77 frontend tests, the production build and four
hosting checks passed. Browser checks covered keyboard navigation, grant
confirmation, a simulated save and widths from 320 to 1380 pixels.

Two simultaneous private accepts initially exposed a conflict on the first
Telegram offset insert. A regression test on PostgreSQL now verifies a single
public incident, a single publication event, one delivery to the remaining
subscriber and the correct final offset. Tests used simulated Telegram messages.
They do not measure live discovery recall or whether a real person opened an alert.
