# MCAD map and administration

The React application lets readers explore published maritime cyber incidents and lets reviewers work through incoming reports. The site reads the same archive that the Telegram workers use. Historical workbook data stays on the server.

This guide describes [main at 3527091](https://github.com/MichelleCovali/mcad-bot/tree/3527091588f06598732122947edce9487cc6ba36/frontend). Check the [release audit](../docs/release-audit.md) if a deployed screen differs.

## Local development

Use Node.js 22 and npm to match CI. Start the isolated FastAPI server on port 8090 using the [local setup](../docs/hosting.md#local-development). From the repository root, run the following in a second terminal.

```sh
cd frontend
npm ci
npm run dev
```

Open the URL Vite prints. The development proxy forwards `/api` to `http://127.0.0.1:8090`. On the reviewed main commit it preserves the browser's Host header so the API can validate the sign-in origin. If sign-in fails while the map loads, check the browser origin and proxy configuration before changing credentials.

| Command in `frontend/` | What it checks or produces |
| --- | --- |
| `npm test` | Incident data, requests, form behavior, search coverage displays and reviewed updates |
| `npm run build` | The production browser bundle in `dist/client` and the separate Sites hosting files |
| `npm run test:sites` | Static asset serving, routing and hosting output after the build |

FastAPI serves the production bundle and API on the same origin. The [automated checks](../docs/ci.md) include a container smoke test.

## Explore incidents

Search by organization, title, description, country, year or reference. Combine **Incident type**, **Country** and **Year** with **More filters** for victim type, impact area or country role. Incident type maps to the `method` field. Country role distinguishes the incident location, the victim's country and the threat actor's country. Map and list views retain the same selections. **Go to map** suggestions use a local place index.

Open a record from a marker or list entry. Points cluster as you zoom out. At maximum zoom, the interface can list records that share a location. A headquarters reference identifies the organization and carries its own label. The incident site can still be unknown. Records without reliable coordinates remain in the list as **Unmapped**.

**Copy link** produces a shareable `/?incident=<id>` address. Opening the link selects the record and moves to its point when one is available. The details include references, recorded location precision, workbook provenance and source values. Formula text is displayed as text. External source links use HTTP or HTTPS.

## Data contract

- `GET /api/incidents` returns `items` and `meta`. Metadata includes `total`, `mapped`, `unmapped` and `lastUpdated`. The client refreshes every 45 seconds while visible and when focus or visibility returns. A failed refresh keeps the last successful data on screen with a stale-data warning.
- List fields include `id`, `title`, `year`, `method`, `victimCountry`, `victimType`, `impactArea`, `incidentCountry`, `attackerCountry`, `locationName`, `latitude`, `longitude`, `locationPrecision`, `locationSource`, `description` and `sourceUrl`. Coordinates are either two valid numbers or two null values.
- `GET /api/incidents/{id}` returns the detailed record, including `rawFields`, organizations, actors, location evidence and source rows. See the [API reference](../mcad/README.md#api) and [workbook mapping](../docs/data-import.md).

## Review and publication

Open **Admin workspace** or `/admin` and sign in with email and password. A session cookie identifies the account. **Sign out** revokes the session. Administrators can issue single-use invitations through **Team access**. See [first sign-in and roles](../docs/operations.md#first-sign-in).

1. In **Review queue**, open the report and its sources. Check for independent corroboration, review the proposed fields and resolve any link to an earlier incident.
2. Publish a distinct incident, apply a reviewed update to the original, or reject the report with a reason. The server verifies the role and current record state before writing.
3. On the reviewed main commit, administrators can search **Published incidents**, select a record, compare the draft with the saved value and inspect **Edit history**. If the record changed, compare against the latest version and reconfirm the edit.
4. To import a historical archive, open **AI discovery → Historical workbook import** and select an `.xlsx` file up to 10 MiB. The browser sends the binary workbook to `POST /api/admin/import-workbook`. A repeat upload of the same workbook is idempotent. Historical imports generate no Telegram alerts.

An administrator can also create a record with `POST /api/incidents`. Enter the incident location separately from the victim's country. Leave both coordinates empty when evidence is insufficient. Server workers handle Telegram subscriptions and delivery.

## Browser configuration and maps

Use [the environment example](.env.example) for a local `.env.local`. Browser-visible values are part of the build. Keep database passwords, OpenAI and Telegram credentials and administrator tokens on the server.

| Setting | Use |
| --- | --- |
| `VITE_API_BASE_URL` | Public data endpoint, default `/api`. The signed-in workspace uses same-origin `/api` requests. |
| `VITE_ADMIN_HOST`, `VITE_PUBLIC_ORIGIN` | Optional admin host and return link to the public explorer. See [domain setup](../docs/operations.md#optional-admin-hostname). |
| `VITE_GOOGLE_MAPS_API_KEY`, `VITE_GOOGLE_MAPS_MAP_ID` | Optional browser Maps key and map ID for a local or custom build. The current Railway Dockerfile only exposes the two host arguments above and sets the API path. |

The default map uses OpenStreetMap for roads and Esri World Imagery for satellite tiles. Provider attribution appears on the map. A configured Google Maps build falls back to the default layers if Google fails to load. See [asset provenance](docs/asset-sources.md) and [historical design checks](design-qa.md).
