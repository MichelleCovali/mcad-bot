import assert from "node:assert/strict";
import test, { after, before } from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

let server;
let DailySearchCoverage;
let LatestRunNotice;
let RunSearchCoverage;
let AutomaticReportingWindow;
let monitorSettingsDraft;
let readMonitorProgress;
let SearchProgress;
let runPresentation;
let discoveryAvailability;
let DiscoveryStatus;
let UsagePanel;
let TelegramAccess;
let telegramEditorPreview;
let DeliveryHistory;
let NotificationRouting;
let TelegramOverview;
let TelegramViews;
let isTelegramUserId;

before(async () => {
  server = await createServer({
    configFile: false,
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: "custom",
    esbuild: { jsx: "automatic" },
    optimizeDeps: { noDiscovery: true, entries: [] },
  });
  ({ DailySearchCoverage, LatestRunNotice, RunSearchCoverage, AutomaticReportingWindow, monitorSettingsDraft, readMonitorProgress, SearchProgress, runPresentation, discoveryAvailability, DiscoveryStatus } = await server.ssrLoadModule(
    "/src/components/AIMonitorSettings.jsx",
  ));
  ({ UsagePanel } = await server.ssrLoadModule("/src/components/UsagePanel.jsx"));
  ({ TelegramAccess, telegramEditorPreview, DeliveryHistory, NotificationRouting, TelegramOverview, TelegramViews, isTelegramUserId } = await server.ssrLoadModule("/src/components/TelegramSettings.jsx"));
});

after(async () => { await server?.close(); });

function accessView(restricted, allowedUserIds, subscribedChatIds = ["101", "202", "-300"], review = {}) {
  return renderToStaticMarkup(createElement(TelegramAccess, {
    access: { restricted, allowedUserIds, subscribedChatIds, revision: 1 },
    activeSubscribers: subscribedChatIds.length,
    ...review,
  }));
}

test("only canonical personal Telegram IDs within the 52-bit range are accepted", () => {
  for (const id of ["1", "4503599627370495"]) assert.equal(isTelegramUserId(id), true);
  for (const id of ["0", "0123", "-300", "+123", "1.5", "1e2", "@example", "", " 12", 12, "4503599627370496"]) {
    assert.equal(isTelegramUserId(id), false);
  }
});

test("open mode keeps all opt-ins eligible even while preparing a list", () => {
  const html = accessView(false, ["101", "303"]);
  assert.match(html, /Open · 3 of 3 eligible/);
  assert.match(html, /Anyone can subscribe/);
  assert.match(html, /aria-label="Remove 101"/);
  assert.match(html, /Not subscribed/);
  assert.match(html, /aria-label="Add subscriber 202"/);
  assert.doesNotMatch(html, /Add subscriber (101|-300)/);
  assert.match(html, /<button[^>]*disabled="">Save access/);
  assert.match(html, /does not subscribe the user or grant review permissions/);
  assert.doesNotMatch(html, /Add editor/);
});

test("open subscriptions and private editorial rights have separate audiences", () => {
  const html = accessView(false, ["101", "303"], undefined, { reviewListedUsers: true, reviewConfigured: true });
  assert.match(html, /Open · 3 of 3 eligible for publication alerts/);
  assert.match(html, /1 active editor</);
  assert.match(html, /Unlisted subscribers receive only published incidents/);
  assert.match(html, /Editors can publish incidents/);
  assert.match(html, /accept or reject drafts even in open mode/);
  assert.match(html, /Removing an ID revokes review rights/);
  assert.match(html, /sends no past alerts/);
  assert.match(html, /\/subscribe/);
  assert.match(html, /aria-label="Add editor 202"/);
  assert.match(html, /aria-label="Remove editor 101"/);
  assert.doesNotMatch(html, /Add editor -300|grant review permissions|prepare a list/);
});

