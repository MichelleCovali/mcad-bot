# MCAD | Maritime Cyber Attack Database

[![MCAD CI](https://github.com/MichelleCovali/mcad-bot/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/MichelleCovali/mcad-bot/actions/workflows/ci.yml)

MCAD tracks cyber incidents affecting ships, ports, offshore facilities and maritime organisations. It also covers disruption to electronic navigation. You can [explore the public map](https://mcad-web-production.up.railway.app/) or switch to the list to see reports without a known location.

**[How MCAD works](docs/project-overview.md)** · **[Search test results](docs/testing.md)** · **[Download the testing report (PDF)](docs/MCAD-Testing-Report.pdf)**

## How an incident reaches the map

1. **Find a report.** MCAD follows RSS feeds. When enabled, the AI worker also searches the open web for new incidents and updates to existing ones.
2. **Check the evidence.** The worker looks for independent accounts of the same event. If three news sites quote one company statement, that counts as one source.
3. **Review the decision.** An editor can publish a new incident, update an existing record, or reject a report. New incidents and changes to confirmed facts require at least two independent sources. A report that needs more evidence can stay in the review queue.
4. **Notify readers.** Telegram can send subscribers an alert for a new incident. Corrections and historical imports do not generate new-incident alerts. [How private review and subscriber alerts work](docs/operations.md#telegram-delivery-and-review)

## What do you want to do?

| Task | Guide |
| --- | --- |
| Find incidents by country, type or year | [Using the map and list](frontend/README.md#explore-incidents) |
| Sign in, invite reviewers or assess a report | [Admin workspace](https://mcad-web-production.up.railway.app/admin) · [Operations guide](docs/operations.md) · [Selection rules](docs/incident-selection-rules.md) |
| Set a schedule or choose a search limit | [AI settings](docs/ai-monitor.md) · [What 15, 30 and 60 actions bought](docs/testing.md) |
| Import an archive from Excel | [Workbook and data model](docs/data-import.md) |
| Run MCAD locally | [Local setup](docs/hosting.md#local-development) · [Backend API](mcad/README.md) · [Frontend](frontend/README.md) |
| Test a change or check a deployment | [Automated checks](docs/ci.md) · [Railway guide](docs/hosting.md) · [Release history](docs/release-audit.md) |

AI search starts paused on new installations. Opening the dashboard or saving a paused schedule makes no paid search request. For development, use an [isolated database and simulated services](docs/ci.md).

## Project notes

The [roadmap](docs/roadmap.md) tracks priorities. The [project principles](docs/constitution.md), [review specification](docs/specs/incident-review/spec.md) and [discovery specification](docs/specs/discovery-coverage/spec.md) describe the design and how to verify changes.

The [standalone Telegram prototype](docs/legacy-telegram.md) uses a separate process. Running it with the same token as the hosted application can interrupt the hosted bot.
