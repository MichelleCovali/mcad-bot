# Safe local walkthrough (Windows PowerShell)

Use a fresh extraction or clean clone of the current branch; do not copy an old
virtual environment, build output or production database into it. These steps
use only fictional data and do not activate paid research or Telegram polling.

## Start the application

From the repository root (Python 3.12 or 3.13, Node.js 20.19+; CI uses Python
3.12 and Node 22):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Open the root `.env` and use a **new local SQLite file**:

```ini
DATABASE_URL=sqlite:///data/mcad-preview.sqlite3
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

Inherited environment variables override the file; check for overrides before
running migrations. Do not copy production secrets. Create a preview candidate
only when the file does not exist (the helper refuses existing files):

```powershell
.\.venv\Scripts\python.exe create_test_candidate.py --database data/mcad-preview.sqlite3
.\.venv\Scripts\python.exe -m mcad migrate
.\.venv\Scripts\python.exe -m mcad create-admin --email admin@mcad.local
.\.venv\Scripts\python.exe -m uvicorn mcad.api:app --host 127.0.0.1 --port 8090
```

Choose a password with at least 12 characters. For an existing local account,
use `python -m mcad reset-password --email admin@mcad.local` with that
environment's Python. Keep the backend terminal open.

In a second terminal at the project root:

```powershell
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Open [health](http://127.0.0.1:8090/api/health) and then
[administration](http://localhost:5173/admin) (use the actual Vite port if it
changes). Both processes must remain running. Production-style testing uses
`npm run build` in frontend and the FastAPI address
`http://127.0.0.1:8090/admin`. Restart after rebuilding; hard-refresh if the
browser has old asset names cached. Vite preserves the browser Host for the
API's same-origin write checks. Do not disable CSRF protections to fix a 403.

If Python reports an import error from a native dependency, recreate the
virtual environment and reinstall requirements; this does not change the
database. A blank page should be diagnosed with the browser console and
Network panel. Verify the JavaScript asset responds with JavaScript MIME type.

## Manual acceptance checks

- Sign in with the local account and view the fictional candidate. Reject with
  an explanation or publish only into the isolated database after entering two
  independent fictional test sources. Verify the queue and published list.
- Open Published incidents, edit a fictional record and inspect its revision.
- Open AI discovery; a disabled server must not permit running a search.
  Inspect recent run and source-check records and cost estimates without
  activating research.
- Open Telegram → **Connection & alerts** for bot diagnostics, a test message,
  saved audience counts and delivery history. Open **Users & access** to inspect
  or explicitly save the subscriber policy and editor permissions. Switching
  views retains unsaved access edits. A configured credential is not proof of delivery.
- To send a real *connection test*, use a dedicated test bot and private
  personal chat ID in `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`, then
  restart the backend. Keep workers disabled. Press **Check bot**, then
  **Send test message**; confirm receipt in Telegram. No incident is published.
- To test actual bot commands or editorial callbacks, use an isolated test bot,
  never a token actively polled by another service. Enable background workers
  and Telegram polling only, leave RSS and AI off, then use `/menu`, `/id`,
  `/subscribe`, `/missed` and `/unsubscribe`. Configure a private review chat
  or listed editor as described in [operations](operations.md). Actual review
  callbacks require a saved candidate and matching delivery record; a visual
  message preview cannot test authorization or publication.
- If testing `/missed`, use a fictional public URL and confirm the bot acknowledges
  the unverified submission. No separate admin inbox is provided; use the existing
  incident editor for manually verified additions.
- Stop both processes and leave paid research disabled when finished.

Automated tests: `python -m pytest tests -q`; inside frontend, run
`npm test`, `npm run build`, and `npm run test:sites`. See [CI](ci.md) for
opt-in PostgreSQL, workbook and Docker checks.
