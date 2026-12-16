# Discovery coverage tasks

## Search recovery, 16 December

- [x] Check that an unmatched new lead counts once and an unmatched draft stays outside the discovery queue. The original test reported two for one saved lead. Both cases now pass, along with 488 backend tests and 23 subtests.
- [x] Check pause, setup failure, explicit empty queues and restart with more than 60 leads. Inspect saved URLs and prompt size.
- [x] Check that an update with multiple sites can reach the first group while the oldest lead keeps its place. Check fingerprint alignment.
- [x] Simulate a source or identity collision alongside a valid draft. Check that the ambiguous item and its evidence remain, unchanged retries cool down and eligible siblings save once.
- [x] Rehearse the patch against the production revision after the service changes to the primary API key. Record live outcomes separately from isolated tests.

- [x] Replay a previously full queue offline. Verify grouped leads retain all
  unique links and each model request remains bounded.
- [x] Verify a saturated catch-up interval shrinks on retry without moving the checkpoint. Cover repeated caps, provider failure, successful resumption and unrelated runs.
- [x] Verify budget splitting, retained work and a successful group alongside a stalled group.
- [x] Simulate a provider credit block and recovery. Check safe reporting, retry behavior, saved leads, the schedule and subscriber gates.
- [x] Run isolated backend, frontend and database checks. Record any live checks separately.

On the original baseline b6711c9 with the recovery patch, 471 backend tests
and 23 subtests passed with SQLite, disposable PostgreSQL 17 and the opt-in
workbook. An integration rehearsal against 3d92a6e passed 487 backend tests,
23 subtests, 60 frontend tests, a production build and four hosting checks.
Local Docker was unavailable. A failed verification with 60 saved and three
new leads retained all 63 through restart. Discovery prompts included 60.
Nine collision tests covered retry behavior and deliberate duplicate suppression.

The live configuration change restarted the service on 3d92a6e. The primary
credential passed a small model request and the service reported a connected
database. In the first scheduled run after the switch, both searches on the
unpatched service completed (five and one lead mentions). Verification of five
leads timed out. No draft was added or refreshed and the full queue was unchanged.
An isolated replay on the patch used six synthetic additions and a forced
verification failure. All previous links and all six new links survived.
This tests retention only. Live discovery accuracy on the patch is unverified.

An isolated in-memory replay used the previous checkpoint and recent run
history. A simulated account block stopped after one submission and preserved
all 30 deferred entries. After simulated recovery, grouping reduced 30 entries
to 21 with all 77 distinct citations retained. The next interval advanced only
after both discovery passes completed. The five selected leads received groups
of two, two and one. The combined allowance was 10 + 10 + 16 + 16 + 8 actions.
No production deliveries or new web search requests were part of the replay.

- [ ] Verify a live search after API access is restored. Check the actual
  reporting period, citations, independently supported candidates, queued
  deliveries and cost before making claims about live coverage.

## Current local accuracy validation

- [x] Default new monitor configurations to 60 actions and verify saved budgets survive upgrades.
- [x] Run the default 60-action worker against a sealed reference for 1 December and audit its sources, drafts and usage.
- [x] Verify explicit timeout reporting and an accurate retained-discovery count after a failed verification request.

The initial 60-action setting sends 10, 10 and 40 actions to discovery, the gap pass
and verification. The upgrade test retains an existing 15-action configuration.
The isolated suite passed 407 backend tests with PostgreSQL 17 and the private workbook,
23 subtests, 53 frontend tests, the production build and four hosting checks. The local
Docker daemon was unavailable for the container smoke test.

