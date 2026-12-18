# Prototype Instructions

Run the local server yourself and open the preview in the browser available to this environment. Do not give the user server-start instructions when you can run it.

Before making substantial visual changes, use the Product Design plugin's `get-context` skill when the visual source is unclear or no longer matches the current goal. When the user gives durable prototype-specific design feedback, preferences, or decisions, record them in `AGENTS.md`.

When implementing from a selected generated mock, treat that image as the source of truth for layout, component anatomy, density, spacing, color, typography, visible content, and hierarchy.

Build app UI in `src/`. Keep `.openai/hosting.json`, `worker/index.js`, `scripts/prepare-sites-build.mjs`, and `tests/sites-worker.test.mjs` intact so the same local prototype can be handed to Sites. Before a Sites handoff, run `npm run build` and `npm run test:sites`; the build must leave `dist/client/index.html`, `dist/server/index.js`, and `dist/.openai/hosting.json`.

Use the private MCAD workbook's structure for incident data. Preserve the current Telegram message format. AI search is prepared but must remain disabled until the user explicitly requests activation; opening settings and saving a paused schedule must not run a search.

Keep incident type and country filters visible on both the map and list. Both views use the same search and filter selections.

Make the administration and sign-in pages look like part of MCAD. The administration workspace uses the public site’s navy and blue identity, a grouped sidebar, and a compact white header. The MCAD name is not a link. Public incident map, in the header, is the only control that leaves administration. Overview is a status summary; the sidebar is how you open each area. Keep every existing admin destination, field, and action. Do not let the public site’s mobile header rules stretch the administration header. Explain status, configuration, and human decisions visually instead of removing detail. The public incident map uses the same white header, navy, blue, and type sizes as administration. The map fills the page, with search and the type and country filters kept visible. Overview shows administrators a spend chart for recent runs. AI discovery keeps the full usage view: today’s allowance, spend against the daily warning, that chart, and the table of drafts, searches, and tokens. Missing estimates stay unmarked rather than shown as zero.

Keep Telegram administration focused on connection, tests, notification routing, delivery history, and user permissions. Use separate Connection & alerts and Users & access views with drafts retained; do not introduce a separate missed-event inbox when the existing manual incident editor is sufficient. Preserve the original bot commands and workflows.
