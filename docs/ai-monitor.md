# AI incident monitoring

The monitor is implemented but **paused by default**. Adding `OPENAI_API_KEY`, deploying,
opening the administrator panel, importing Excel, and saving a schedule do not start a search.
Automated checks use synthetic clients. An explicitly requested local live pilot is
documented separately below; adding credentials still does not activate monitoring.

## Configuration and activation

Keep `ENABLE_AI_SEARCH=false` in Railway while preparing the application. Keep the OpenAI
key in the backend service variables; it is never returned by the API or bundled into the
frontend. The administrator panel reports only whether a key is configured.

There are two independent switches:

1. The server environment variable `ENABLE_AI_SEARCH` defaults to `false`.
2. The saved administrator setting `enabled` also defaults to `false`.

Both switches and a configured key are required for any paid search, including a manual
run. The server blocks enabling the saved switch while its environment switch is off.
Later activation must be intentional: enable the server switch, then enable monitoring
in the administrator settings. A background schedule additionally requires
`ENABLE_BACKGROUND_WORKERS=true`. A manual run does not require background workers.
Pausing in the panel prevents new runs and is checked again immediately before each paid
stage and before candidate storage. It cannot cancel a provider request already in flight.

Settings allow **3, 4, or 6 runs per day** (intervals of 8, 6, or 4 hours),
1–10 discovery proposals per pass, and 2–60 web tool calls per run. New installations
default to 3 runs/day, 5 candidates and 60 actions. Upgrades preserve existing action
allowances; changing a local pilot does not change production settings.
The reporting window is automatic. The first collection covers the UTC day and at
least one scheduled interval plus overlap. Subsequent runs continue from the last
durably recorded, non-truncated discovery pair, overlapping by 2, 1.5 or 1 hours for
3, 4 or 6 daily runs respectively. Failed or partial discovery cannot advance the
checkpoint. Downtime is caught up in bounded windows with at most 24 hours of progress
per run, preserving the earliest failed initial interval. Exact comparison and replayed
searches never advance the live checkpoint. The historical `lookbackHours` API field
is accepted for compatibility but no longer controls continuous collection or appears
as an editable setting.
When the end of the recovery window still trails the present by at least one
scheduled interval and the budget is at least 30 actions, MCAD checks recent
reports first. This separate check covers one scheduled interval plus overlap.
It can send leads straight to verification, but it never advances the historical
checkpoint. Its results, failures, queries and allowance appear separately in
the run details. Exact benchmarks always use only their requested window.

The schedule begins when
enabled and due; it is interval based rather than tied to local wall-clock hours.
Daily quotas use UTC and include manual, failed, and interrupted attempts because those
attempts may already have incurred usage. A database lease prevents overlapping workers
or manual runs. There are no automatic provider retries.

Administrator endpoints (administrator session or optional maintenance bearer credential):

- `GET /api/admin/ai-monitor`: settings, readiness and recent runs.
- `PATCH /api/admin/ai-monitor`: save settings; this request does not run a search.
- `POST /api/admin/ai-monitor/runs?background=true` reserves one run after the
  activation, daily allowance and concurrent run checks. HTTP 202 returns the
  run ID and initial status. The administration page checks the saved status by
  ID without submitting another search. Closing the page does not pause a run.
  If a connection drops, check the latest run before making another request.
  Work runs in the application process. A service restart can interrupt it, and
  the usual lease expiry and deferred queue recovery apply.
- `POST /api/admin/ai-monitor/runs` without the flag retains the synchronous
  response for existing integrations. Long calls may outlast a gateway connection.

## Research and review

The default discovery model is `gpt-6-luna`; the verification model is `gpt-6.1-sol`.
They can be configured server-side through `AI_DISCOVERY_MODEL` and
`AI_VERIFICATION_MODEL`. Availability depends on the OpenAI project's model access.

Discovery searches the open web without a fixed publisher whitelist. It seeks actual
maritime cybersecurity events, including port, vessel, shipping, offshore and navigation
system incidents. The verifier receives the leads, searches independently, and opens the
original evidence. It is instructed to distinguish original reporting from syndication,
allegations from confirmation, and newly reported incidents from old stories republished
today. Limited recent database titles and rejection feedback help avoid repeats and
known classification mistakes. Pending review reports also form bounded context to
avoid rediscovering the same draft. Discovery can submit a named one-source lead;
the separate verification stage seeks independent corroboration. Retrieved pages and stored feedback are treated as
untrusted content, not instructions.

