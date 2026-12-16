# How MCAD works

The Maritime Cyber Attack Database (MCAD) records cybersecurity incidents affecting maritime organizations, vessels, ports, offshore infrastructure and navigation systems. Readers can search the public archive or subscribe to Telegram. Reviewers assess reports, and administrators manage published records, access and monitoring.

This overview describes [main at 3527091](https://github.com/MichelleCovali/mcad-bot/tree/3527091588f06598732122947edce9487cc6ba36), reviewed on 16 December 2026. Railway was still serving the 1 December revision at the time of inspection. The [release audit](release-audit.md) identifies which changes were pending. The [testing report](testing.md) covers the evidence for each version.

## From a report to the archive

1. **Collect.** The RSS worker records its first successful read as a baseline and queues relevant later stories. When enabled, AI discovery searches the open web for new incidents and developments. It runs a primary search and a complementary pass within the configured budget.
2. **Check the evidence.** The worker compares leads with known reports and the archive, checks the reporting window, opens sources and records uncertainties. A repeated press release counts as one reporting origin. An operator profile can establish a maritime connection while the alleged incident remains unconfirmed.
3. **Review.** An editor inspects the evidence, checks the affected organization and event date, and decides whether to approve, update or reject. A one-source lead can enter review. Publishing a new incident or changing confirmed facts requires two independent supporting origins. A single useful new citation can be added to an existing record without changing its facts.
4. **Preserve the record.** A new incident gets its own identity. An update keeps the existing identity, earlier evidence and revision history. The published incident editor checks the version the administrator opened. If another edit wins, the administrator compares the latest saved value with the retained draft before resubmitting.
5. **Notify.** The server queues eligible Telegram deliveries. Operators can review delivery status independently of the public record. A reviewed update or historical import does not send a new-incident alert.

For example, an article can link to an earlier port outage and supply a new source. If that source repeats the original statement, it may improve the references while leaving the cause unconfirmed. If two independent accounts establish a new material fact, the editor can select that change, confirm the original incident and save a revision. [Selection rules](incident-selection-rules.md) · [Review decisions](operations.md#review-and-edit-incidents)

## Components and ownership

| Component | Responsibility | Reference |
| --- | --- | --- |
| React explorer | Search, country roles, shared map and list filters, incident details and shareable links | [Frontend guide](../frontend/README.md) |
| Administrative workspace | Account sessions, review queue, published records, discovery settings, feedback, prompt versions and invitations | [Operating guide](operations.md) |
| FastAPI and SQLAlchemy | Validate requests, enforce roles, persist reports, revisions and outbox records, serve the built site | [Backend reference](../mcad/README.md) |
| RSS and AI workers | Poll feeds, discover leads, compare evidence, record attempts and prepare review candidates | [Workers](../mcad/workers.py) · [AI monitor](ai-monitor.md) |
| Telegram workers | Process subscriptions, route draft and publication messages, retry temporary failures and record feedback | [Delivery and review](operations.md#telegram-delivery-and-review) |
| PostgreSQL and workbook import | Preserve original fields, source references, dates, geographic precision and import history | [Workbook guide](data-import.md) · [Migrations](../mcad/migrations/__init__.py) |
| GitHub Actions and Railway | Test each push and PR, build the image, apply schema migrations at startup and check readiness | [Checks](ci.md) · [Hosting](hosting.md) |

## What recipients see

On the reviewed main commit, a configured private review chat receives AI drafts, including uncertain or related reports. With that routing disabled, active subscribers can receive eligible, supported new research alerts. A publication alert can then reach subscribers who have not already received that report. A crash between an external send and the database acknowledgement can still produce a repeat delivery. [Notification implementation](https://github.com/MichelleCovali/mcad-bot/blob/3527091588f06598732122947edce9487cc6ba36/mcad/candidate_alerts.py)

The public list includes incidents without usable coordinates. The map can display a documented headquarters reference with an explicit label. The victim's country, a company's headquarters and the incident location are separate facts. Dates retain the precision supported by the sources.

## Monitoring and costs

New installations default to three scheduled runs per UTC day, five candidates per discovery pass and a ceiling of 60 web actions per run. Operators can select 3, 4 or 6 runs per day. Existing installations retain their saved settings. The dashboard records attempts, source checks and estimated costs where usage is available. The [benchmark tables](testing.md#live-discovery-results) separate web actions, query strings, billed searches, saved drafts and independent confirmations.

A complete search run records what the worker attempted. Independent comparison against known cases is needed to measure omissions. The reviewed main version retains up to 30 deferred leads in a run snapshot. Usage history, grouped verification and later local recovery experiments have separate release status. [Release boundaries](release-audit.md#open-pull-request-and-local-changes)

## Running and changing MCAD

Start with the [local development guide](hosting.md#local-development) and an isolated SQLite database. Run the [test suite](ci.md) with synthetic providers and optional disposable PostgreSQL. The [roadmap](roadmap.md), [review specification](specs/incident-review/spec.md) and [discovery specification](specs/discovery-coverage/spec.md) record the expansion plans and acceptance criteria. Keep changes on a feature branch, review the PR, verify CI and compare the active Railway SHA with the approved revision.
