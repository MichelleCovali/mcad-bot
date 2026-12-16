# Hosted MCAD service

The FastAPI application serves the public incident explorer, the private review
workspace and the API. Background workers handle RSS, Telegram and optional AI
tasks. The root Docker image starts `mcad.api:app`. The legacy `bot.py` and
`commands.py` loops run separately if an operator starts them.

This reference follows the repository's `main` branch. See the [release audit](../docs/release-audit.md)
for the deployed revision and the [hosting guide](../docs/hosting.md) for
Railway and local setup.

## Configuration

| Variable | Purpose and default |
| --- | --- |
| `DATABASE_URL` | Required on Railway. The local default is `sqlite:///./data/mcad.sqlite3`. PostgreSQL connections use psycopg. |
| `ADMIN_API_TOKEN` | Optional bearer credential for maintenance scripts. Site users sign in with individual accounts. |
| `PUBLIC_BASE_URL` | Public HTTPS origin for `/map` and notification links. |
| `TELEGRAM_BOT_TOKEN` | Credentials for the chosen bot. Without a token, the service makes no Telegram requests. |
| `TELEGRAM_CHAT_ID` | Optional initial subscriber and test notification recipient. Startup respects an existing unsubscribe. |
| `TELEGRAM_MESSAGE_FORMAT` | Defaults to `link`. Set `rich` to include incident context. |
| `TELEGRAM_REVIEW_CHAT_ID`, `TELEGRAM_REVIEWER_IDS` | Numeric internal chat ID and comma-separated Telegram user IDs for editorial actions. |
| `ENABLE_TELEGRAM_CLASSIFICATION_ACTIONS` | Defaults to `false`. Enables [classification corrections](../docs/telegram-classification-integration.md) in the review chat. |
| `ENABLE_BACKGROUND_WORKERS` | Defaults to `true`. Starts configured worker loops. |
| `ENABLE_FEED_POLLING` | Defaults to `true`. Checks RSS every 15 minutes while workers are enabled. |
| `ENABLE_TELEGRAM_POLLING` | Defaults to `true`. Commands and callbacks require a bot token and workers. |
| `CORS_ORIGINS` | Optional comma-separated frontend origins. Omit for same-origin hosting. |
| `ENABLE_AI_SEARCH` | Defaults to `false`. Both this switch and the saved monitor setting must be on for research. |
| `ENABLE_AI_FEEDBACK` | Defaults to `false`. Controls paid prompt drafting and evaluation independently of search. |
| `OPENAI_API_KEY` | Server-side project key for enabled AI features. |
| `AI_DISCOVERY_MODEL`, `AI_VERIFICATION_MODEL` | Default model IDs are `gpt-6-luna` and `gpt-6.1-sol`. See [AI monitoring](../docs/ai-monitor.md). |

The [example environment](../.env.example) explicitly disables workers and paid
features for local use. Keep credentials outside public `VITE_` variables.
Run one command listener per Telegram bot.

## Start and migrate

Build the frontend with `npm ci` and `npm run build` in `frontend/`. The API
serves `frontend/dist/client`. From the repository root, run the following
with the intended database configured.

```sh
python -m mcad migrate
python -m uvicorn mcad.api:app --host 0.0.0.0 --port "${PORT:-8080}" --workers 1
```

The [Dockerfile](../Dockerfile) runs both steps at startup. Importing the API
module leaves migrations to the caller. Migration 1 uses frozen PostgreSQL
and SQLite DDL snapshots. The `schema_versions` table tracks applied versions.
PostgreSQL serializes migration transactions with an advisory lock.

Append new entries to [MIGRATIONS](migrations/__init__.py). Preserve applied
versions and check for conflicting version numbers before combining branches.
Back up the database before deploying schema changes. The migration runner
supports upgrades only.

## API

### Public reads

- `GET /api/health` checks database connectivity, feature configuration and
  aggregate counts. Compare the deployment SHA separately in Railway.
- `GET /api/incidents` returns published records with camelCase fields and
  `meta` totals for all, mapped and unmapped records plus `lastUpdated`.
  Unknown coordinates remain null.
- `GET /api/incidents/{id}` returns a published incident with `reviewVersion`,
  `rawFields`, sources, organisations, actors, locations and import provenance.

### Authentication and roles

Browser sessions use `/api/auth/login`, `/api/auth/session`,
`/api/auth/accept-invite` and `/api/auth/logout`. Browser writes must come from
the same origin and include `X-MCAD-Request: 1`. Trusted scripts can use the
optional `Authorization: Bearer <ADMIN_API_TOKEN>` credential. Administrators
manage membership and invitations under `/api/admin/team`. See the
[operations guide](../docs/operations.md) for sign-in and roles.

### Reviewer and administrator actions

- `GET /api/admin/candidates` lists pending reports by default. Use
  `status=all`, `status=approved` or `status=rejected` for other views.
