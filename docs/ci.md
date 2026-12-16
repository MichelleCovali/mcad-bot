# Automated checks

See the [testing report](testing.md) for measured results by search allowance and the [release audit](release-audit.md) for the corresponding GitHub and Railway revisions.

The `MCAD CI` workflow runs on every push, pull request and manual dispatch. Its
four stable job names are `backend`, `postgres`, `frontend` and `container`.
GitHub displays each result in the pull request's Checks tab and the repository's
Actions tab. A red result includes the failing test or build log. Merging a pull
request also triggers the push checks on the resulting `main` commit.

- `backend` runs the Python suite with isolated SQLite databases and synthetic
  OpenAI/Telegram clients.
- `postgres` creates a disposable PostgreSQL 18 service, upgrades an existing v1
  database through all migrations, checks repeat migration and preserves existing
  data. It also exercises atomic candidate alerts and per-recipient notification
  suppression when a human publishes the candidate.
- `frontend` installs the lockfile, runs browser-data/form tests, builds the
  production frontend and checks the hosting output.
- `container` builds the production Docker image, starts the actual application
  as its non-root user, then checks readiness, frontend serving and administrator
  authentication. It uses a SQLite database under `/tmp`, with AI and external
  workers disabled.

Actions are pinned to official release commit SHAs. The workflow has read-only
repository permission and needs no repository secrets. It never receives the
Railway database URL, Telegram token, OpenAI key or administrator token.
`tests/conftest.py` clears inherited credentials before importing the application
and blocks external `requests` HTTP calls. Tests must use injected clients;
FastAPI's in-process test transport and local PostgreSQL remain available.

Install local test dependencies and run checks:

```sh
python -m pip install -r requirements-dev.txt
python -m pytest tests -q
cd frontend
npm ci
npm test
npm run build
npm run test:sites
```

PostgreSQL checks are opt-in locally. Set `MCAD_TEST_POSTGRES_URL` to a disposable
loopback PostgreSQL database whose name starts with `mcad_ci`. Each test creates
and removes its own randomly named schema. Remote databases and production-like
database names are refused. CI supplies this database automatically.

The private workbook is intentionally excluded from Git and CI. Its existing
opt-in checks run locally when `MCAD_TEST_WORKBOOK` points at the file. CI uses
synthetic data for ordinary importer and field-roundtrip checks.

The workflow reports failures; repository administrators can additionally make
these four checks required in a branch ruleset. CI itself neither runs AI
research nor deploys the application.

## Reproduce the release check

For a release comparison, record the full commit ID and export that revision into a new directory. Running the suite in an existing checkout can accidentally include uncommitted changes. Install the dependencies from that export and select only a disposable database for the optional PostgreSQL checks.

```sh
git fetch origin main
git rev-parse origin/main
git archive --format=tar --output=mcad-main.tar origin/main
mkdir mcad-main-check
tar -xf mcad-main.tar -C mcad-main-check
cd mcad-main-check
```

Run the checks above inside the export. For the image smoke test, follow the [container job](../.github/workflows/ci.yml) with the local Docker daemon running. It builds the root image, starts an empty SQLite archive on loopback with external workers disabled, checks health, HTML and HTTP 401 on a protected endpoint, and removes the test container. Record local and hosted results separately.

The release record should include the commit, test environment, passed and skipped checks, provider mode and any unverified paths. For discovery evaluations, also retain the UTC interval, model IDs, prompt version, action and candidate limits, actual queries, observed actions, billed searches, token usage, late or missed leads and reviewer decisions. Keep raw research traces and credentials private.