test("editor preview identifies new grants even for a user who has not subscribed yet", () => {
  const access = { allowedUserIds: ["101", "202"], subscribedChatIds: ["101", "202", "-300"] };
  const edit = telegramEditorPreview(access, ["202", "303"]);
  assert.equal(edit.active, 1);
  assert.deepEqual(edit.added, ["303"]);
  assert.deepEqual(edit.removed, ["101"]);
  assert.equal(telegramEditorPreview(access, ["101", "202"]).added.length, 0);
  assert.equal(telegramEditorPreview(access, ["101", "202", "-300"]).active, 2);
  assert.equal(telegramEditorPreview(access, []).active, 0);
});

test("restricted subscriptions and disabled polling keep editor status explicit", () => {
  const enabled = { reviewListedUsers: true, reviewConfigured: true };
  const restricted = accessView(true, ["101", "202"], undefined, enabled);
  assert.match(restricted, /Restricted · 2 of 3 eligible for publication alerts/);
  assert.match(restricted, /2 active editors/);
  assert.match(restricted, /Groups and channels are excluded/);
  assert.doesNotMatch(restricted, /Anyone can subscribe/);
  const empty = accessView(false, [], undefined, enabled);
  assert.match(empty, /0 active editors/);
  assert.match(empty, /Open · 3 of 3 eligible/);
  const unavailable = accessView(false, ["101"], undefined, { ...enabled, reviewConfigured: false });
  assert.match(unavailable, /Telegram review unavailable/);
  assert.doesNotMatch(unavailable, /1 active editor/);
});

test("restricted access counts only subscribed personal IDs and warns about zero recipients", () => {
  const restricted = accessView(true, ["101", "303"]);
  assert.match(restricted, /Restricted · 1 of 3 eligible/);
  assert.match(restricted, /Groups and channels are excluded/);
  assert.match(restricted, /\/id/);
  assert.match(restricted, /\/subscribe/);
  assert.match(restricted, /\/unsubscribe/);
  for (const list of [[], ["303"]]) {
    const empty = accessView(true, list);
    assert.match(empty, /Restricted · 0 of 3 eligible/);
    assert.match(empty, /No current subscribers will receive alerts/);
  }
});

test("a full allow list still permits removals and blocks adding other subscribers", () => {
  const html = accessView(true, Array.from({ length: 500 }, (_, i) => String(i + 1)), ["501"]);
  assert.match(html, /The list is full/);
  assert.match(html, /aria-label="Remove 500"/);
  assert.match(html, /disabled="" aria-label="Add subscriber 501"/);
});

function noticeFor(...runs) {
  return renderToStaticMarkup(createElement(LatestRunNotice, { status: { effectiveEnabled: true, runs } }));
}

test("progress resumes from status on reload and follows the same run through a transient error", async t => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const active = { id: "manual", status: "running" };
  const done = { ...active, status: "completed", candidatesCreated: 2 };
  const other = { id: "earlier", status: "completed" };
  const results = [{ runs: [active, other] }, new Error("Offline"), { runs: [other] }, { runs: [done, other] }];
  let reads = 0;
  const client = { aiStatus: async () => {
    const result = results[reads++];
    if (result instanceof Error) throw result;
    return result;
  } };
  let current;
  function watch(request) {
    readMonitorProgress(client, request, update => {
      current = update;
      if (update.next) watch(update.next);
    });
  }
  async function tick(milliseconds) {
    t.mock.timers.tick(milliseconds);
    await new Promise(resolve => setImmediate(resolve));
  }
  watch({});
  await tick(0);
  assert.equal(current.next.runId, "manual");
  await tick(11999);
  assert.equal(reads, 1);
  await tick(1);
  assert.equal(current.failure.message, "Offline");
  assert.equal(current.next.runId, "manual");
  await tick(12000);
  assert.equal(current.finished, null);
  assert.equal(current.next.runId, "manual");
  await tick(12000);
  assert.equal(current.finished, done);
  assert.equal(current.next, null);
  await tick(12000);
  assert.equal(reads, 4);
});

