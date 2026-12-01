import assert from "node:assert/strict";
import test, { after, before } from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

let server;
let DailySearchCoverage;
let RunSearchCoverage;
let AutomaticReportingWindow;
let monitorSettingsDraft;

before(async () => {
  server = await createServer({
    configFile: false,
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: "custom",
    esbuild: { jsx: "automatic" },
    optimizeDeps: { noDiscovery: true, entries: [] },
  });
  ({ DailySearchCoverage, RunSearchCoverage, AutomaticReportingWindow, monitorSettingsDraft } = await server.ssrLoadModule(
    "/src/components/AIMonitorSettings.jsx",
  ));
});

after(async () => { await server?.close(); });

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
  assert.match(html, /interferencia GPS buques/);
  assert.match(html, /share the run’s tool allowance/);
  assert.match(html, /do not establish complete coverage of the open web/);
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