Discovery runs a primary search and a complementary search for omissions. The second
pass considers the full window even when the first returns nothing, changes query angles
and local-language terms, and covers maritime categories and regions without chosen
publishers. Search priorities supplement this scope. Discovery prioritises the overlap
around the last successful discovery checkpoint and still considers the reporting window, so
late-indexed sources can qualify. Only leads grounded in
the discovery tool's sources reach verification. Exact repeats are screened before spending
on the second model; an empty or omitted/ineligible result can be reused for 24 hours for the
same lead and configuration. The cache key is independent of window length; changed
publication timestamps, material updates, source URLs, prompt versions or scope bypass
it. Cached unresolved leads stay queued until retry rather than disappearing as the
discovery window moves forward. A changed lead or new evidence can be verified again.

A persistent 24-hour resource journal records actual completed public page opens,
not search snippets, and supplies bounded checked URLs and recent queries to subsequent
research stages. This guides searches toward new articles and missing origins without
blacklisting publishers. The provider's built-in search tool still controls individual
opens, so this is not a hard no-revisit guarantee or content-change detector. Observed
repeat opens are counted, and journal entries never establish fresh corroboration.
Each pass has its own proposal limit. The worker combines the results, groups
matching reports and keeps their unique source links in the saved queue. It
bounds the links included in each prompt independently of the stored evidence.
Verification reserves capacity for one search and two page opens per report.
The default allowance selects up to five reports per run, split into groups of
at most two. The maximum is six reports at higher candidate limits.
Selected leads omitted from a valid response stay in
the backlog. Larger batches receive a proportionate output allowance, capped at 18,000
tokens. Recent unresolved drafts are rechecked after a
six-hour cooldown within a separate seven-day followup horizon, with the least recently
checked selected first. Verification uses its own reporting range so deferred evidence
does not age out of a newer discovery slice. Backlog consumption and saved drafts commit
atomically. Successful checks refresh the same untouched draft and retain earlier
evidence. When a pending new incident first gains two independently corroborating
sources, eligible subscribers can receive its first alert even if the second source
arrived on a later check. The queue checks both origins again at delivery and links
to incident evidence. Further refreshes cannot repeat that alert. Private review
routing still takes precedence.
An intervening human decision is preserved. Ambiguous followup results are quarantined
in run evidence rather than creating another draft.

Structured results are checked locally before storage. Each evidence URL must appear
in the verifier's actual tool results or citation trail; excerpts and supported or
contradicted claims are retained. An assessment of `supported` requires two opened source
hosts with different reported origin groups and a usable first-reporting date. A copied
story from the same origin, missing freshness, or search snippets alone remains
`needs_review`. Conflicting claims are labelled `contradicted`. Known old reports are
excluded. Source independence and quoted claims still require human judgement: an
opened URL proves the research trail, not that every model claim is correct.
New verification responses classify each source as `incident_evidence`, `attacker_claim`,
or `background`. Only incident evidence can corroborate the cyber event. An operator's
profile can prove maritime relevance but is not another attack confirmation. Claim
relays remain claims even when many sites repeat them. Conflicting roles for canonical
URL aliases fail closed. Existing untyped evidence can still receive explicit web-curator
review, but cannot enable one-click Telegram acceptance.
Each report is validated separately: one invalid report does not discard valid reports
in the same response. Excluded reports produce a batch warning on retained evidence.
English month names are normalized without inventing day-level precision. A completed
response may contain a dangling in-progress tool item; it contributes no accepted
sources or completed tool calls. Failed or incomplete overall responses still fail.

Every result is a pending candidate. A configured private editorial chat receives
pending AI drafts, including `needs_review` and `contradicted` reports, clearly marked
for further verification. These drafts have no Telegram acceptance action. The editor
can inspect the evidence in MCAD or reply with `/reject` and an explanation. Subscriber
research alerts remain restricted to supported new reports; possible updates and
duplicates never alert subscribers. Publication in either surface requires at least
two independent reporting origins.
Explained rejections become confirmed regression cases for the prompt workflow.
See [the operations guide](operations.md) for the review chat configuration.

Candidate proposals follow the Excel incident structure. Unknown facts remain empty or
`null`; dates keep their source precision, coordinates are not guessed, and the AI cannot
assign curator initials or internal reference numbers. Original source excerpts,
contradictions, uncertainties, reporting dates, the research time and run ID are retained.
Publication records the reviewed proposal and evidence snapshot. Existing Excel import
behaviour and the current Telegram message format are unchanged.