- `GET /api/admin/candidates/{id}` returns the report and its review state.
- `GET /api/admin/catalogs` returns workbook field mappings and imported catalogues.
- `POST /api/admin/candidates/{id}/relationship` records a `new_incident`
  decision and a reason when a flagged report describes a separate event.
  The candidate stays pending.
- `POST /api/admin/candidates/{id}/approve` publishes a reviewed report with
  the supplied corrections. Confirm at least two independent reporting
  origins with `independentSourcesConfirmed: true`. Resolve possible duplicates
  and updates first. A repeated approval cannot create a second incident.
- `POST /api/admin/candidates/{id}/reject` requires a valid `reason` and
  explanatory `notes` of 1–2,000 characters. Rejected reports cannot be
  published by a stale client.
- `POST /api/admin/candidates/{id}/apply-update` applies a reviewed change
  to an existing published incident. Supply `incidentId`, `reviewVersion`, a
  `confirmation` object repeating both values, a `reason` and a `changes`
  object containing selected `sources` and any reviewed text fields. Changed
  facts require two independent origins and `independentSourcesConfirmed: true`.
  A source-only addition requires a new citation. A stale record or a resolved
  report returns HTTP 409 with a machine-readable code. Successful updates
  preserve previous sources and record a revision without another alert.

### Administrator actions

- `POST /api/incidents` creates an incident. A matching identifier or a matching
  source when no identifier is supplied returns HTTP 409.
- `GET /api/admin/incidents/{id}` returns the editable record and its
  `reviewVersion`, including for draft records.
- `PATCH /api/incidents/{id}` requires the `reviewVersion` returned when the
  editor opened the record. A stale version returns HTTP 409 with
  `stale_target`. Reload, compare and explicitly resubmit. Publication and
  factual or citation edits to published records require confirmation of two
  independent sources.
- `GET /api/admin/incidents/{id}/revisions` lists recorded editors, timestamps,
  reasons, changed values, developments and added URLs, newest first.
- `GET /api/admin/ai-monitor` returns status, saved settings and recent runs.
  `PATCH` saves settings without executing a search. Enabling requires the
  server switch and project key.
- `POST /api/admin/ai-monitor/runs` requests one run subject to activation,
  quota and concurrency checks. Results require human review.
- `/api/admin/learning` exposes feedback review, prompt drafts, evaluation
  results, activation and rollback.
- `GET /api/admin/telegram` returns configuration and aggregate delivery counts.
- `POST /api/admin/telegram/test` sends a labelled connection test to
  `TELEGRAM_CHAT_ID`, at most once per minute. It runs no AI search.
- `POST /api/admin/import-workbook` accepts a raw XLSX body of up to 10 MiB
  with `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` or
  `application/octet-stream`. The server authenticates the request before
  reading the body and deletes the temporary file after processing.
  See [historical imports](../docs/data-import.md).

### Record identity and validation

Incident payload fields accept camelCase or snake_case. A new incident requires
a title. Supply both coordinates as valid numbers or both as null. Source
links must use HTTP or HTTPS and exclude embedded credentials.

The caller owns the transaction around `upsert_incident`. External IDs identify
source rows. Distinct external IDs can share an article URL. Only records
without an external ID use the source URL for identity matching. Reference
numbers are indexed and can repeat. Each imported row retains its batch, row
number and raw fields. Historical imports use `notify=False`.

## Notifications and review

RSS collection creates pending candidates. The first successful feed check sets
the baseline. Collection alone generates no map publication or alert.

On `main`, an enabled internal Telegram review chat receives new AI drafts
with a source, including uncertain or potentially related reports. With that
mode disabled, supported new reports can generate subscriber research alerts.
Publication skips recipients who already received the candidate alert.
Approval and candidate delivery lock the same database record. Obsolete pending
deliveries are cancelled. See [routing and review](../docs/operations.md#telegram-delivery-and-review).

Private `/subscribe` and `/unsubscribe` control future delivery. `/start` and
`/help` explain the commands. `/latest` reads the newest published record
and `/map` opens the explorer. The polling offset and processed update IDs
survive restarts. A command reply can be lost if the process exits between
committing the offset and sending the reply. The user can issue the command again.

Publication and its notification event commit atomically. Delivery rows are
unique per event and recipient. Workers claim deliveries with leases, honor
Telegram's `retry_after` on HTTP 429 and back off on temporary failures.
Blocking the bot deactivates the subscriber. Replies and alerts use plain text.
If the process exits between Telegram accepting the message and the database
recording delivery, a retry can send a duplicate.

## Tests

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q tests/test_backend.py tests/test_import_workbook.py
```

Tests use isolated databases, synthetic notifications and injected feed data.
The [CI guide](../docs/ci.md) covers the full suite and opt-in checks. The
[testing report](../docs/testing.md) summarizes test results and discovery
experiments.