test("lost acknowledgements reconcile through status, and old tabs release missing runs without assuming success", async t => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  let current;
  const updates = [new Error("Unavailable"), { runs: [{ id: "submitted", status: "running" }] }, { runs: [] }, { runs: [] }];
  const client = { aiStatus: async () => {
    const data = updates.shift();
    if (data instanceof Error) throw data;
    return data;
  } };
  async function check(request) {
    readMonitorProgress(client, request, update => { current = update; });
    t.mock.timers.tick(12000);
    await new Promise(resolve => setImmediate(resolve));
  }
  await check({ recover: true });
  assert.equal(current.next.wait, true);
  await check(current.next);
  assert.equal(current.next.runId, "submitted");
  await check(current.next);
  assert.equal(current.next.runId, "submitted");
  await check(current.next);
  assert.equal(current.expired, true);
  assert.equal(current.next, null);
  assert.equal(current.finished, null);
});

test("refresh cancels a pending check and unmount ignores late progress", async t => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  let signal, reply;
  const client = { aiStatus: options => {
    assert.equal(signal, undefined);
    signal = options.signal;
    return new Promise(resolve => { reply = resolve; });
  } };
  const updates = [];
  const cancel = readMonitorProgress(client, { runId: "run", wait: true }, progress => updates.push(progress));
  cancel();
  t.mock.timers.tick(12000);
  assert.equal(signal, undefined);
  const unmount = readMonitorProgress(client, { runId: "run" }, progress => updates.push(progress));
  t.mock.timers.tick(0);
  assert.equal(signal.aborted, false);
  unmount();
  assert.equal(signal.aborted, true);
  reply({ runs: [{ id: "run", status: "failed" }] });
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(updates, []);
});

test("progress shows the latest stage and leaves pausing available", () => {
  for (const [coverage, expected] of [
    [{}, "Search in progress"],
    [{ passes: [{ name: "primary", status: "running" }] }, "Primary search"],
    [{ recentPass: { status: "running" } }, "Checking recent reports"],
    [{ verification: { status: "running" } }, "Verifying sources"],
  ]) {
    const html = renderToStaticMarkup(createElement(SearchProgress, { run: { coverage } }));
    assert.ok(html.includes(expected));
    assert.match(html, /pause the monitor/);
  }
});

test("the latest failed search shows its safe provider message even with scheduling enabled", () => {
  const html = noticeFor({
    status: "failed", error: "Generic failure",
    coverage: { providerError: "credit_balance_exhausted", providerMessage: "OpenAI credits are exhausted. Check billing." },
  });
  assert.match(html, /role="alert"/);
  assert.match(html, /The latest search failed\. OpenAI credits are exhausted\. Check billing\./);
  assert.doesNotMatch(html, /Generic failure|credit_balance_exhausted/);
});

test("legacy failures and interruptions retain their recorded reason without guessing a billing problem", () => {
  const prior = { status: "failed", coverage: { providerMessage: "Check billing." } };
  const legacy = noticeFor({ status: "failed", error: "The AI research run failed validation." }, prior);
  assert.match(legacy, /The latest search failed\. The AI research run failed validation\./);
  assert.doesNotMatch(legacy, /billing|OpenAI|credits/i);
  assert.match(noticeFor({ status: "interrupted" }), /The latest search was interrupted/);
});

test("no alert appears for missing history, a running search or a successful retry", () => {
  const prior = { status: "failed", error: "The request timed out." };
  assert.equal(noticeFor(), "");
  assert.equal(noticeFor({ status: "running" }, prior), "");
  assert.equal(noticeFor({ status: "completed", candidatesCreated: 0 }, prior), "");
});

test("a completed run distinguishes a failed discovery pass from a failed location lookup", () => {
  const coverage = { providerError: "timeout", providerMessage: "The OpenAI request timed out." };
  const discovery = noticeFor({ status: "completed", coverage: {
    ...coverage, passes: [{ status: "completed" }, { status: "failed" }], verification: { status: "not_needed" },
  } });
  assert.match(discovery, /A discovery pass failed during the latest search\. The OpenAI request timed out\./);
  assert.doesNotMatch(discovery, /search failed|location lookup/);
  const location = noticeFor({ status: "completed", coverage: {
    ...coverage, verification: { status: "completed", locationLookup: "failed" },
  } });
  assert.match(location, /location lookup failed\. The OpenAI request timed out\./);
  assert.doesNotMatch(location, /search failed|discovery pass|partial verification/);
});

