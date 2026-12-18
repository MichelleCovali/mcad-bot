# MCAD: map, database and Telegram

The application is hosted in the **MCAD** Railway project. One service, `mcad-web`, serves React, the API, the news queue and Telegram; a separate PostgreSQL service stores data. The database is connected to the application over a private network. Public TCP access to PostgreSQL is not required.

- Map: `https://mcad-web-production.up.railway.app/`
- Administration: `https://mcad-web-production.up.railway.app/admin`
- Health check: `https://mcad-web-production.up.railway.app/api/health`
- Railway project: `https://railway.com/project/96a0bb80-be8f-40a2-86f0-d9221c596247`

The primary deployment branch is `main` of the `MichelleCovali/mcad-bot` repository. Map integration, candidate review and AI notifications go through pull requests and CI; other experimental branches are not part of the production build.

On 4 November 2026 the service was restored from a feature branch: the old `main` ran only `bot.py`, did not open an HTTP port and returned 502 at the map address. The root `Dockerfile` is now used, the server listens on port 8080, and the readiness check calls `/api/health` with a 120-second timeout. The existing PostgreSQL database was preserved; a backup was created before the update.

At the time of the documented setup, the branch was pinned in the source configuration but automatic deployment on push was unavailable: Railway reported that no connected project member had GitHub access to the repository. For automatic updates, a contributor needs to connect their GitHub account to Railway and enable automatic deployment of this branch. Until then, updates can be deployed manually from the saved source:

```sh
railway service redeploy --project 96a0bb80-be8f-40a2-86f0-d9221c596247 --service 651f4dd4-6fb2-418e-a14e-29753c31c472 --environment production --from-source --yes
```

A normal restart/redeploy without `--from-source` restarts the previous build. `ENABLE_AI_SEARCH=false` was retained in Railway; updating the website does not enable AI. Verify current deployment settings with the team before making production changes.

During the initial deployment on 22 October 2026, 440 records were imported: 426 with source coordinates and 14 without a map point. Reuploading the same file created zero records and zero notification events. Fields and references were preserved; the source Excel file was unchanged. Live Telegram is enabled after adding a valid `TELEGRAM_BOT_TOKEN`; without it, the server does not contact Telegram.

## How new data arrives

1. The historical Excel workbook is imported through the protected administration page. Original fields, references and provenance are preserved. Importing the same file again does not create new records. Historical import does not send notifications.
2. RSS checks every 15 minutes put matching news in the candidate queue. Keyword matches are not considered confirmation of an incident.
3. An administrator reviews the report, records event and location details, and publishes the record. A new incident can also be added manually.
4. The record and notification event are saved in one transaction. The map refreshes every 45 seconds and when returning to the tab.
5. The server sends notifications to subscribed chats. By default the message contains only the source link, as in the old bot; if no source exists, a link to the record is used. Updating an existing published record does not send a repeat notification.

When Telegram editorial review is not configured, a new eligible AI candidate can create a notification for existing subscribers after successful source corroboration. Uncertain and potentially duplicate incidents remain in the website queue rather than going to public subscribers. Publishing an already-notified candidate does not send a duplicate message to the same recipient. Delivery is stored in the database and retried after temporary errors; rejected and already-reviewed candidates are removed from the candidate notification queue. Historical imports and RSS candidates remain silent. See [the AI monitoring guide](ai-monitor.md) for private editorial review and the current notification rules.

An administrator can also reject a candidate with a reason and explanation. The decision remains in the history; a rejected record cannot be published from an old open card. Editing forms use the original MCAD.xlsx fields.

## AI search: prepared, disabled by default

Search settings are accessible only to administrators. A schedule of three, four or six runs per day can be saved in advance. For the documented paused setup, set `ENABLE_AI_SEARCH=false` in Railway and leave the monitor paused. Having an `OPENAI_API_KEY` does not start a search. Settings and history can be opened without making OpenAI requests.