Discovery distinguishes a new incident from a fresh development in an older incident.
Developments explicitly carry `kind: material_update` for changed facts or
`kind: source_update` for newly published independent corroboration of known facts.
Source additions retain the original incident/first-report dates and use the new
source's publication time for collection freshness. Saved older Responses without
this discriminator are read as material updates; they gain no new approval authority.
A factual update must contain new facts corroborated by two independent sources. Reference
overlap and matching incident details can suggest a target. A reviewer resolves
uncertain matches. Approved updates keep the original record and extend its published
history and references. Reposts without new evidence stay out of the review queue. Known analytics
URL parameters are ignored when comparing sources.

An additional independent source remains useful even when incident facts are already
known. Such a finding becomes a source-only proposal for the same published incident,
or augments the same untouched pending report. Research captures pending content
snapshots before paid requests; intervening reviewer changes are preserved and new
unapplied evidence is retained in the run audit. Refreshes preserve original citations,
quotes, reporting-origin labels, contradictions and earlier observations. Actually
reopened pages can supply new checked evidence; omitted cached pages do not get a new
check timestamp. Conflicting source roles or reporting origins remain reviewable.

One genuinely new citation can be approved without changing published facts. Factual
changes still require two independent origins and explicit reviewer confirmation.
Tracking/www/default-port aliases do not count as new citations. Reviewed field changes
are appended to the incident's searchable development history with only the facts and
evidence the reviewer accepted, in the same transaction as the revision. Later research
receives that history; accepting a source addition alone does not invent a new factual
development. Original identifiers, workbook provenance and prior excerpts survive.

Research alerts use their own durable outbox and per-recipient delivery state. Temporary
Telegram failures retry with backoff; opt-outs and reviewed reports cancel unsent research
alerts. At publication, people who already received the research alert are excluded from
the publication alert. Other active subscribers can still receive publication. Sending
and approval lock the same candidate so they cannot normally race into two messages;
the existing crash-after-send limitation remains because Telegram has no idempotency key.

The administrator's Telegram panel can send a labelled connection test to the configured
test chat, at most once per minute. It neither runs AI nor creates an incident. Automated
checks mock both external providers and also exercise PostgreSQL and the production
container; see [CI](ci.md).

## Administration views

**Search activity** shows the newest run, daily and per-run source checks and
the automatic reporting window. A finished request can still have deferred
leads, skipped searches or partial verification; unknown historical coverage
is not marked as successful. **Search settings** groups activation, schedule,
research allowance, models and optional pricing. **API costs** retains the full
usage chart, allowance, warning threshold and run figures. Changing views or
refreshing status never submits research. Pausing future searches does not
cancel a currently accepted job.

## When search stops

The schedule can be enabled while requests are failing. Inspect the latest run
in **AI discovery**, the last successful search period and deferred leads.
An empty result and a failed search mean different things.

- If the account runs out of credits or reaches a spending limit, check billing
  for the configured API project. The worker stops submitting new work in that
  run. It keeps existing leads for retry. The next scheduled run checks access
  again. The worker never switches to a different billing account.
- If an individual verification group stalls, other groups can still save their
  results. A partial result is visible in the dashboard. The independent-source
  rules still apply to every notification.
- If a pass reaches its proposal limit, the next automatic search can cover a
  smaller interval from the same checkpoint. This avoids skipping the rest of a
  busy day. The normal window resumes after both passes complete without gaps.