test("provider-blocked discovery and verification are visible and distinct from a spent tool allowance", () => {
  const html = renderToStaticMarkup(createElement(RunSearchCoverage, { coverage: {
    passes: [{ name: "primary", status: "failed" }, { name: "gap_check", status: "skipped_provider" }],
    verification: { status: "skipped_provider" },
  } }));
  assert.match(html, /Follow-up search for omissions: Skipped because OpenAI blocked requests/);
  assert.match(html, /source verification: Skipped because OpenAI blocked requests/);
  assert.doesNotMatch(html, /tool budget|No candidates required verification/);
});

test("daily search checks keep unfinished and unaudited work visible without claiming complete incident coverage", () => {
  const html = renderToStaticMarkup(createElement(DailySearchCoverage, {
    coverage: {
      dateUTC: "2026-11-23", sweepRunsCompleted: 0, runsIncomplete: 1,
      runsWithoutAudit: 2, pendingVerification: 3, confirmedReports: 0,
      queries: [], latestCheckedAt: null, completenessGuaranteed: false,
    },
  }));
  assert.match(html, /Daily search checks \(UTC\).*2026-11-23/);
  assert.match(html, /Incomplete attempts/);
  assert.match(html, /Drafts awaiting source checks/);
  assert.match(html, /2 attempts have no search-check record and are excluded/);
  assert.match(html, /cannot guarantee that every maritime cyber incident has been found/);
  assert.match(html, /at least two independent sources/);
  assert.match(html, /Copied reports count as one/);
  assert.match(html, /No individual search queries were recorded/);
});

test("a skipped omission pass stays visibly incomplete and retains verification gaps", () => {
  const html = renderToStaticMarkup(createElement(RunSearchCoverage, {
    coverage: {
      windowStart: "2026-11-23T00:00:00Z", windowEnd: "2026-11-23T16:00:00Z",
      passes: [
        { name: "primary", status: "completed", leadsFound: 4, sourceCount: 8,
          queries: ["port ransomware November 23 2026"] },
        { name: "gap_check", status: "skipped_budget", leadsFound: 0, sourceCount: 0, queries: [] },
      ],
      verification: { status: "pending", leadsSelected: 1, leadsDeferred: 3, recheckedReports: 0, updatedReports: 0 },
      limitations: ["Three leads await a future source check."],
    },
  }));
  assert.match(html, /1 of 2 discovery passes completed/);
  assert.match(html, /Follow-up search for omissions: Not performed: tool budget/);
  assert.match(html, /3 deferred/);
  assert.match(html, /Three leads await a future source check/);
  assert.match(html, /port ransomware November 23 2026/);
  assert.doesNotMatch(html, /2 of 2 discovery passes completed/);
});

test("completed searches expose their queries while preserving the shared allowance and coverage limitation", () => {
  const html = renderToStaticMarkup(createElement(RunSearchCoverage, {
    coverage: {
      passes: [
        { name: "primary", status: "completed", leadsFound: 0, sourceCount: 5, queries: ["maritime cyber incident"] },
        { name: "gap_check", status: "completed", leadsFound: 0, sourceCount: 6, queries: ["interferencia GPS buques"] },
      ],
      verification: { status: "not_needed", leadsSelected: 0, leadsDeferred: 0, recheckedReports: 0, updatedReports: 0 },
    },
  }));
  assert.match(html, /2 of 2 discovery passes completed/);
  assert.match(html, /No candidates required verification/);
  assert.doesNotMatch(html, /Verification groups/);
  assert.match(html, /interferencia GPS buques/);
  assert.match(html, /share the run’s tool allowance/);
  assert.match(html, /do not establish complete coverage of the open web/);
  assert.doesNotMatch(html, /Recent reports|Historical reporting window/);
});