When activation is separately authorized, the server flag `ENABLE_AI_SEARCH=true`, the saved monitor enable setting and an API key are all required. Automatic scheduling additionally requires `ENABLE_BACKGROUND_WORKERS=true`. Neither Excel import nor RSS collection enables AI. Search results go to the manual review queue without automatic publication; eligible new candidates with corroborating sources notify subscribers when Telegram editorial review is not configured. When editorial review is configured, drafts go to editors and other subscribers receive approved publications. For details, source-check limitations and request accounting, see [ai-monitor.md](ai-monitor.md).

## Administration and secrets

The `/admin` workspace uses individual accounts, roles and one-time invitations. The first account is created through the CLI after migrations. A separate HTTPS address can be assigned to the same service. See the [workspace startup guide](operations.md).

Main server variables:

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Private PostgreSQL reference: `${{Postgres.DATABASE_URL}}` |
| `ADMIN_API_TOKEN` | Optional server key for trusted scripts, not needed for website sign-in |
| `PUBLIC_BASE_URL` | Public map address for Telegram links |
| `TELEGRAM_BOT_TOKEN` | Valid token for your bot |
| `TELEGRAM_CHAT_ID` | Optional pre-agreed notification chat |
| `ENABLE_BACKGROUND_WORKERS` | `true` in the hosted service |
| `ENABLE_FEED_POLLING` | `true` for automatic news queue |
| `ENABLE_TELEGRAM_POLLING` | `true` for Telegram commands |
| `ENABLE_AI_FEEDBACK` | `false` by default; independent flag for manual AI suggestions and prompt evaluation |

Do not commit tokens or exports to Git. The `/data/` working directory, local `.env`, Excel files and dependencies are excluded from commits. The original workbook is not included in the image or public website files. On import it is processed in a temporary server directory and deleted afterwards; fields and provenance metadata are retained in the database.

## Connecting Telegram

Add `TELEGRAM_BOT_TOKEN` to the `mcad-web` variables and restart or redeploy the service. In a private chat with the bot, send `/subscribe`. Other commands include `/menu`, `/id`, `/unsubscribe`, `/latest`, `/map`, `/missed` and `/help`. See [operations](operations.md) for listed editors and subscriber access. If `TELEGRAM_CHAT_ID` is set, that chat is registered as a recipient; an explicit unsubscribe survives restart.

The same token must not be used by the old standalone `commands.py` and the new hosted service at the same time. The old `bot.py` sends RSS links using the earlier logic and bypasses candidate review; use the hosted service after migration.

`TELEGRAM_MESSAGE_FORMAT=link` keeps the familiar link message format. Extended text with title, year and country is available only when explicitly choosing `TELEGRAM_MESSAGE_FORMAT=rich`. For the documented transition, keep `link`.

Notifications use a durable queue, separate recipient statuses and retries after temporary errors or Telegram limits. Telegram does not provide an idempotency key for sending messages: a rare duplicate remains possible if the process crashes between delivery and recording the response. Historical imports never create notifications.

## Local development

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
# Set your own ADMIN_API_TOKEN in .env if local script administration is needed.
.venv/bin/python -m mcad migrate
.venv/bin/python -m uvicorn mcad.api:app --host 127.0.0.1 --port 8090
```

In another terminal tab:

```sh
cd frontend
npm ci
npm run dev
```

Vite proxies `/api` to local port 8090. Local background processes are disabled by default in `.env.example` so development does not send messages.

For CLI import, follow [data-import.md](data-import.md). For PostgreSQL, supply `DATABASE_URL` through a protected environment, not a command-line argument. Update the schema with `python -m mcad migrate`; do not edit applied migrations.

## Deployment and data

The `Dockerfile` builds the frontend and starts one Uvicorn process with server workers. `railway.toml` configures the `/api/health` check. When PostgreSQL hosting is configured without `DATABASE_URL`, the hosted service stops rather than creating a temporary SQLite database.

A persistent PostgreSQL volume keeps records across application updates. A volume is not a substitute for backups: before schema changes or major data updates, create a Railway backup and retain the original import files. The application does not delete historical records on reimport.
