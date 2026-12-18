# MCAD — shared incident database map

The map and Telegram bot use one Python API and PostgreSQL. Original Excel records are preserved in full: normalized fields for search, original values and links for the detailed record, and import history. Real data is not embedded in browser code.

## Development

Node.js 20.19+ and npm are required. Start the Python API from the project root on port 8090, then run `npm install` and `npm run dev` in `frontend`. Vite routes `/api` to `http://127.0.0.1:8090`. Browser settings can be saved in `.env.local`, following `.env.example`.

`npm run build` creates the client in `dist/client`; the Python server serves it at the same address as the API. `npm test` checks the data contract and protected requests. `npm run test:sites` checks retained compatibility with the static hosting template.

## Map data

By default, `VITE_API_BASE_URL=/api`. The map loads `GET /api/incidents`, then refreshes data every 45 seconds while the tab is visible and when returning to the tab. A refresh error marks the data as stale; previously loaded records remain on screen.

Example list response: `{ "items": [...], "meta": { "total": 440, "mapped": 426, "unmapped": 14, "lastUpdated": "..." } }`. These figures illustrate the response shape; the interface displays actual server data. Main fields: `id`, `title`, `year`, `victimCountry`, `victimType`, `impactArea`, `incidentCountry`, `attackerCountry`, `locationName`, `latitude`, `longitude`, `locationPrecision`, `locationSource`, `description`, `sourceUrl`.

Coordinates allow only a pair of numbers within valid ranges or two `null` values. Records without reliable coordinates remain in the list as **Unmapped**, without an invented map point. Incident country and victim organization country are separate fields. Geographic precision and source are visible in the record. Clusters group nearby and coincident points; at maximum zoom, the list of incidents at the same point opens.

The record opens from a marker via **Open incident record** or from **List**. `GET /api/incidents/{id}` returns original `rawFields`, organizations, actors, geography, references and source rows. Excel formulas are displayed as text. References allow HTTP and HTTPS. **Copy link** copies `/?incident=<id>`, which opens the specific record and moves the map to a known point. The Telegram bot uses this address.

Keyword search across title, description, country and other fields works together with **Incident type**, **Country** and **Year** filters. Incident type comes from `method`. Under **More filters**, users can choose the country role (incident location, victim country or attacker country), victim type and impact area. Switching between map and list preserves all filters. **Go to map** suggestions use a local country and city catalog.

## Reviewing and publishing new records

The **Admin workspace** link or `/admin` opens the panel with email/password sign-in. Administrators invite members under **Team access**. A protected cookie stores the session; **Sign out** revokes it. Initial account and separate address setup are described in the [startup guide](../docs/operations.md).

The panel loads `/api/admin/candidates`, lets reviewers read original sources and check details, then publishes through `/api/admin/candidates/{id}/approve`. Manual creation (`POST /api/incidents`) is available to administrators. The API checks the session and role for each operation. Specify actual incident location separately from victim organization country. If reliable coordinates are unavailable, leave both fields blank. Existing incident updates and rejection feedback are also handled in the review queue; see the [incident review specification](../docs/specs/incident-review/spec.md).

Historical import does not create mass notifications. New published incident notifications are handled by the server queue, not the browser. Telegram availability depends on server settings and subscriptions.

## Map layers

Without a Google key, the road layer uses OpenStreetMap and the satellite layer uses Esri World Imagery. Provider attribution appears on the map. These layers differ from Google Maps in the original site. `VITE_GOOGLE_MAPS_API_KEY` and the optional `VITE_GOOGLE_MAPS_MAP_ID` connect your Google Maps project; a valid key is required. A fallback layer is provided when Google is unavailable.

All `VITE_*` values are visible to the browser. Database passwords, `TELEGRAM_BOT_TOKEN` and `ADMIN_API_TOKEN` are configured on the server only. Original design asset provenance is documented in [docs/asset-sources.md](docs/asset-sources.md).

Under **Settings → Historical workbook import**, an administrator can import an `.xlsx` file up to 10 MiB. The file is sent as the binary body to `POST /api/admin/import-workbook` with an administrator session; it does not enter source code or public resources. Reimporting an already-known workbook does not create duplicates, and historical records do not trigger notifications.