test("recent results during recovery show their own UTC interval without completing the historical sweep", () => {
  const recentPass = {
    name: "recent", status: "completed", candidateLimitReached: true,
    windowStart: "2026-12-15T23:00:00Z", windowEnd: "2026-12-16T09:00:00Z",
    queries: ["current port advisories"], leadsFound: 3, sourceCount: 6, maxToolCalls: 7,
  };
  const coverage = {
    windowStart: "2026-12-07T03:00:00Z", windowEnd: "2026-12-08T05:00:00Z",
    passes: [{ name: "primary", status: "completed" }, { name: "gap_check", status: "failed" }],
    recentPass, verification: { status: "partial" },
  };
  const html = renderToStaticMarkup(createElement(RunSearchCoverage, { coverage }));
  const utc = value => new Date(value).toLocaleString(undefined, { timeZone: "UTC" }) + " UTC";
  assert.match(html, /1 of 2 discovery passes completed · recent reports: Completed · source verification: Partial results saved/);
  assert.ok(html.includes(`Historical reporting window: ${utc(coverage.windowStart)} – ${utc(coverage.windowEnd)}`));
  const section = html.split('<section aria-label="Recent reports">')[1].split("</section>")[0];
  assert.ok(section.includes(`${utc(recentPass.windowStart)} – ${utc(recentPass.windowEnd)}`));
  assert.match(section, /up to 7 web actions/);
  assert.match(section, /3 leads returned · 6 source URLs recorded/);
  assert.match(section, /current port advisories/);
  assert.match(section, /reached its lead limit/);
  assert.match(section, /Only the two historical passes can advance the discovery checkpoint/);
});

test("a failed recent search stays distinct from a completed historical pair and an empty result", () => {
  const coverage = {
    passes: [{ name: "primary", status: "completed" }, { name: "gap_check", status: "completed" }],
    recentPass: { name: "recent", status: "failed", queries: ["new advisories"], leadsFound: 0, sourceCount: 0 },
    verification: { status: "completed" },
  };
  const html = renderToStaticMarkup(createElement(RunSearchCoverage, { coverage }));
  assert.match(html, /2 of 2 discovery passes completed · recent reports: Failed/);
  assert.match(html, /new advisories/);
  assert.doesNotMatch(html, /0 leads returned/);
  assert.match(noticeFor({ status: "completed", coverage }), /The check for recent reports failed/);
  coverage.recentPass.status = "skipped_provider";
  assert.match(noticeFor({ status: "completed", coverage }), /OpenAI blocked the check for recent reports/);
});

test("partial verification shows group outcomes without reporting failure for the entire search", () => {
  const coverage = {
    passes: [], providerError: "timeout", providerMessage: "Source checks timed out.",
    verification: {
      status: "partial", leadsSelected: 3, leadsDeferred: 1, recheckedReports: 0, updatedReports: 0,
      batches: [
        { leadsSelected: 2, maxToolCalls: 9, status: "completed" },
        { leadsSelected: 1, maxToolCalls: 5, status: "failed", error: "Timeout for response resp_group_test" },
      ],
    },
  };
  const notice = noticeFor({ status: "completed", coverage });
  assert.match(notice, /partial verification\. Source checks timed out\./);
  assert.doesNotMatch(notice, /search failed|resp_group_test/);
  const html = renderToStaticMarkup(createElement(RunSearchCoverage, { coverage }));
  assert.match(html, /source verification: Partial results saved/);
  assert.match(html, /Verification groups/);
  assert.match(html, /1 of 2 groups completed · 1 failed/);
  assert.match(html, /Completed<\/strong> · 2 leads selected · up to 9 web actions/);
  assert.match(html, /Failed<\/strong> · 1 lead selected · up to 5 web actions/);
  assert.doesNotMatch(html, /resp_group_test/);
});

test("legacy runs and absent coverage counts are unknown rather than successful zero-incident checks", () => {
  const legacy = renderToStaticMarkup(createElement(RunSearchCoverage));
  const emptyLegacy = renderToStaticMarkup(createElement(RunSearchCoverage, { coverage: {} }));
  const missing = renderToStaticMarkup(createElement(DailySearchCoverage));
  const partial = renderToStaticMarkup(createElement(DailySearchCoverage, { coverage: {} }));
  assert.match(legacy, /This run has no search-check record/);
  assert.match(emptyLegacy, /This run has no search-check record/);
  assert.match(missing, /unavailable for earlier runs/);
  assert.match(partial, /<strong>—<\/strong>/);
  assert.doesNotMatch(partial, /<strong>0<\/strong>/);
});

