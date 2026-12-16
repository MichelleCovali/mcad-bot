# Hosted MCAD service

The service combines the read-only public incident API, administrator writes,
the built frontend, an RSS review queue and durable Telegram delivery workers.
It does not run the legacy `bot.py` or `commands.py` loops.

## Configuration

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | PostgreSQL connection URL in production. Required on Railway; local default is `sqlite:///./data/mcad.sqlite3`. |
| `ADMIN_API_TOKEN` | Optional bearer credential for trusted maintenance scripts. Browser accounts use individual sessions. |
| `PUBLIC_BASE_URL` | Public HTTPS site URL used in `/map` and notification deep links. |
| `TELEGRAM_BOT_TOKEN` | Optional existing bot token. When absent, no Telegram network requests run. |
| `TELEGRAM_CHAT_ID` | Optional explicitly configured initial recipient. Startup never reverses an existing unsubscribe. |
| `TELEGRAM_REVIEW_LISTED_USERS` | Defaults to `false`. When enabled, grants publication rights to active private subscribers explicitly listed in Telegram settings. Takes precedence over a fixed review chat. |
| `TELEGRAM_MESSAGE_FORMAT` | Defaults to `link`, preserving the old bot's URL-only alerts. `rich` explicitly opts into title/context/map text; command replies are unchanged. |
| `ENABLE_BACKGROUND_WORKERS` | Defaults to `true`. Set `false` for isolated local/API testing. |
| `ENABLE_FEED_POLLING` | Defaults to `true`; fetches candidates every 15 minutes while workers are enabled. |
| `ENABLE_TELEGRAM_POLLING` | Defaults to `true`; requires a token and enabled workers. |
| `CORS_ORIGINS` | Optional comma-separated allowed frontend origins. Omit for same-origin hosting. |
| `ENABLE_AI_SEARCH` | Defaults to `false`. Server kill switch for paid AI discovery and verification; adding a key never enables it. |
| `OPENAI_API_KEY` | Server-side OpenAI project key. Never included in browser configuration or status responses. |
| `AI_DISCOVERY_MODEL` / `AI_VERIFICATION_MODEL` | Discovery and verification model IDs; default Luna and Sol. See [AI monitor](../docs/ai-monitor.md). |

Keep these server secrets outside frontend `VITE_` variables. No health response
or worker error log includes tokens, chat identifiers or database URLs.
Stop old Telegram command listeners before enabling hosted polling; Telegram
permits polling or a webhook, and competing readers of a shared bot interfere.

## Start and migrate

Run the versioned migration command before starting the single app worker:

```sh
python -m mcad migrate
uvicorn mcad.api:app --host 0.0.0.0 --port "$PORT" --workers 1
```

Migration 1 uses checked-in PostgreSQL/SQLite DDL snapshots. The
`schema_versions` table records applied versions. PostgreSQL migrations hold a
transaction advisory lock. Future schema changes must add a new migration and
append it to `mcad.migrations.MIGRATIONS`; do not regenerate or edit deployed
version 1 snapshots. Production migrations never infer alterations from model
changes. Back up the database before future migrations. Downgrades are not
implemented.

The app serves `frontend/dist/client`; build the frontend before deployment.
Migrations run explicitly, never as a side effect of importing the API module.

## API

Public reads:

- `GET /api/health` returns connectivity, feature status and aggregate counts.
- `GET /api/incidents` returns published records with camelCase fields and
  `meta: {total, mapped, unmapped, lastUpdated}`. Unknown coordinates remain
  null. No locations or dates are invented.
- `GET /api/incidents/{id}` also returns all original `rawFields`, sources,
  organisations, actors, locations and import provenance.

Administration requires a signed-in account with the appropriate role, or the optional `Authorization: Bearer <ADMIN_API_TOKEN>` credential for trusted scripts. Browser writes carry `X-MCAD-Request: 1` and use the same origin. See [operations](../docs/operations.md) for the role and invite workflow.

- `POST /api/incidents` creates a record. A matching source or identifier returns 409.
- `PATCH /api/incidents/{id}` requires the opened record’s `reviewVersion`. An outdated version returns 409 with `stale_target`. Reload, compare and explicitly resubmit. An administrator can retrieve draft versions at `GET /api/admin/incidents/{id}`.
- `GET /api/admin/candidates` lists pending review candidates; `status=all`,
  `status=approved` or `status=rejected` can inspect previous reviews.
- `POST /api/admin/candidates/{id}/approve` requires a human-verified title and
  accepts corrected incident fields; it publishes once. Repeated approval is
  idempotent.
- `POST /api/admin/candidates/{id}/reject` stores a rejection reason and optional
  notes. Only pending candidates can be approved or rejected; rejected candidates
  cannot be published by a stale client.
- `POST /api/admin/candidates/{id}/apply-update` applies a reviewed change to
  one published incident. Send `incidentId`, its detail response's `reviewVersion`,
  a `confirmation` containing those same two values, a `reason`, and `changes`
  with selected `sources` and optional reviewed text fields. A stale target or
  resolved report returns HTTP 409 with a machine-readable `code`. Successful
  updates preserve evidence, record one revision, and queue no alert.