The worker records only locally defined provider messages. See the OpenAI
[API error reference](https://developers.openai.com/api/docs/guides/error-codes)
for the distinction between rate limits, credits and spending limits.

## Usage and verification

A normal run can start up to five Responses jobs. At the default 60-action
allowance, the two discovery passes get 10 actions each and verification gets 40.
During a delayed recovery with a separate recent search, up to six jobs share
that same limit. The current search gets 8 actions, the two historical passes
get 8 each and verification gets 36. A separate request can add token cost.
With fewer than six allowed tool calls the second pass is budget-skipped
and the run is visibly partial. Empty first-pass results still trigger the second
pass. Each discovery response allows up to 4,500 output tokens. A one-report
verification response allows 9,000 and a two-report response allows 10,000,
including reasoning. A five-report run therefore allows up to 29,000 verification
output tokens across three groups. Longer responses can cost more. The worker
records actual returned usage and keeps unsuccessful reports queued. Truncated
output and citations absent from the verification trail cannot count as confirmation.
A single completed group can use unused actions for a focused
location lookup. When multiple groups are active, verifying their incident evidence
takes priority over a separate map lookup.
Verification groups contain at most two leads. The worker starts them in the background,
checks their status, and saves validated drafts and usage as each group completes.
OpenAI [background mode](https://developers.openai.com/api/docs/guides/background)
temporarily retains data for retrieval even with `store: false`. Polling uses
the accepted job ID. Separate groups can use more input tokens even though
they share a single web action allowance.
The worker waits up to twenty minutes for verification within a thirty-minute
exclusive run lease. Polling an accepted group does not submit a new search.
If a process stops, the dashboard shows the run as interrupted once its lease
expires or changes owners. Refreshing status cannot start a replacement search.
A stalled group remains
eligible for a later run while other completed groups keep their results. Unattempted
leads move ahead of retrying leads. Only the first 60 queued leads appear in a
historical discovery prompt. The saved queue retains the rest for verification.
During recovery, up to two current leads can move ahead of older work. When
capacity permits, the oldest eligible lead and an update with links from several
sites retain early checks. That priority has no bearing on whether
the sources are independent. If the worker cannot safely match a verified report,
it keeps the evidence for review and defers the lead under the usual cooldown.
The next run can retry unfinished leads after a worker restart. It starts a new
provider request for that work. The monitor records partial provider usage when returned.
Run history stores provider-reported input/output tokens, observed web-tool calls,
billable search counts, stage-level usage and rate snapshots, candidate counts,
timestamps and sanitized errors. Billable search counts prefer provider
`tool_usage.web_search.num_requests`; otherwise only known, completed search actions
are counted. Open-page and find actions do not add a search fee. Token estimates
separate uncached input, cached reads, cache writes and output. Optional cached-read,
30-minute-write and 12-hour-write rates can be supplied per model stage. Without a
cached-read rate, full input pricing is explicitly labelled as conservative. Missing
write rates or incomplete usage produce an unavailable estimate rather than zero.
If a request fails without returning usage, the full-run estimate stays unavailable;
`knownEstimatedUsd` retains priced stages without implying the missing request was free.
Some interrupted requests can incur
cost without a returned usage report. These controls limit work; they are not a hard
dollar spending cap. Use the OpenAI project's Usage view for actual billing.

The administrator sees UTC daily search checks and each run's actual window, requested
scope, returned queries, pass status, deferred verification and remaining limitations.
Requested categories do not prove those categories were searched exhaustively. Missing
queries, repeated primary queries, reached limits and failed passes remain visible.
Legacy runs without coverage records are not counted as completed sweeps. Migration 11
adds separate JSON coverage storage without changing usage history or enabling AI.
No search status claims that every maritime incident on the open web has been captured.
See the [agreed discovery scope and verification plan](specs/discovery-coverage/spec.md).

The local Python runner accepts an optional exact, timezone-aware `reporting_window`
for controlled comparisons. It rejects future, reversed or over-seven-day windows
before claiming a paid run; quotas and run timestamps still use actual wall time.
Explicit comparisons do not expand to a UTC day, and precise post-cutoff sources are
excluded. Cutoff-day sources with no publication time remain uncertain. The web/API
settings routes and default scheduling are unchanged. See the [local benchmark method](specs/discovery-coverage/local-benchmark.md).

Automated tests inject synthetic Responses payloads and block external HTTP. They cover
the independent switches, schedule and quota, overlapping calls, pausing at a paid
boundary, malformed/refused/incomplete responses, evidence provenance, stale reports,
duplicates, and the absence of publication or notifications. They do not establish live
model access, live source quality, or a measured per-run price.

## Local live pilot, 23 November 2026

The user requested real incident discovery using separate test credentials and a
private test Telegram bot. No production credentials or production database were
used. Diagnostic Luna discovery returned no candidates. A wider seven-day discovery
and verification sequence using Sol for both stages stored two pending reports and
delivered them to the test reviewer. Both still required further source verification;
neither was published. Model, prompt and time-window changes were combined, so this
does not establish a controlled model comparison or retrieval recall.

The completed paid discovery and verification stages together were estimated at
$0.371381 from returned usage and configured standard rates. All diagnostic stages
with returned usage totalled approximately $0.50. These are estimates, not reconciled
billing or measured daily spending. One verification request returned HTTP 503; its
missing usage cannot establish that it was free. Captured successful responses were
reprocessed locally without additional provider calls. Replaying the same verification
on a disposable archive copy left the candidate count at two, preventing two repeats.

A finite local pilot was configured for three runs per day, with a cutoff on
24 November. It requires the local process and computer to remain running. Feedback
prompt analysis was not enabled. Raw responses, databases and credentials are excluded
from Git and CI.

API contracts were checked against the official OpenAI documentation:
[web search](https://developers.openai.com/api/docs/guides/tools-web-search),
[Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs),
[GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna), and
[GPT-6.1 Sol](https://developers.openai.com/api/docs/models/gpt-6.1-sol).
