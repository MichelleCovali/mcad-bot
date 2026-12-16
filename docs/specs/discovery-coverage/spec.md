# Discovery coverage and corroboration

Status: agreed implementation scope, 23 November 2026. The user requested finishing
the current Responses pipeline before testing Agents API, multiple independent sources
for confirmed news, open-web discovery without chosen sites, and checks for daily gaps.
The existing archive defines the scope: maritime cybersecurity and electronic navigation
interference, including affected vessels, ports, maritime organisations and offshore
systems. Ordinary fires, collisions and piracy without this component remain outside it.

## Behavior

Agreed extension, 23 November: raise the action allowance and make continuous collection
incremental. Replace the editable fixed lookback with an automatic window derived from
the latest fully completed discovery pair, the run schedule and an overlap for late
indexing. Failed, truncated and replayed discovery cannot advance this checkpoint.
Verification has a separate recoverable queue. Initial collection covers the current
UTC day and at least one scheduled interval; long downtime is caught up in bounded
windows without silently discarding the intervening period.

Maintain a persistent, bounded journal of actually opened public URLs and recent
queries. Supply it to both passes and verification so they can seek new pages and
missing independent origins rather than repeatedly opening an unchanged article.
Deterministically suppress repeated verification of the same grounded lead during its
cache lifetime; new evidence, material developments and reviewed prompt changes bypass
this cache. A publisher remains eligible for new articles. Built-in web-search tool
actions are controlled by the provider: the journal reduces duplication but cannot
guarantee that the provider never revisits a URL. Record observed repeat opens honestly.
No page content change may be inferred merely from a cache hit or a repeated URL.
If selected research yields no valid saved report, keep the lead queued with a 24-hour
retry cache. This applies to both an empty batch and omitted/ineligible rows in a mixed
batch. New evidence and material developments bypass the cache. Existing uncertain
saved drafts use their independent missing-evidence followup policy.
On upgrade, legacy failed fixed-lookback runs do not pin the first automatic window;
their deferred work survives separately. Failed automatic windows do retain their range.

Agreed 1 December: default new configurations to 60 web actions per run. Keep the
60-action ceiling and respect saved budgets in existing configurations. Verify the
new default through a fresh, unseeded local run and compare its output with a separately
researched time window. The expired pilot remains paused. The administration explains
the automatic window and shows reuse statistics without a manual lookback control.

- Perform a primary discovery and a complementary gap search, even if the primary
  search is empty. Use different maritime categories, regions and local-language
  queries, without a publisher whitelist. Search priorities supplement this scope.
- Share the existing per-run tool budget across both passes and verification. A budget
  too small for both passes is visibly partial. Activation, daily limits, pause checks,
  and a single run lease remain in force before every paid request.
- Combine and deduplicate source-grounded leads before verification. Expose candidate
  truncation and deferred checks. Keep a bounded, cooled-down followup of unresolved
  recent drafts, refreshing the original draft without duplicate notifications or
  overwriting an intervening human decision.
- Seek at least two independent reporting origins and open their evidence. Copies of
  the same statement count once. One-source leads remain unconfirmed. Publication and
  changes to published facts require independent-source confirmation; adding a citation
  alone must not imply newly confirmed facts.
- Classify source roles explicitly. Company profiles, background and relayed attacker
  claims do not count as corroboration of the cyber incident. Legacy unknown roles need
  web-curator review and cannot enable Telegram acceptance.
- Record actual windows, returned search queries, pass outcomes, unresolved verification
  and limitations. Daily reporting explicitly uses UTC, matching existing quotas.
  A completed search is an attempt, never a guarantee that every world event was found.
- Preserve accounts, review workflows, incident update matching, historical import,
  source provenance and opt-in Telegram behavior. Agents API is deferred.

## Verification

Agreed 7 December: prevent one slow verification request from stalling every lead.
Verify groups of at most two leads within the existing per-run action allowance.
Use bounded background Responses for long verification and record each group's
outcome, returned usage and evidence as it becomes available. Recover unfinished
leads from the durable queue, and distinguish partial verification from a completed
check. A pause must block new paid requests. Keep the existing independent-source,
review and Telegram gates. For discovery, consolidate rewritten headlines only
when evidence points to the same event, retain the original date and material
developments, and do not treat unrelated stories on a shared digest as one event.
Retain late and deferred reports across failures. Expand the bounded deferred queue
to 60 entries and process unattempted leads ahead of retrying leads. Validate these paths using
isolated replay and a separately researched public comparison before claiming
an improvement in live coverage.

Search recovery, 16 December. Distinguish an exhausted provider balance,
access restrictions, a temporary rate limit and timeouts from a search with no
matching events. Keep error text safe for administrators. Stop new submissions
for the current run after a confirmed account block. Preserve existing leads,
independent-source requirements, human review, quotas and the saved schedule.
Keep earlier paid attempts in the ledger. Do not silently substitute a different
billing account or move the discovery window past unsearched time.
Keep all unique, grounded links when grouping a lead. Limit the evidence sent
in a model request separately from the evidence kept for a later retry.
An interrupted run must retain selected and deferred leads, including items
beyond the model input limit. Missing queue data cannot clear prior work.
When identity or source collisions prevent a safe save, retain the evidence
and apply the existing retry cooldown. Intentional duplicates and reviewer
decisions remain protected. Give leads with corroboration opportunities a
chance in the first verification group while continuing to drain older work.
Count each unresolved lead once in the operator view. Evidence that could
not be associated with an input remains available without inflating the queue.

