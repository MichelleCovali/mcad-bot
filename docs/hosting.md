# Hosting MCAD on Railway

The `mcad-web` service serves the React site, FastAPI endpoints and background
workers. A separate PostgreSQL service stores incidents, reviews, credentials,
run history and delivery state. The application connects over Railway's private
network. PostgreSQL can stay private.

- [Public map](https://mcad-web-production.up.railway.app/)
- [Administration](https://mcad-web-production.up.railway.app/admin)
- [Readiness and aggregate counts](https://mcad-web-production.up.railway.app/api/health)
- [Railway dashboard](https://railway.com/dashboard)

## Deployment from main

Production should follow `main` in [MichelleCovali/mcad-bot](https://github.com/MichelleCovali/mcad-bot).
The [CI workflow](../.github/workflows/ci.yml) tests pushes and pull requests.
Railway owns the deployment trigger. The [Dockerfile](../Dockerfile) builds the
frontend, runs migrations and starts one Uvicorn process. The default port is
8080. [railway.toml](../railway.toml) sets one replica and gives `/api/health`
120 seconds to pass.

### Diagnose a missing deployment

1. Read the expected SHA with `git ls-remote origin refs/heads/main`. Check the
   [GitHub Actions run](https://github.com/MichelleCovali/mcad-bot/actions) for
   that SHA, including the container job.
2. Open **production → mcad-web → Deployments** on Railway. Compare the active
   deployment's source SHA with GitHub. A healthy API can serve an older build.
   Review **Details** for staged changes to the repository and branch before
   applying a configuration. See the [release audit](release-audit.md) for
   an example of a healthy site running an older build.
3. If there is no deployment for that SHA, inspect the service's **Settings →
   Source**. Confirm the repository, the `main` branch and automatic deployment
   on push. A branch name alone does not establish that a trigger exists.
   Check the GitHub connection of a Railway project member with repository
   access and confirm that the Railway GitHub App can read this repository.
   Restore access if needed, select `main`, enable automatic deployments and
   review the staged changes. Check for path filters and any requirement to
   wait for CI. [Railway's autodeploy requirements](https://docs.railway.com/deployments/github-autodeploys)
4. If a deployment exists but failed, inspect the build and startup logs for
   that deployment. Check the root Dockerfile, database connection, migrations,
   listener on `$PORT` and health check. A legacy `python bot.py` start override
   bypasses the web server. This caused a 502 during the November 2026 transition.
5. Confirm that the expected SHA becomes active, the health endpoint reports
   `status: ok` and `database: connected`, and both the map and `/admin` load.
   Verify automatic deployment on the next approved push to `main` by checking
   that Railway creates a deployment for its SHA without manual intervention.

### Deploy the configured source manually

For a release that has passed review and CI, an operator can request the
latest commit from the configured source. Verify the source and environment
first. Back up PostgreSQL before a schema change or a large data update.
Use the project, service and environment IDs from your own Railway dashboard.

```sh
railway service redeploy \
  --project "<project-id>" \
  --service "<service-id>" \
  --environment "<environment-id>" --from-source
```

A plain redeploy reuses the existing build. A manual deployment leaves the
push trigger to be verified separately. Check the resulting SHA and readiness
as described above. The database volume persists across application releases.
Keep backups and the original import files so the data can be restored.

## Server settings

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Required on Railway. Reference the private database URL, for example `${{Postgres.DATABASE_URL}}` when the service is named `Postgres`. |
| `PUBLIC_BASE_URL` | Public HTTPS origin for Telegram links. |
| `ADMIN_API_TOKEN` | Optional bearer token for trusted maintenance scripts. Site users sign in with individual accounts. |
| `ENABLE_BACKGROUND_WORKERS` | Starts the configured worker loops. Set to `false` for isolated local work. |
| `ENABLE_FEED_POLLING` | Polls RSS feeds when workers run. |
| `TELEGRAM_BOT_TOKEN` | Enables access to the chosen bot. |
| `TELEGRAM_CHAT_ID` | Optional initial subscriber and destination of the explicit connection test. |
| `ENABLE_TELEGRAM_POLLING` | Enables bot commands and review callbacks. Outgoing delivery runs independently when workers have a bot token. |
| `TELEGRAM_REVIEW_CHAT_ID`, `TELEGRAM_REVIEWER_IDS` | Internal review chat and comma-separated Telegram user IDs permitted to moderate there. |
| `ENABLE_AI_SEARCH`, `OPENAI_API_KEY` | Server switch and project key for paid discovery. The saved monitor setting also controls activation. |
| `ENABLE_AI_FEEDBACK` | Independent switch for paid prompt drafting and evaluation. Defaults to `false`. |

Configure credentials as server variables. Keep them out of Git and public
`VITE_` variables. Railway startup requires `DATABASE_URL`. Check the
[backend reference](../mcad/README.md) for defaults, API routes and migration
behavior. See [operations](operations.md) for initial sign-in, invitations and
an optional administrator hostname.

## How reports reach the map and Telegram

1. An administrator can [import a historical workbook](data-import.md).
   Accepted records become public without Telegram alerts. Repeating the same
   file reuses its import batch.
2. The RSS worker checks for new articles every 15 minutes. A keyword match
   opens a review candidate. The first successful feed check establishes the
   baseline. A failed check can be retried.
3. Optional AI discovery searches the open web and submits proposed reports
   for human review. Saving a paused schedule or opening the dashboard costs
   no API calls. Manual runs require an API key, the server switch and the saved
   monitor setting. Scheduled runs also require workers. Administrators can
   choose 3, 4 or 6 runs per UTC day. See the [AI monitor guide](ai-monitor.md).
4. Reviewers assess the evidence, publish a new incident, update a related
   incident or reject the report with a reason and explanation. Administrators
   can create records directly. The public site refreshes every 45 seconds and
   when a user returns to the tab.
5. Publication and its notification event commit in one transaction. Edits to
   published incidents do not trigger another publication alert. See
   [Telegram delivery and review](operations.md#telegram-delivery-and-review)
   for the routing of pending AI drafts.

## Connect Telegram

Set `TELEGRAM_BOT_TOKEN` on `mcad-web`, enable workers and command polling, and
apply the deployment. Stop legacy listeners for that token first. The standalone
`commands.py` process competes for bot updates, and `bot.py` follows a separate
RSS distribution workflow outside the review queue.

In a private bot conversation, use `/subscribe` to opt in and `/unsubscribe` to
stop delivery. The bot also supports `/latest`, `/map`, `/start` and `/help`.
Setting `TELEGRAM_CHAT_ID` seeds a recipient at startup. An explicit unsubscribe
survives a restart. The default `TELEGRAM_MESSAGE_FORMAT=link` sends a source
link or a link to the published record when available. Choose `rich` for a title
and additional context.

Delivery is tracked per recipient. Workers retry temporary errors and respect
rate limits. A crash after Telegram accepts a send but before the database
records success can cause a repeat delivery.

## Local development

Use Python 3.12 and Node.js 22 to match the production image. In a fresh
checkout, run these commands from the repository root in a shell with no
production credentials or inherited deployment variables.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
test -f .env || cp .env.example .env
```

Inspect the effective environment before running migrations. Use a fresh
local SQLite database such as `sqlite:///./data/mcad-local.sqlite3`. Leave
OpenAI and Telegram credentials blank. Set `ENABLE_BACKGROUND_WORKERS`,
`ENABLE_FEED_POLLING`, `ENABLE_TELEGRAM_POLLING`, `ENABLE_AI_SEARCH` and
`ENABLE_AI_FEEDBACK` to `false`. Exported variables take precedence over
`.env`. Use a separate database for each branch with a different migration
history.

```sh
.venv/bin/python -m mcad migrate
.venv/bin/python -m mcad create-admin --email admin@example.com
.venv/bin/python -m uvicorn mcad.api:app --host 127.0.0.1 --port 8090
```

Create the administrator once per database. In a second terminal, start Vite.

```sh
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Open the URL Vite prints and append `/admin` to sign in. The development proxy
forwards `/api` to port 8090 and preserves the browser host for same-origin
login checks. See [automated checks](ci.md) for isolated tests and the
[testing report](testing.md) for measured results.
