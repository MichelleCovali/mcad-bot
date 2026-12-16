# How well did MCAD find maritime cyber incidents?

[Printable report (PDF)](MCAD-Testing-Report.pdf) · [All nine search trials](#live-discovery-results) · [Cost calculation](#how-costs-were-calculated) · [Software tests](#automated-checks-and-reproduction)

**On 25 November, the higher limit helped the bot find one more report for about five cents extra. Neither report had enough independent evidence to confirm an incident.** We tested each limit once for this time period. The result gives us a reason to keep testing 60 actions, but it cannot tell us how many incidents MCAD will find tomorrow.

## What changed when we doubled the limit?

We asked the bot to search the same part of the day twice. Both runs started with the same archive. The bot chose its own search terms and websites.

| 25 November 2026, midnight to 12:54 in Amsterdam | Limit of 30 actions | Limit of 60 actions |
| --- | ---: | ---: |
| Relevant claims found across the two cases we checked | 1 of 2 | 2 of 2 |
| Drafts saved for a reviewer | 1 | 1 |
| Incidents confirmed by independent evidence | 0 | 0 |
| Estimated API cost for the run | $0.73 | $0.79 |

**Why only one draft in both runs?** At 30 actions, the bot found a claim about ADN Energía. At 60, it also found a claim about Red Sea Marine Services. It saved the second claim for review and held the first for another check because it could not verify one of the cited links against the pages it had visited.

**Why zero confirmed incidents?** A company website can show that a business operates a port. That alone says nothing about whether an attack happened. Three articles repeating the same allegation still provide only one account. MCAD requires two independent accounts of the event and an editor's approval before publication.

**Did we find everything?** We know the bot missed cases. In a separate multi-day test, the 60-action run found one of three reports identified in advance. Even a manual search can miss a report, as it did with ADN Energía. We cannot measure worldwide coverage from these trials.

## Which setting should we use?

Keep **60 actions** as the starting point for the next comparison. It found an additional lead in the closest test. We still need to measure how often those extra leads become confirmed incidents. The bot can finish early, so doubling the limit does not automatically double the cost.

An **action** is one web operation. The bot can search, open a page or look for text on a page. A single search can include several search phrases. The provider reports a separate search count for billing.

| Where the bot can spend its actions | 15 allowed | 30 allowed | 60 allowed |
| --- | ---: | ---: | ---: |
| First search for reports | 3 | 5 | 10 |
| Second search for anything missed | 2 | 5 | 10 |
| Check sources and, if possible, location | 10 | 20 | 40 |

For example, the 60-action run on 25 November used **62 distinct search phrases**, completed **33 web actions**, and recorded **21 search requests** for pricing. These numbers measure different things.

New installations start with three runs per day and up to five proposed reports per search pass. At 60 actions per run, schedules of 3, 4 and 6 runs allow up to 180, 240 and 360 actions per UTC day. The trials below compared limits per run. We have no controlled comparison of those schedules or a reliable monthly price from this sample.

[How to configure the worker](ai-monitor.md#configuration-and-activation) · [How the worker splits the allowance](../mcad/research_coverage.py) · [Default settings](../mcad/models.py)

## Live discovery results

A researcher looked for relevant reports and saved the list **before** the bot ran. We call these reports the **reference list**. The bot had no access to the list, suggested websites or expected answers. Each comparison used isolated copies of the same 440-record archive and GPT-6.1 Sol for search and verification. We disabled Telegram and scheduled runs.

All times below are Amsterdam time (CET, UTC+1). The **Phrases** column counts distinct queries in the two discovery passes. **Actions used** and **Search requests** cover all stages that returned usage. The **Drafts** column includes any report saved for review, even if the researcher missed it. All costs are estimates in US dollars.

### 23 November 2026, 00:00 to 17:43

| Search approach | Limit | Phrases | Actions used | Search requests | Reference reports found | Drafts | Cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 15 | 20 | 11 | 9 | 0 of 3 | 2 | $0.360345 |
| Broader search | 15 | 20 | 8 | 7 | 0 of 3 | 0 | $0.269047 |
| Revised search | 15 | 14 | 9 | 5 | 1 of 3 | 1 | $0.281204 |
| Same revised search | 30 | 35 | 14 | 12 | 2 of 3 | 2 | $0.424104 |

The original run saved two drafts but missed every report on the list. The broader search failed verification because one cited page was missing from the record of pages visited. With the revised approach, 15 actions found a vessel-tracking report. Increasing the limit to 30 also found a second lead. Both missed a claim about an offshore supplier.

The four runs cost an estimated **$1.334700**. We changed the search after seeing the first result, so repeating the same cases tested those changes on familiar examples. [Method and precise cut-off](specs/discovery-coverage/local-benchmark.md) · [Test log](specs/discovery-coverage/tasks.md)

### 25 November 2026, 00:00 to 12:54

| Limit | Phrases | Actions used | Search requests | Reference reports found | Drafts | Cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 30 | 29 | 25 | 18 | 0 of 1 | 1 | $0.734636 |
| 60 | 62 | 33 | 21 | 1 of 1 | 1 | $0.789218 |

The researcher had found only the Red Sea Marine Services claim. The bot found the ADN Energía claim independently. This is why the summary compares **two** claims, while the reference list had **one**. Both runs used their entire allowance for the two search passes. They used only part of the allowance for checking evidence.

The extra cost was **$0.054582**, or **7.4%**, calculated before rounding. Neither November reference list contained a confirmed positive case. We cannot use those dates to estimate how often the bot finds confirmed incidents. [Case notes and sources](specs/discovery-coverage/local-benchmark.md#25-november-2026-local-comparison)

### 1 December 2026, three runs with a limit of 60

| Period searched | Phrases | Actions used | Search requests | Drafts | Cost |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 Dec, 00:00 to 13:20 | 62 | 35 | 29 | 1 | $1.020961 |
| 25 Nov, 13:00 to 1 Dec, 00:00 | 53 | 20 known | 15 known | 0 | $0.520032 known |
| 30 Nov only, follow-up | 70 | 37 | 28 | 2 | $0.989415 |

- **Single day.** The bot saved a claim about HEB Construction for review.
- **Several days.** It found Livorno but missed Rotterdam and Åland. Verification timed out after about three minutes. The worker kept all six leads for later review. The provider returned usage for discovery only.
- **Follow-up.** Narrowing the search to 30 November brought up Rotterdam. A citation still needed checking. We already knew about the miss, so this retry does not increase the original score of one out of three.

The three runs cost **$2.530408 in known estimated usage**. The timed-out request may have incurred an additional charge. [December cases and sources](specs/discovery-coverage/local-benchmark.md#1-december-2026-60-action-default)

## How costs were calculated

The estimate adds the cost of processing text to the provider's search fees. For the 30-action test on 25 November, text processing cost an estimated **$0.554636** and 18 searches at $0.01 each added **$0.180000**. That gives **$0.734636** for the run.

| Type of text processed | Tokens in that run | Historical rate per million tokens |
| --- | ---: | ---: |
| New input | 194,721 | $2.00 |
| Previously cached input | 9,911 | $0.10 |
| Input saved for 30 minutes | 26,065 | $2.50 |
| Input saved for 12 hours | 0 | $5.00 |
| Output, including reasoning | 9,904 | $10.00 |

These were the rates configured for the tests. The [cost calculator](../mcad/ai_monitor.py) rounds each stage to six decimal places. Use the provider's invoice for actual charges. A missing usage report leaves the cost unknown.

## What else did we test?

| Question | What the test showed |
| --- | --- |
| Can the bot avoid checking the same report twice? | Three live tests on 23 November exposed a retry bug. After the fix, the last run skipped one cached report, opened one new page and reopened none. The three tests cost an estimated $1.293284, separate from the nine trials above. |
| Can it update an existing incident? | On 24 November we replayed recorded responses against two sample records. Both updates matched their originals. One source could add a citation, but could not change a confirmed fact. The update sent no second publication alert. |
| Can it locate an incident? | On 25 November an exercise with a supplied link found a documented headquarters address. The incident location remained unknown. This tested the location lookup only. |
| Who receives Telegram alerts? | A 7 December simulation queued alerts for both test subscribers when two independent accounts supported a new report. A single account queued none. |
| What happens after a restart? | A 9 December local test stopped a worker with 60 waiting reports and 10 new ones. After restart the worker checked each of the 70 once. This test used unpublished changes. |

The [7 December tests](https://github.com/MichelleCovali/mcad-bot/blob/850a18a47c2dd71bd3724e08a0dda7880844a3ac/docs/specs/discovery-coverage/tasks.md) used the draft feature branch. The [main version tested on 16 December](https://github.com/MichelleCovali/mcad-bot/blob/3527091588f06598732122947edce9487cc6ba36/mcad/ai_monitor.py) still saved up to 30 deferred leads per run and used one verification request. The restart result applies only to the local experiment.

## Automated checks and reproduction

### Main branch, 16 December 2026

We tested an isolated copy of [commit 3527091](https://github.com/MichelleCovali/mcad-bot/commit/3527091588f06598732122947edce9487cc6ba36). The automated tests simulated OpenAI and Telegram. They generated no paid requests or messages. See the [release audit](release-audit.md) for the version running on Railway that day.

| Check | Result |
| --- | --- |
| Backend and database | All 424 tests and 23 subtests passed. The run covered SQLite, nine PostgreSQL cases and the optional workbook. Zero skips and eight deprecation warnings. Python 3.12.3 and PostgreSQL 17.5. |
| Frontend | All 53 tests, the production build and four hosting checks passed with Node 22.22.2. |
| Local application | The map and admin pages loaded. The health check reported a connected database. The protected monitor endpoint rejected an anonymous request with HTTP 401. |
| Container | Local Docker was unavailable. The [GitHub Actions run](https://github.com/MichelleCovali/mcad-bot/actions/runs/49770008754) passed all four jobs, including the container check. |

The separate 9 December local version passed 487 Python tests, 27 subtests, 59 frontend tests, the build and four hosting checks. The browser displayed all 28 sample reports across several pages. These counts describe a different version.

### How to repeat the checks

Follow the [isolated test instructions](ci.md#reproduce-the-release-check). Record the commit, database, skipped tests and worker settings. Automated checks show how the software handles known inputs. Measuring search quality requires a separate live comparison.

For the next comparison, choose new reporting periods and prepare the reference lists in advance. Start each run with the same archive, models, instructions and candidate limit. Repeat each setting across the same periods, alternating the order. Record missed reports, confirmed incidents, incorrect confirmations, duplicate alerts, delays and costs. Score retries separately. Compare schedule frequency in a separate experiment.