- `GET /api/admin/incidents/{id}/revisions` returns editors, timestamps, reasons, changed
  values, development text and added source URLs, newest revision first.
- `GET /api/admin/catalogs` returns workbook source fields and imported catalogs.
- `GET /api/admin/ai-monitor` returns paused status, saved settings and run history.
- `PATCH /api/admin/ai-monitor` saves settings without running a search. Enabling
  is rejected while the server kill switch is off.
- `POST /api/admin/ai-monitor/runs` explicitly requests one run, subject to both
  enable gates, quota and concurrency checks. It never publishes incidents.
- `GET /api/admin/candidates/{id}` opens a linked report, including review history.
- `GET /api/admin/telegram` returns configuration readiness and aggregate queue counts.
- `POST /api/admin/telegram/test` sends a labelled connection test to the configured
  test chat, at most once per minute. It performs no AI search or publication.
- `POST /api/admin/import-workbook` accepts the raw XLSX body with
  `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` or
  `application/octet-stream`, at most 10 MiB. Authentication precedes reading
  the body. The temporary file is deleted after processing. Imports are silent.

Writes accept camelCase or snake_case fields. Title is required on creation;
latitude and longitude must be supplied together, both null or valid numbers.
Source links accept HTTP(S), never script/data URLs or embedded credentials.
The shared `upsert_incident(session, payload, external_id=None, notify=False,
import_batch_id=None, source_row=None)` function does not commit. Importers own
their transaction. `notify=False` suppresses publication events for historical
records, including a later status change.

External IDs identify source rows. Distinct external IDs remain separate even
when they cite one article. Only requests without an external ID use normalized
source URL fallback. Original reference numbers are indexed, not unique. Each
imported source row retains batch, row number and raw fields separately.

## Notifications and review

RSS filtering creates candidates, never map incidents. The first poll marks a
baseline; neither baseline nor subsequent feed collection sends notifications
or automatically geocodes/approves a report.

With no editorial destination, a supported AI report can produce a subscriber
research alert after two independent sources have been checked. Other drafts
remain in the web queue. A configured private editorial destination receives
drafts for review, including uncertain reports. Subscribers who did not receive
the review message receive a publication alert after the reviewer approves.
Delivery and approval lock the same candidate to prevent duplicate alerts.

### Private editorial cards

Enable `TELEGRAM_REVIEW_LISTED_USERS` only after reviewing every listed ID.
The **Telegram** settings page shows the publication audience separately from
the editors. Confirm new publishing rights before saving. Every listed editor
must also send `/subscribe` in a private chat. Leaving subscriber access open
allows anyone to subscribe to publications. It grants no review rights on its
own. Removing an editor from the list revokes their private access. With no
active editors, drafts remain in MCAD and no private card goes to subscribers.

**Accept** creates a published incident using the same review service as the
site. **Apply update** updates an eligible existing record. A locked action
explains what still needs checking. The first independent corroboration of a
previously uncertain report can replace the original locked card. **Reject**
asks the editor to reply to the card with `/reject` and a reason. The bot checks
the current permissions, chat, message, delivery, draft content and decision
state. Use the web review queue when a draft changes or needs reconciliation.
No previous messages are automatically replayed on deployment.

### Private menu

Send `/menu` to open the keyboard. Use `/latest`, `/map`, `/id`, `/subscribe`,
`/unsubscribe` and `/help` for direct access. **Send missed events** or
`/missed` asks for one public HTTP or HTTPS article link within 15 minutes.
Use `/cancel` to stop. Migration 14 stores the link, sender, update and message
identifiers and submission time in `telegram_missed_events`. Canonical duplicates
from the same sender are ignored. The service never fetches these links or
passes them to AI. A submission cannot create a draft, alert or publication.
Polling offsets and processed update IDs survive restarts.

Publication and its outbox event commit atomically. Deliveries are unique per
event/recipient and snapshot currently active subscribers; subscription never
backfills historical events. Workers use DB leases plus atomic delivery claims
to prevent parallel sending during overlapping deployments. HTTP 429 persists
Telegram's `retry_after`; transient failures use backoff. A blocked bot deactivates
that subscriber. Telegram replies and alerts use plain text without HTML parsing.

Telegram does not provide a general send-message idempotency key: a crash after
remote delivery and before recording success can produce a duplicate when an
expired lease retries. This outbox therefore provides durable at-least-once
delivery, not an impossible exactly-once guarantee. Command offsets commit
before sending replies to avoid replay spam; a crash in that small interval can
lose the command reply, and the user can issue the command again.

## Tests

```sh
python -m pytest tests/test_backend.py tests/test_import_workbook.py
```

Tests use temporary SQLite databases, synthetic notifications and injected feed
data. They never call Telegram or start production pollers.

Additional review and AI integration checks use mocked Responses API results;
they do not consume API credits. See [AI monitor setup](../docs/ai-monitor.md).
