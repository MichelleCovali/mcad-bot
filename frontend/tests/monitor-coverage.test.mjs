import assert from "node:assert/strict";
import test, { after, before } from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

let server;
let DailySearchCoverage;
let RunSearchCoverage;
let AutomaticReportingWindow;
let MonitorUsageHistory;
let MonitorRunSpend;
let monitorSettingsDraft;
let runPresentation;
let DiscoverySummary;
let TelegramConnectionDetails;

before(async () => {
  server = await createServer({
    configFile: false,
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: "custom",
    esbuild: { jsx: "automatic" },
    optimizeDeps: { noDiscovery: true, entries: [] },
  });
  ({ DailySearchCoverage, RunSearchCoverage, AutomaticReportingWindow, MonitorUsageHistory, MonitorRunSpend, monitorSettingsDraft, runPresentation, DiscoverySummary } = await server.ssrLoadModule(
    "/src/components/AIMonitorSettings.jsx",
  ));
  ({ TelegramConnectionDetails } = await server.ssrLoadModule("/src/components/TelegramSettings.jsx"));
});

after(async () => { await server?.close(); });

const usageDay = (dateUTC, usage = {}) => ({
  dateUTC, runs: 0, failedRuns: 0, unpricedRuns: 0, knownEstimatedUsd: null,
  inputTokens: 0, outputTokens: 0, candidatesCreated: 0, billableSearchCalls: null, ...usage,
});

test("usage history defaults to seven UTC days and includes priced stages of incomplete runs", () => {
  const html = renderToStaticMarkup(createElement(MonitorUsageHistory, {
    history: { timezone: "UTC", windowDays: 30, days: [
      usageDay("2026-11-29", { runs: 1, knownEstimatedUsd: 99 }),
      usageDay("2026-11-30"),
      usageDay("2026-12-01"),
      usageDay("2026-12-02"),
      usageDay("2026-12-03"),
      usageDay("2026-12-04", { runs: 1, failedRuns: 1, unpricedRuns: 1 }),
      usageDay("2026-12-05", { runs: 1, knownEstimatedUsd: 0, billableSearchCalls: 0 }),
      usageDay("2026-12-06", { runs: 2, failedRuns: 1, unpricedRuns: 1, knownEstimatedUsd: 1.234567,
        inputTokens: 1700, outputTokens: 200, candidatesCreated: 3, billableSearchCalls: 6 }),
    ] },
  }));
  assert.match(html, /<option value="7" selected="">Last 7 days<\/option>/);
  assert.match(html, /<option value="30">Last 30 days<\/option>/);
  assert.match(html, /Recorded API spend<\/p><strong>\$1\.234567<\/strong>/);
  assert.match(html, /Runs<\/p><strong>4<\/strong>/);
  assert.match(html, /Failed runs<\/p><strong>2<\/strong>/);
  assert.match(html, /Drafts added<\/p><strong>3<\/strong>/);
  assert.match(html, /2 runs have incomplete or unavailable cost estimates/);
  assert.match(html, /Date \(UTC\)/);
  assert.match(html, /2026-12-06<\/time><\/th><td>\$1\.234567<small>Partial<\/small><\/td>/);
  assert.match(html, /2026-12-05<\/time><\/th><td>\$0\.00<\/td>/);
  assert.match(html, /2026-12-04<\/time><\/th><td>Unavailable<\/td>/);
  assert.match(html, /<td>1,700<\/td><td>200<\/td><td>6<\/td><td>3<\/td>/);
  assert.doesNotMatch(html, /2026-11-29|\$99/);
});

test("empty and older monitor usage cannot appear as zero-dollar estimates", () => {
  const unavailable = renderToStaticMarkup(createElement(MonitorUsageHistory));
  assert.match(unavailable, /Usage history is unavailable/);
  const empty = renderToStaticMarkup(createElement(MonitorUsageHistory, {
    history: { days: [usageDay("2026-12-06")] },
  }));
  assert.match(empty, /No runs were recorded in this period/);
  assert.match(empty, /Recorded API spend<\/p><strong>—<\/strong>/);
  assert.doesNotMatch(empty, /\$0\.00/);
});

test("recent runs distinguish partial, unavailable, and zero-cost estimates", () => {
  const render = (entry) => renderToStaticMarkup(createElement(MonitorRunSpend, { entry }));
  assert.equal(render({ status: "failed", knownEstimatedUsd: 0.294 }), "<span>$0.294 recorded (partial estimate)</span>");
  assert.equal(render({ status: "interrupted", knownEstimatedUsd: 1, estimatedUsd: 1 }), "<span>$1.00 recorded (partial estimate)</span>");
  assert.equal(render({ status: "completed", knownEstimatedUsd: 0, estimatedUsd: 0 }), "<span>$0.00</span>");
  assert.equal(render({ status: "completed", knownEstimatedUsd: null }), "<span>Estimate unavailable</span>");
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
});

test("partial verification exposes completed and failed groups while keeping provider errors out of the group list", () => {
  const html = renderToStaticMarkup(createElement(RunSearchCoverage, {
    coverage: { passes: [], verification: {
      status: "partial", leadsSelected: 3, leadsDeferred: 1, recheckedReports: 0, updatedReports: 0,
      batches: [
        { leadsSelected: 2, maxToolCalls: 9, status: "completed" },
        { leadsSelected: 1, maxToolCalls: 5, status: "failed", error: "Timeout for response resp_group_test" },
      ],
    } },
  }));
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


test("search summaries distinguish partial, legacy and fully recorded runs", () => {
  const passes = [{ name: "primary", status: "completed" }, { name: "gap_check", status: "completed" }];
  const completed = { status: "completed", coverage: { passes, verification: { status: "completed" } } };
  assert.equal(runPresentation(completed).label, "Completed");
  assert.equal(runPresentation({ ...completed, coverage: { passes, verification: { status: "partial" } } }).label, "Completed with gaps");
  assert.equal(runPresentation({ ...completed, coverage: { ...completed.coverage, limitations: ["More leads remain"] } }).label, "Completed with gaps");
  assert.equal(runPresentation({ status: "completed" }).label, "Finished · checks not confirmed");
  assert.equal(runPresentation({ status: "failed" }).label, "Failed");
  assert.equal(runPresentation({ status: "running" }).label, "In progress");
});

test("discovery summary explains why AI is unavailable without inventing spending", () => {
  const html = renderToStaticMarkup(createElement(DiscoverySummary, { status: { serverEnabled: false, keyConfigured: true, effectiveEnabled: false, runsPerDay: 3, usageToday: { runs: 0 }, runs: [] } }));
  assert.match(html, /Disabled on server/);
  assert.match(html, /Estimated API spend today<\/p><strong>—<\/strong>/);
  assert.match(html, /disabled="">Run AI search now/);
  assert.match(html, /Not scheduled/);
});

test("Telegram distinguishes subscriber, review and test configuration without claiming a live connection", () => {
  const html = renderToStaticMarkup(createElement(TelegramConnectionDetails, { status: { configured: true, testChatConfigured: false, reviewConfigured: false, activeSubscribers: 2, pendingDeliveries: 3 } }));
  assert.match(html, /Bot token configured/);
  assert.match(html, /Subscriber notifications/);
  assert.match(html, /Editorial review chat/);
  assert.match(html, /Test chat ID missing/);
  assert.match(html, /3 pending deliveries/);
  assert.doesNotMatch(html, /Bot connected/);
});