test("saved monitor drafts omit obsolete lookback settings and preserve explicit action allowances", () => {
  const draft = monitorSettingsDraft({ enabled: false, runsPerDay: 6, lookbackHours: 48,
    maxCandidates: 5, maxToolCalls: 60, scopeFocus: "Offshore infrastructure", dailyWarningUsd: 2,
    costRates: { webCalls: 10 } });
  assert.equal(draft.lookbackHours, undefined);
  assert.equal(draft.maxToolCalls, 60);
  assert.equal(draft.enabled, false);
  assert.equal(draft.runsPerDay, 6);
  assert.equal(draft.scopeFocus, "Offshore infrastructure");
  assert.deepEqual(draft.costRates, { webCalls: 10 });
});

test("automatic collection explains safe checkpoints, schedule overlap and eligibility of updates", () => {
  const html = renderToStaticMarkup(createElement(AutomaticReportingWindow, {
    window: { mode: "catchup", windowStart: "2026-11-22T10:00:00Z", windowEnd: "2026-11-23T12:00:00Z",
      checkpointAt: "2026-11-22T12:00:00Z", intervalHours: 8, overlapHours: 2 },
  }));
  assert.match(html, /Automatic reporting window/);
  assert.match(html, /Catching up after a gap/);
  assert.match(html, /every 8 hours · 2 hours of overlap/);
  assert.match(html, /failed or incomplete searches do not move the checkpoint forward/);
  assert.match(html, /New articles and material updates remain eligible/);
  assert.doesNotMatch(html, /Look back/);
  const missing = renderToStaticMarkup(createElement(AutomaticReportingWindow));
  assert.match(missing, /calculated automatically/);
  assert.doesNotMatch(missing, /Initial collection/);
});

test("research reuse distinguishes skipped verification from observed provider reopens", () => {
  const html = renderToStaticMarkup(createElement(RunSearchCoverage, {
    coverage: { passes: [], resourceReuse: { skippedLeads: 3, knownResources: 12, knownQueries: 8,
      openedResources: 5, repeatedResourceOpens: 2 } },
  }));
  assert.match(html, /3 repeated leads skipped before verification/);
  assert.match(html, /12 previously checked pages and 8 earlier queries/);
  assert.match(html, /5 page opens recorded · 2 repeat page opens observed/);
  assert.match(html, /Search tools may revisit a page/);
  const missing = renderToStaticMarkup(createElement(RunSearchCoverage, {
    coverage: { passes: [], resourceReuse: {} },
  }));
  assert.doesNotMatch(missing, /0 repeat page opens observed/);
  assert.match(missing, /— repeat page opens observed/);
});

