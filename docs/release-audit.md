# Which version of MCAD was live on 16 December 2026?

**The site was responding, but it was running an older version.** GitHub had received three pushes to `main` since the last Railway deployment. All three passed automated checks. None had started a new deployment at the time of this review.

| Where we checked | Version on 16 December | What this tells us |
| --- | --- | --- |
| [GitHub main](https://github.com/MichelleCovali/mcad-bot/commit/3527091588f06598732122947edce9487cc6ba36) | `3527091` from 16 December | Includes the RSS fix, published incident editor, edit history and redesigned map and admin screens. |
| [Railway application](https://mcad-web-production.up.railway.app/) | [`b6711c9`](https://github.com/MichelleCovali/mcad-bot/commit/b6711c9) from 1 December | The site, administrator sign-in page and health endpoint responded. The database was connected. |
| [Difference between versions](https://github.com/MichelleCovali/mcad-bot/compare/b6711c9...3527091) | Eight commits, including merges, across 37 changed files | Users could open the site but could not yet use the newer features. |

A green GitHub check means a particular revision passed its tests. Railway needs a separate deployment trigger to build that revision. We found no active automatic deployment trigger for the service during this check. The audit did not establish why it was missing.

For a current check, compare the commit identifier on the default GitHub branch with the active deployment in Railway. The [deployment guide](hosting.md#diagnose-a-missing-deployment) explains how to distinguish a missing trigger from a failed build.

## Push and pull request history

Each row shows the result of a push to `main`. Times and dates use UTC. The two frontend changes on 16 December arrived in a single push.

| UTC date | Change reaching main | Commit | CI |
| --- | --- | --- | --- |
| 16 Dec | [Vite login proxy](https://github.com/MichelleCovali/mcad-bot/commit/cff4eff) and [admin and map redesign](https://github.com/MichelleCovali/mcad-bot/commit/3527091), pushed directly | `3527091` | [Passed](https://github.com/MichelleCovali/mcad-bot/actions/runs/49770008754) |
| 14 Dec | [#8](https://github.com/MichelleCovali/mcad-bot/pull/8) Published incident editor, stale-write protection and attributed revision history | `42ceb69` | [Passed](https://github.com/MichelleCovali/mcad-bot/actions/runs/49424503331) |
| 14 Dec | [#7](https://github.com/MichelleCovali/mcad-bot/pull/7) Retry failed initial RSS checks before accepting a baseline | `aeeabea` | [Passed](https://github.com/MichelleCovali/mcad-bot/actions/runs/49421317761) |
| 1 Dec | [#5](https://github.com/MichelleCovali/mcad-bot/pull/5) Search coverage and independent-source review | `b6711c9` | [Passed](https://github.com/MichelleCovali/mcad-bot/actions/runs/46650869723) |
| 22 Nov | [#4](https://github.com/MichelleCovali/mcad-bot/pull/4) Incident review with admin and Telegram | `9d2818f` | [Passed](https://github.com/MichelleCovali/mcad-bot/actions/runs/45068893703) |
| 19 Nov | [#3](https://github.com/MichelleCovali/mcad-bot/pull/3) Telegram classification corrections | `29dd0a7` | [Passed](https://github.com/MichelleCovali/mcad-bot/actions/runs/44501661313) |
| 17 Nov | [#2](https://github.com/MichelleCovali/mcad-bot/pull/2) Operations workspace, discovery controls and incident filters | `1efdaaf` | [Passed](https://github.com/MichelleCovali/mcad-bot/actions/runs/44123002362) |
| 9 Nov | [#1](https://github.com/MichelleCovali/mcad-bot/pull/1) Integrated application, alerts and continuous tests | `7ef8ec8` | [Passed](https://github.com/MichelleCovali/mcad-bot/actions/runs/42618992457) |

All four jobs passed for the 16 December version. They checked the backend, PostgreSQL, frontend and production container. The [testing report](testing.md#automated-checks-and-reproduction) also covers the isolated local checks. The [workflow](../.github/workflows/ci.yml), [Dockerfile](../Dockerfile) and [Railway configuration](../railway.toml) were unchanged between the two versions.

## Open pull request and local changes

[PR #6](https://github.com/MichelleCovali/mcad-bot/pull/6) was a draft at `850a18a`. Its [last checks](https://github.com/MichelleCovali/mcad-bot/actions/runs/47812948789) passed on 7 December. The subsequent frontend changes on `main` introduced merge conflicts in `AIMonitorSettings.jsx` and `admin-workspace.css`. The pull request and later local experiments were outside the tested release.

## How to verify the next release

1. Check that the selected repository, branch and automatic deployment settings match the intended release. Review all pending settings before applying them.
2. Confirm that GitHub checks passed for the approved commit. Before upgrading the database, verify a usable backup. The [edit history migration](../mcad/migrations/v0013_edit_history.py) runs at application startup.
3. After deployment, compare the active commit with the approved one. Check the [service health](https://mcad-web-production.up.railway.app/api/health), open the map, sign in and inspect **Published incidents** and **Edit history**.
4. On the next approved push, confirm that Railway starts a deployment automatically. A successful manual deployment alone cannot demonstrate that future pushes will deploy.
