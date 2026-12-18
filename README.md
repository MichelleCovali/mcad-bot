# MCAD — Maritime cybersecurity incidents

[![MCAD CI](https://github.com/MichelleCovali/mcad-bot/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/MichelleCovali/mcad-bot/actions/workflows/ci.yml)

MCAD helps identify, verify and maintain records of maritime cybersecurity
incidents. It combines a public incident map and searchable list, an editorial
workspace, RSS collection, optional AI-assisted discovery and Telegram alerts.
The React frontend, FastAPI backend and notification workers use a shared
incident database. AI findings are proposals for human review, not confirmed
incidents.

<<<<<<< Updated upstream
- [Hosted map](https://mcad-web-production.up.railway.app/)
- [Administration](https://mcad-web-production.up.railway.app/admin)
- [Safe local setup and testing (Windows)](docs/local-testing.md)
- [Operations workspace, invitations and release setup](docs/operations.md)
- [Hosting, local development and Telegram setup](docs/hosting.md)
- [Workbook import and data model](docs/data-import.md)
- [AI monitor configuration and paused setup](docs/ai-monitor.md)
- [Backend configuration and API](mcad/README.md)
- [Frontend development](frontend/README.md)
- [Project overview](docs/project-overview.md), [proposed constitution](docs/constitution.md), and [roadmap](docs/roadmap.md)
- [Incident review specification](docs/specs/incident-review/spec.md)
=======
- [Hosted incident map](https://mcad-web-production.up.railway.app/)
- [Administration workspace](https://mcad-web-production.up.railway.app/admin)
- [API health endpoint](https://mcad-web-production.up.railway.app/api/health)
>>>>>>> Stashed changes

For deployment details, see [Hosting and deployment](docs/hosting.md).

## What the application does

| Area | Capability |
| --- | --- |
| Public map and list | Explore published incidents, search their details and filter by incident type, country and year. Records without reliable coordinates remain searchable without a map point. |
| Review queue | Inspect RSS and AI candidates, verify sources, publish a new incident, apply a reviewed update to an existing one, or reject a proposal with feedback. |
| Published incidents | Inspect and edit existing records, preserve provenance and view their revision history. Administrators can add manually verified incidents through the Review queue. |
| AI discovery | Optionally discover and cross-check reports from online sources. Inspect search progress, source-check coverage, run history and estimated usage costs. |
| Historical import | Import the existing MCAD workbook with original fields, references and source precision preserved. Reimports avoid duplicate records; historical imports do not send alerts. |
| Telegram | Manage subscriber access, optional private editorial review, connection checks, manual test messages and recorded delivery outcomes. |
| Team access | Use individual administrator and reviewer accounts with role-based access and invitations. |

## Incident workflow

1. RSS keyword filtering or explicitly enabled AI discovery identifies a possible report.
2. The report enters the review queue with its available sources and evidence.
3. A human reviewer checks relevance, accuracy, corroboration and possible links to existing incidents.
4. The reviewer publishes a new incident, applies a verified update, or rejects the report with a reason.
5. New publications appear on the public map and list. Eligible Telegram recipients receive alerts according to the configured delivery and editorial policy.

Publication requires two independent supporting sources and human approval.
Unconfirmed dates and locations must remain unknown rather than being invented.
Verified updates preserve previous evidence and are recorded as revisions; they
do not create another incident or publication alert. A source-only addition has
its own evidence requirements. See the [incident review specification](docs/specs/incident-review/spec.md)
and [incident selection rules](docs/incident-selection-rules.md).

## Local development

Use Python 3.12 or 3.13 and Node.js 20.19+ (CI uses Python 3.12 and Node 22).
Use a disposable local SQLite database, not the hosted PostgreSQL database.
The [safe Windows walkthrough](docs/local-testing.md) covers synthetic test
data, common startup issues and manual acceptance tests. The
[hosting guide](docs/hosting.md#local-development) includes macOS/Linux commands.

### 1. Prepare the backend (Windows PowerShell)

Run from the repository root. Create the virtual environment only if you do
not already have a working one.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Open the root `.env` and confirm the following safe local configuration.
Use a new database filename when you need an isolated test run. Keep credentials
empty unless you explicitly intend to test a dedicated bot.

```dotenv
DATABASE_URL=sqlite:///data/mcad-local.sqlite3
PUBLIC_BASE_URL=http://127.0.0.1:8090
ENABLE_BACKGROUND_WORKERS=false
ENABLE_FEED_POLLING=false
ENABLE_TELEGRAM_POLLING=false
ENABLE_AI_SEARCH=false
ENABLE_AI_FEEDBACK=false
OPENAI_API_KEY=
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
```

Environment variables already set in the terminal take precedence over `.env`.
Check that no inherited production settings or credentials override these values.

Apply the versioned database migrations and create a local administrator on the
first run (choose a password of at least 12 characters):

```powershell
.\.venv\Scripts\python.exe -m mcad migrate
.\.venv\Scripts\python.exe -m mcad create-admin --email admin@mcad.local
```

If the administrator already exists, use that account. The CLI `reset-password`
command is available if a local password reset is needed. There is no shared
default administrator password.

Start the backend and keep the terminal open:

```powershell
.\.venv\Scripts\python.exe -m uvicorn mcad.api:app --host 127.0.0.1 --port 8090
```

### 2. Start the frontend

Open a second terminal at the repository root:

```powershell
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Open the local URLs:

- Public map: <http://localhost:5173/>
- Administration: <http://localhost:5173/admin>
- Backend health: <http://127.0.0.1:8090/api/health>

Use the Vite port shown in the terminal if it differs from 5173. Vite proxies
API requests to port 8090. The backend and frontend terminals must remain running.

For a production-style local preview, run `npm run build` in `frontend/`,
restart the backend and open <http://127.0.0.1:8090/admin> instead. The backend
serves the built frontend. See [frontend development](frontend/README.md).

## AI discovery

AI search is disabled by default. Opening settings, adding an API key or saving
a paused schedule does not start research.

Live discovery requires explicit server authorization (`ENABLE_AI_SEARCH=true`),
an API key and a saved enabled monitor configuration. Automatic scheduling also
requires background workers. Review search budgets, model configuration and
expected charges before enabling it. An explicit run can incur API costs and
never publishes an incident automatically. AI feedback has a separate opt-in
server flag. See [AI monitoring](docs/ai-monitor.md).

## Telegram notifications and security

The integrated service manages notifications through the database rather than a
local `sent_links.json` file. In a private chat with the configured bot, users
can opt in using `/subscribe` and opt out using `/unsubscribe`. Subscription
alone does not grant editorial permissions.

- **Subscribers:** receive eligible incident alerts. If private editorial review
  is not configured, a supported new AI report may also generate an eligible
  research alert before publication. RSS candidates remain silent until approved
  for publication, and historical imports do not send alerts.
- **Editors:** when configured, an authorized private editorial chat or explicitly
  listed and subscribed editors receive draft review cards. Publication and
  update safeguards still apply. Ordinary subscribers receive approved
  publications when editorial review is enabled.
- **Connection test:** the administrator can check bot identity and send one
  labelled message to the configured test chat. Testing does not run AI or
  publish an incident; a successful API response is not proof the recipient read it.

The default subscriber message format is a source link. Set
`TELEGRAM_MESSAGE_FORMAT=rich` only when extended incident details are desired.
For supported configuration, delivery history, subscriber restrictions and
editor permissions, see [operations](docs/operations.md).

The production bot token should be kept in the hosting service's protected
configuration. Subscribers and web administrators do not need this token.
Developers should use a separate test bot and personal test chat for local
notification tests. Do not run competing Telegram command pollers or the old
`commands.py`/`setup_telegram.py` against the hosted bot. Never commit `.env`,
tokens, passwords or database URLs, or expose them in screenshots or logs.
If a bot token is exposed, the bot owner must revoke it via BotFather, replace
it in affected environments and restart the relevant service. See Telegram's
[bot token guidance](https://core.telegram.org/bots/features#botfather).

## Testing and contribution

Run the backend checks from the repository root using the development environment:

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

Then run the frontend checks:

```powershell
cd frontend
npm ci
npm test
npm run build
npm run test:sites
```

GitHub Actions runs backend, PostgreSQL, frontend and container checks on pushes
and pull requests. The usual automated checks use synthetic data and fake service
clients, not live AI or Telegram credentials. PostgreSQL and private-workbook
checks have separate local opt-in requirements. See [CI](docs/ci.md) and
[manual acceptance checks](docs/local-testing.md#manual-acceptance-checks).

Work in focused commits on a feature branch, keep the documentation aligned with
the implementation, and open a pull request for team review. Keep production
research disabled during development unless explicitly authorized. Follow the
[project contribution instructions](AGENTS.md) and proposed
[engineering principles](docs/constitution.md). Do not edit already applied
schema migrations; add a new version when the database schema changes.

## Important limitations

- Keyword-based RSS filtering checks recent titles and summaries from its feed;
  optional AI discovery searches and cross-checks additional online sources.
  Neither method guarantees complete discovery or accurate classification.
- Provider outages, source access, indexing delays and configured search limits
  can leave reports or verification groups unchecked. Source independence and
  factual accuracy still need a human decision.
- Duplicate detection and delivery deduplication reduce repeat reports and
  messages but cannot guarantee that every matching incident or crash-related
  retry is recognized. Updating a published record does not queue a new alert.
- AI research may incur costs; usage estimates do not guarantee an exact bill or
  a hard financial cap. Opening the dashboard does not activate AI.
- The current web application has been exercised locally on Windows, with
  automated checks run in a Linux environment. These checks are not complete
  cross-platform, live-provider or deployment acceptance tests. The project
  team's [CI guide](docs/ci.md) and [local walkthrough](docs/local-testing.md)
  describe how to verify the current environment.

## Further documentation

| Document | Purpose |
| --- | --- |
| [Project overview](docs/project-overview.md) | Architecture, existing workflows and known limitations |
| [Local development and testing](docs/local-testing.md) | Windows setup and manual acceptance tests |
| [Hosting and deployment](docs/hosting.md) | Railway, database and server configuration |
| [Administration and operations](docs/operations.md) | Accounts, Telegram controls and operator setup |
| [AI monitoring](docs/ai-monitor.md) | Search activation, verification, coverage and costs |
| [Workbook import and data model](docs/data-import.md) | Historical import and preserved source fields |
| [Backend configuration and API](mcad/README.md) | Server, API contracts and notification behavior |
| [Frontend development](frontend/README.md) | Vite frontend and build |
| [Incident review specification](docs/specs/incident-review/spec.md) | Human review and verified update rules |
| [Roadmap](docs/roadmap.md) | Planned work and decisions |
| [Legacy standalone prototype](docs/legacy-prototype.md) | Historical instructions for `bot.py`, `commands.py` and RSS-only testing; not the current deployment workflow |

The original standalone scripts are retained for historical reference. They do
not use the current incident review system or shared notification database and
must not run alongside the integrated production bot.