Agreed update reliability extension, 24 November: new reporting must be matched to
the same archived event despite a rewritten headline or incomplete model date fields,
using original source identity, affected entity and compatible event chronology.
Never force a match between separate attacks on one organisation; ambiguous matches
remain reviewable. Recognising an update without a concrete archive target is not a
successful linkage test.

New independent evidence for already known facts must not be discarded merely because
the development text is unchanged. Refresh an untouched pending report safely or create
a source-addition proposal for the original incident. Preserve prior evidence and
intervening human decisions. Additional corroboration is eligible before the normal
retry cooldown, while unchanged reposts are still suppressed. Updating the published
record remains an explicit reviewer action; factual updates retain the two-origin rule.

Reviewed updates append their development and reporting evidence to the original
incident's searchable history as well as its revision record. Keep existing sources,
curator fields and provenance. Tracking aliases of the same article are not genuinely
new sources. Repeat research and repeated acceptance cannot create duplicate records,
duplicate sources or a second publication alert.

Verification looks for the details needed to use an incident record: the affected
organisation or vessel, original event and disclosure dates, maritime relevance,
location, affected systems, incident method, impact and response. It uses the existing
search budget and retains source claims and uncertainty for review. A research draft
requires a nonblank summary. Conditional or undisclosed fields remain empty, including
unattributed actors and unverified locations. QA and reference numbers are curator data.
Retain a supported event day through web review, separately from first publication.
The public card displays the saved summary and available key facts. Legacy descriptions
remain available as a fallback.

When researching location, prefer the actual affected vessel, port, facility or area
established by incident reporting. For a corporate incident with an undisclosed site,
verification can propose a separately labelled headquarters reference with an opened
source identifying the headquarters and an opened source for the public address point.
These references establish map context. They supply neither incident-location evidence
nor an independent origin for the attack. A headquarters marker never supplies the
incident country or impact area. Preserve a known incident site during later rechecks.

If normal verification finds the incident facts but lacks a map point, use remaining
web actions for a focused location lookup for at most one report per run. Apply only
verified location fields and their references, preserving the incident assessment and
facts. An empty or failed location lookup leaves the verified report available for review.
If a public headquarters street address is found in opened official material without a
verified point, a supported national address register can resolve that exact street,
postcode and municipality. Keep the register link and company address as background
references. Start with the Norwegian address register and retain open-web research
for worldwide incident discovery.

Verify the complete research-to-review-to-history path with isolated fixtures and a
replay of recorded real model responses against clearly labelled seeded originals.
Distinguish seeded/replayed proof from a fresh live corroboration result. Keep the
expired local pilot paused; do not merge or deploy during this work.

Synthetic tests must demonstrate an empty first pass rescued by the second, grounding
and cross-pass deduplication, capped/deferred leads, shared budgets, failure and pause
boundaries, honest UTC reporting, retained usage on errors, followup identity and
concurrent reviewer protection, and minimum-source publication gates. Run existing
backend, PostgreSQL, frontend and container checks. Use only separate test credentials
for an explicitly bounded local live check; retain missing provider usage as unknown.

Repeated candidate saturation must not pin catch-up to the same full day forever. Retry a smaller continuous interval from the same checkpoint without skipping any time, adding runs or overriding the saved limits.

## Fresh reporting during recovery and first corroboration alerts

The requested client rollout calls for timely coverage even when an outage has
left older days unsearched. During substantial catch-up, check the most recent
scheduled interval with overlap alongside the historical discovery pair, within
the saved action and run limits. Keep the recent check distinct from evidence of
continuous coverage. Preserve exact benchmark bounds, grounded evidence, the
backlog and the two independent origin requirement. Give new reports a chance
to be verified before an old backlog consumes all available capacity.

An existing new-incident AI draft can first acquire independent confirmation on
a follow-up or a source refresh. Alert eligible subscribers once at that point,
when there is a checked pair of independent supporting origins. Send an incident
source link. Preserve opt-in, private review routing, duplicate suppression,
human publication, and the exclusion of conflicting reports, updates and imports.
No automatic reactivation or retrospective broadcast is authorized.

## Verification response limits and manual progress

Production verification showed a truncated two-report response and a long
manual search outliving its HTTP connection. The client rollout needs manual
searches to return a tracked run promptly and to display its progress without
starting a second search. Preserve the existing synchronous API for callers
that do not opt in. Keep authentication, daily and tool limits, the worker
lease, stop controls, strict source checks and review-only publication intact.
Do not reuse incomplete model text or grant credit for an unobserved citation.

A slow verification must continue beyond the old eight-minute cutoff when
there is time left in the run. Keep unfinished leads available for the next
attempt. A crashed worker must not block the manual search button once its
database lease expires. Never restart a paid search based on a status read.