After the live long-window verification timeout, the captured discovery outputs were
replayed offline with a simulated provider timeout. The completed audit counted all six
queued leads. The backend suite with PostgreSQL and the private workbook passed 408 tests.
The [December live comparison](local-benchmark.md#1-december-2026-60-action-default)
records the 1 December run, the multi-day reference check, and the 30 November diagnostic.
The remaining discovery and source-validation gaps are unresolved.

- [x] Verify live enrichment of one seeded link without prefilled facts or location data.

25 November local probe: the normal verifier received one supplied Equinor URL and
returned the summary, dates at the available precision, operator, impact, response and
source evidence. One attempt cited a page outside its trace. The second opened the
operator and regulator statements but a percent-encoded path colon failed the original
trace check. Replaying that real response through the corrected validator saved a pending
draft with two independent incident origins. A separate live location pass opened the
company contact page and returned its headquarters address, which the worker resolved
through Kartverket. The coordinates viewed in the local review form are marked as a
headquarters reference. The affected site and actor country remain unreported. The
captured verifier response also retains its initial unsuccessful coordinate search note.
No incidents were published or notifications queued. Discovery received a seeded link
for this probe, so this result measures enrichment and does not establish discovery recall.
The isolated suite passed 407 tests with PostgreSQL and the private workbook enabled.

- [x] Verify sourced incident points and headquarters references stay distinct through verification and review.
- [x] Verify the Equinor headquarters address point and render it on the isolated local map.

Equinor's official contact page and the Kartverket address record agree on Forusbeen
50, Stavanger. The local card and map show the address point as a headquarters
reference. The public incident notices leave the affected site and actor country
undisclosed. The NTB interview added clarification about disruption to internal IT
and applications. The browser confirmed the separate marker and its popup.
379 backend tests passed with PostgreSQL and the workbook enabled. The frontend
passed 53 tests, the build and four hosting checks. Recorded update replay passed.
This earlier local example used manually verified sources.

- [x] Verify that the card shows stored summaries and key facts and that review preserves a valid event day.
- [x] Verify the incident field research instructions and recoverable handling of empty summaries.
- [x] Prepare and inspect one local card populated from identified public sources.

The local browser showed the original fixture's saved summary and a manually researched
Equinor example with three cited pages, including the company's incident statement and
the Norwegian National Security Authority's notice. The example keeps detection and
containment dates in the narrative and retains month precision for the event date.
The backend passed 367 tests with PostgreSQL and the private workbook enabled. The
frontend passed 52 tests, the build, and four hosting checks. Recorded-response replay
passed the existing update linkage and source review checks. The revised research
instructions have yet to run against the live API. Docker was unavailable locally.

- [x] Match recorded real developments to seeded original incidents with changed headlines and partial dates.
- [x] Retain new independent sources when facts are unchanged, with safe pending-report refresh.
- [x] Preserve reviewed development history for subsequent searches and suppress tracking-only source additions.
- [x] Verify the full update transaction, retained old sources, repeat research and no duplicate public alert.
- [x] Record the limits of the replay/live evidence; leave main and production unchanged and the expired pilot paused.

24 November update verification: 352 backend tests passed (12 opt-in checks skipped),
51 frontend tests, four hosting checks and the production build passed. Recorded
Responses from the real Equinor and Khat Shekan searches now link to their two clearly
seeded original records in an isolated archive. A one-origin factual change was blocked;
a source-only addition kept published facts and original excerpts, recorded one revision
and rejected repeated acceptance. This replay used no new paid requests and establishes
linkage against prepared originals, not new live two-origin corroboration.

A separate synthetic local browser journey signed in, selected the suggested target,
left every factual field unselected, added one new citation and applied the update.
The saved record retained its identifier, title and summary, displayed both references,
and had exactly one revision and zero publication alerts. Its preview server was stopped
after verification; workers, OpenAI and Telegram were disabled throughout.

- [x] Implement automatic schedule-aware windows and safe discovery checkpoints.
- [x] Persist opened-resource/query history and stable same-lead reuse with update bypasses.
- [x] Raise the default action allowance to 30 and maximum to 60; simplify the settings view.
- [x] Verify migrations, repeat runs, failed passes, changed evidence and the local settings view.
- [x] Apply the new configuration only to the finite local pilot; retain the existing cutoff.

Incremental verification: 302 backend tests passed (12 opt-in checks skipped),
49 frontend tests, four hosting checks and the production frontend build passed.
The local browser displayed the automatic UTC range, eight-hour schedule, two-hour
overlap and saved 30-action allowance with no lookback control. The finite pilot
retains its original 24 November 15:32:41 UTC cutoff; main and production are unchanged.
Two paid probes returned three unconfirmed drafts; the second recorded no repeat page
opens but failed report-source validation. Their combined configured-rate estimate
was $0.991935. This exposed an immediate retry of a discarded row in a mixed batch.
The resulting 24-hour retry fix is covered by regression tests and an offline replay
of those recorded responses: the replayed second run completed with two discovery
requests and no repeated verification, retaining the deferred lead. This replay made
no new paid calls and is not another live accuracy measurement.
A final live continuation using that replay-upgraded history completed with two
discovery requests, one cached lead retained/skipped, one new page open and zero
observed repeat opens. No verification request was needed and no new draft was
created. Its configured-rate estimate was $0.301349; all three live probes totalled
$1.293284. This validates incremental reuse on that short interval, not worldwide
recall, held-out discovery accuracy, or a steady-state daily/monthly cost.

- [x] Add an exact Amsterdam-day comparison window without backdating quotas or run history.
- [x] Seal the independently researched control before worker execution; withhold its names and URLs.
- [x] Compare four fresh local runs using the same historical archive and fixed partial-day window.
- [x] Close the attacker-claim plus company-profile false corroboration case with typed source roles.
- [x] Run 228 backend checks locally; 12 opt-in checks remain skipped. No merge/deployment.
- [ ] Resolve the remaining offshore-supplier discovery miss and evaluate held-out dates before claiming readiness.

The local benchmark found 0/3 scored investigation leads with the original strategy,
1/3 after revised discovery at 15 actions, and 2/3 at 30 actions. None became a
source-supported incident. Four run estimates totalled $1.334700. The same-sample
tuning result is not a worldwide completeness or held-out recall measurement.
See [benchmark method](local-benchmark.md); private responses, gold and reports remain
under ignored data/. Earlier CI below predates these local validation changes.

## Earlier feature verification

- [x] Add and verify legacy coverage migration on disposable SQLite histories.
- [x] Implement bounded complementary discovery and actual query audit.
- [x] Verify empty-first rescue, deduplication, limits, failures and pause boundaries.
- [x] Implement and verify unresolved-draft followup without duplicate alerts or lost decisions.
- [x] Close confirmed-fact publication bypasses with regression tests.
- [x] Display UTC daily checks, pass detail and unresolved verification without completeness claims.
- [x] Run 198 backend tests, 46 frontend tests, four Sites checks and the production frontend build; inspect the local browser.
- [x] Record the bounded live result and its incomplete verification explicitly below.
- [x] Verify PostgreSQL and container CI and update the feature PR. Main remains frozen
  during the user-requested local validation; successful checks do not authorize merging.

CI on `bd10e81` passed all four jobs: 198 backend tests, eight PostgreSQL checks,
46 frontend tests, four Sites checks and production container readiness/authentication.
The local browser displayed actual query traces, replay markers, six deferred checks,
three unconfirmed drafts and no source-supported/publication claim. Private bot delivery
state recorded three sent review notifications. [CI run](https://github.com/MichelleCovali/mcad-bot/actions/runs/45216593507).

## Live verification

Two live discovery passes returned 20 query strings across multiple languages and seven
leads. The first five-report verification exhausted its 9,000 output tokens; it failed
closed and preserved the queue. Batches now reserve room for independent-source work
and proportionate output. A single paid verification retry reused the saved discovery
without new search calls, completed with three selected leads, and created one uncertain
draft. It has one qualified origin, remains unpublished, and reached the private test
review chat without an acceptance action. Six leads remain deferred. The retry is
explicitly marked as reused discovery and is not counted as a new completed sweep.

The failed live attempt estimated $0.509401; the additional verification estimated
$0.162300. The fourth UTC-day attempt was explicitly counted with a temporary test-only
four-run allowance, restored to three immediately afterward. The finite local pilot
continues at three per UTC day with the original cutoff. No Agents API was configured.

## Timely alerts during recovery

- [x] Verify first corroboration via follow-up and source refresh, opt-in and private routing, suppression on duplicate, conflict or publication, and link selection.
- [x] Verify current discovery alongside recovery, grounded priority, checkpoint safety, resource limits, deferred work and exact benchmarks with synthetic clients.
- [x] Run isolated backend and frontend verification. The local run passed 532 backend tests and 23 subtests with SQLite, disposable PostgreSQL 17 and the opt-in workbook. Eight SQLite datetime warnings remain. All 69 frontend tests, the production build and four hosting checks passed.
- [x] Verify the merged Git revision on Railway and one authorized test notification. Record the deployment evidence on the release PR without publishing recipient details. [PR #12](https://github.com/MichelleCovali/mcad-bot/pull/12) records the release of dfc81e0 and acceptance of a single private test.

A synthetic nine-day delay with 30 queued leads placed a new supported report
in the first verification group and created a single subscriber delivery. All
30 unresolved historical reports remained available. A failed historical pair
could not advance the checkpoint. A missing second origin, a contradictory
claim or missing evidence on an old queued message prevented subscriber alerts.
These checks do not measure live discovery recall or actual device delivery.

## Long-running verification and administrative progress

- [x] Check background reservation, stop controls, conflict and daily-limit handling with a fake provider. Verify the original synchronous route still passes.
- [x] Verify manual progress, status-only retries, synchronous compatibility and error handling in the UI.
- [x] Check group response limits, strict source validation and recovery of failed work using synthetic fixtures. Compare against production error metadata without submitting another request.
- [x] Simulate verification completing after the former cutoff, a paused worker, a stalled job and an expired or replaced manual reservation. Verify status reads cannot create paid requests and that the replacement owns the only live lease.

The isolated suite passed 546 backend tests and 23 subtests, including
disposable PostgreSQL and workbook checks. Eight SQLite datetime warnings
remain. All 74 frontend tests, the production build and four hosting checks
passed. In a local browser simulation, starting, reloading and refreshing
produced one simulated search submission and three subsequent status reads.
A simulated group still running after eight minutes completed at minute twelve
without a second submission.

The preceding production run completed three discovery passes but failed
verification. All 22 unresolved leads remained queued, including the five
selected for verification. The tests cover the observed failure modes. They
do not establish a live incident detection rate for the revised limits.