test("discovery usage charts priced runs and keeps missing estimates unmarked", () => {
  const html = renderToStaticMarkup(createElement(UsagePanel, {
    runsPerDay: 3,
    dailyWarningUsd: 1,
    usageToday: { runs: 1, estimatedUsd: 0.04, unpricedRuns: 1, warning: false },
    runs: [
      { id: "new", status: "completed", startedAt: "2026-12-16T08:00:00Z", candidatesCreated: 2,
        skippedLeads: 1, webSearchCalls: 4, billableSearchCalls: null, inputTokens: 100, outputTokens: 40,
        estimatedUsd: null, knownEstimatedUsd: null },
      { id: "old", status: "failed", startedAt: "2026-12-16T04:00:00Z", candidatesCreated: 1,
        skippedLeads: 0, webSearchCalls: 3, billableSearchCalls: 2, inputTokens: 200, outputTokens: 80,
        estimatedUsd: 0.04, knownEstimatedUsd: 0.04 },
    ],
  }));
  assert.match(html, /1 \/ 3/);
  assert.match(html, /2 remaining today/);
  assert.match(html, /\$0\.04 of \$1\.00 daily warning/);
  assert.match(html, /1 run has no estimate and is excluded from the total/);
  assert.match(html, /No estimate/);
  assert.match(html, /Unavailable/);
  assert.match(html, /class="is-estimate"/);
  assert.match(html, /class="is-missing"/);
  const empty = renderToStaticMarkup(createElement(UsagePanel, {
    runsPerDay: 3, dailyWarningUsd: 0, usageToday: { runs: 0, estimatedUsd: null }, runs: [],
  }));
  assert.match(empty, /No search runs yet/);
  assert.match(empty, /Estimated spend for recent discovery runs/);
  assert.match(empty, /Daily warning is off/);
  const graph = renderToStaticMarkup(createElement(UsagePanel, {
    summary: true,
    dailyWarningUsd: 1,
    runs: [
      { id: "old", status: "completed", startedAt: "2026-12-16T04:00:00Z", estimatedUsd: 0.04, knownEstimatedUsd: 0.04 },
    ],
  }));
  assert.match(graph, /Estimated spend for recent runs/);
  assert.doesNotMatch(graph, /Billable searches/);
  assert.doesNotMatch(graph, /Runs today/);
});

test("Telegram history reports recorded outcomes independently of manual tests", () => {
  const view = (lastSentAt) => renderToStaticMarkup(createElement(DeliveryHistory, {
    history: { sent: lastSentAt ? 7 : 0, retry: 1, failed: 2, lastSentAt },
  }));
  assert.match(view(null), /No recorded successful alerts/);
  const html = view("2026-01-02T03:04:05Z");
  assert.match(html, /Last accepted by Telegram/);
  assert.match(html, /<dd>7<.dd>/);
  assert.match(html, /excluding tests/);
});

test("finished discovery distinguishes incomplete, unaudited and reused results", () => {
  const passes = [{ name: "primary", status: "completed" }, { name: "gap_check", status: "completed" }];
  const coverage = { passes, verification: { status: "completed" } };
  const label = audit => runPresentation({ status: "completed", coverage: audit }).label;
  assert.equal(label(coverage), "Checks completed");
  assert.equal(label(undefined), "Finished · checks not recorded");
  assert.equal(label({ ...coverage, verification: { status: "partial" } }), "Finished with gaps");
  assert.equal(label({ ...coverage, verification: { status: "completed", leadsDeferred: 2 } }), "Finished with gaps");
  assert.equal(label({ ...coverage, recentPass: { status: "failed" } }), "Finished with gaps");
  assert.equal(label({ ...coverage, passes: [{ name: "primary", status: "completed" }, { name: "gap_check", status: "skipped_provider" }] }), "Finished with gaps");
  assert.equal(label({ ...coverage, limitations: ["More reports may exist"] }), "Finished with gaps");
  assert.equal(label({ ...coverage, passes: passes.map(pass => ({ ...pass, status: "reused" })) }), "Finished · reused discovery");
});

test("discovery summary explains gates, quotas and read-only refresh", () => {
  const status = { serverEnabled: true, keyConfigured: true, effectiveEnabled: true, runsPerDay: 3, usageToday: { runs: 1 } };
  assert.equal(discoveryAvailability(status).label, "Enabled");
  assert.equal(discoveryAvailability({ ...status, serverEnabled: false }).label, "Blocked on server");
  assert.equal(discoveryAvailability({ ...status, keyConfigured: false }).label, "API key missing");
  assert.equal(discoveryAvailability({ ...status, effectiveEnabled: false }).label, "Paused");
  assert.equal(discoveryAvailability(status, true).label, "Search in progress");
  const quota = { ...status, usageToday: { runs: 3 } };
  assert.equal(discoveryAvailability(quota).label, "Daily allowance reached");
  const html = renderToStaticMarkup(createElement(DiscoveryStatus, { status: quota }));
  assert.match(html, /disabled="">Run AI search now/);
  assert.match(html, /Refresh status/);
  assert.match(html, /can incur API charges/);
  assert.match(html, /no automatic publication/);
  const reading = renderToStaticMarkup(createElement(DiscoveryStatus, { status, reading: true }));
  assert.match(reading, /disabled="">Run AI search now/);
});

test("Telegram routing explains configured audiences without claiming delivery", () => {
  const view = status => renderToStaticMarkup(createElement(NotificationRouting, {status}));
  const listed = view({messageFormat: "rich", reviewConfigured: true, reviewListedUsers: true, testChatConfigured: true, deliveryEnabled: true});
  assert.match(listed, /Incident details/);
  assert.match(listed, /Listed editors/);
  assert.match(listed, /Listed, subscribed editors receive private review cards/);
  assert.doesNotMatch(listed, /early alerts/);
  const legacy = view({messageFormat: "link", reviewConfigured: false, testChatConfigured: false, deliveryEnabled: false});
  assert.match(legacy, /Source link/);
  assert.match(legacy, /early alerts/);
  assert.match(view({reviewConfigured: true}), /Private review chat/);
  assert.match(view({}), /Not reported/);
});


test("Telegram overview makes the test explicit, not a broadcast or proof of receipt", () => {
  const status = { configured: true, pollingEnabled: false, deliveryEnabled: false, testChatConfigured: true,
    activeSubscribers: 3, access: { eligibleSubscribers: 2 }, pendingDeliveries: 0 };
  const view = (options = {}) => renderToStaticMarkup(createElement(TelegramOverview, { status, ...options }));
  const configured = view();
  assert.match(configured, /Token configured/);
  assert.doesNotMatch(configured, /Identity verified/);
  assert.match(configured, /Check bot/);
  assert.match(configured, /Send test message/);
  assert.match(configured, /not a subscriber broadcast/);
  assert.match(configured, /Automatic delivery is disabled/);
  assert.match(configured, /Eligible subscribers<\/dt><dd>2/);
  assert.match(configured, /Pending alerts<\/dt><dd>0/);
  assert.match(view({sent: true}), /Telegram accepted the test message. Check the configured test chat to confirm receipt/);
  const blocked = view({bot: {username: "test_bot", webhookConfigured: true, pendingUpdates: 2}});
  assert.match(blocked, /Blocked by webhook/);
  assert.match(blocked, /Identity verified/);
  assert.match(blocked, /@test_bot/);
  const missing = view({status: { configured: false, testChatConfigured: false }});
  assert.match(missing, /TELEGRAM_BOT_TOKEN/);
  assert.match(missing, /TELEGRAM_CHAT_ID/);
  assert.match(missing, /disabled="">Check bot/);
  assert.match(missing, /disabled="">Send test message/);
  assert.match(missing, /Pending alerts<\/dt><dd>Not reported/);
  const busy = view({busy: "test"});
  assert.match(busy, /disabled="">Check bot/);
  assert.match(busy, /disabled="">Sending test/);
  assert.match(view({checkError: "Check failed", testError: "Test failed"}), /Check failed.*Test failed/);
});

test("Telegram views are named, keep both panels mounted and do not show the removed inbox", () => {
  const view = selected => renderToStaticMarkup(createElement(TelegramViews, { view: selected,
    overview: createElement("p", null, "Overview contents"), access: createElement("p", null, "Access draft contents") }));
  const overview = view("overview");
  assert.match(overview, /aria-pressed="true" aria-controls="telegram-overview"/);
  assert.match(overview, /id="telegram-users" hidden=""/);
  assert.match(overview, /Access draft contents/);
  const access = view("access");
  assert.match(access, /aria-pressed="true" aria-controls="telegram-users"/);
  assert.match(access, /id="telegram-overview" hidden=""/);
  assert.match(access, /Overview contents/);
  assert.doesNotMatch(access, /Missed event links/);
  const policy = accessView(false, ["101"]);
  assert.match(policy, /All subscribers/);
  assert.match(policy, /Listed users only/);
  assert.match(policy, /type="radio" name="telegram-access-mode" checked=""/);
  assert.match(policy, /Unsaved changes|Saved settings/);
});
