import { useEffect, useState } from "react";

const rateLabels = {
  discoveryInput: "Discovery input ($ / 1M tokens)", discoveryOutput: "Discovery output ($ / 1M tokens)",
  verificationInput: "Verification input ($ / 1M tokens)", verificationOutput: "Verification output ($ / 1M tokens)",
  webCalls: "Web search ($ / 1,000 calls)",
};
const usd = (amount) => amount == null ? "—" : new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 6 }).format(amount);
const usageCount = (value) => value == null ? "—" : value.toLocaleString("en-US");

function readableDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? "Unknown date" : date.toLocaleString();
}

function readableUTCDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? "Unknown date" : `${date.toLocaleString(undefined, { timeZone: "UTC" })} UTC`;
}

function recordedCount(value) {
  return Number.isInteger(value) && value >= 0 ? value : "—";
}

function recordedText(values) {
  return Array.isArray(values) ? values.filter((value) => typeof value === "string" && value.trim()) : [];
}

const passNames = { primary: "Primary search", gap_check: "Follow-up search for omissions" };
const passStatuses = {
  pending: "Not started", running: "In progress", completed: "Completed",
  failed: "Failed", skipped_budget: "Not performed: tool budget",
  reused: "Reused saved search; no new web discovery",
};
const verificationStatuses = {
  pending: "Not started", running: "In progress", completed: "Completed", partial: "Partial results saved",
  not_needed: "No candidates required verification", failed: "Failed",
};

function SearchQueries({ queries }) {
  const recorded = recordedText(queries);
  return recorded.length ? <ul>{recorded.map((query, index) => <li key={`${index}-${query}`}>{query}</li>)}</ul>
    : <p className="workspace-muted">No individual search queries were recorded.</p>;
}

export function monitorSettingsDraft(result) {
  return { enabled: Boolean(result.enabled), runsPerDay: result.runsPerDay,
    maxCandidates: result.maxCandidates, maxToolCalls: result.maxToolCalls,
    scopeFocus: result.scopeFocus || "", dailyWarningUsd: result.dailyWarningUsd ?? 0,
    costRates: result.costRates || {} };
}

export function AutomaticReportingWindow({ window }) {
  const modeLabels = { bootstrap: "Initial collection", incremental: "Collecting new reports", catchup: "Catching up after a gap" };
  return <section aria-label="Automatic reporting window">
    <h3>Automatic reporting window</h3>
    <p className="admin-help">Each run continues from the last completed discovery window. A short overlap catches late-indexed reports; failed or incomplete searches do not move the checkpoint forward.</p>
    {window ? <>
      <p>{modeLabels[window.mode] || "Saved collection schedule"} · {readableUTCDate(window.windowStart)} – {readableUTCDate(window.windowEnd)}.</p>
      <p className="workspace-muted">Saved schedule: every {window.intervalHours ?? "—"} hours · {window.overlapHours ?? "—"} hours of overlap. Last discovery checkpoint: {readableUTCDate(window.checkpointAt)}.</p>
    </> : <p className="workspace-muted">The next reporting window will be calculated automatically when monitoring status is available.</p>}
    <p className="admin-help">Previously checked pages and queries guide the next search towards new evidence. New articles and material updates remain eligible, including from publishers already checked.</p>
  </section>;
}

export function DailySearchCoverage({ coverage }) {
  if (!coverage) return <section aria-label="Daily search checks">
    <h3>Daily search checks (UTC)</h3>
    <p className="workspace-muted">Search-check records are unavailable for earlier runs.</p>
  </section>;
  const queries = recordedText(coverage.queries);
  return <section aria-label="Daily search checks">
    <h3>Daily search checks (UTC){coverage.dateUTC ? ` · ${coverage.dateUTC}` : ""}</h3>
    <div className="workspace-stats">
      {[["Two-pass sweeps completed", coverage.sweepRunsCompleted],
        ["Incomplete attempts", coverage.runsIncomplete],
        ["Drafts awaiting source checks", coverage.pendingVerification],
        ["Source-supported drafts", coverage.confirmedReports]].map(([label, value]) =>
        <div className="workspace-card workspace-stat" key={label}><p>{label}</p><strong>{recordedCount(value)}</strong></div>)}
    </div>
    <p className="admin-help">Search checks show the work performed; they cannot guarantee that every maritime cyber incident has been found. Confirmation requires at least two independent sources. Copied reports count as one.</p>
    <p className="workspace-muted">Latest recorded check: {readableUTCDate(coverage.latestCheckedAt)}.</p>
    {coverage.runsWithoutAudit > 0 && <p className="workspace-muted">{coverage.runsWithoutAudit} attempts have no search-check record and are excluded from completed sweeps.</p>}
    <details className="workspace-card workspace-disclosure">
      <summary>Recorded searches today ({queries.length})</summary>
      <SearchQueries queries={queries} />
    </details>
  </section>;
}

export function RunSearchCoverage({ coverage }) {
  if (!coverage || !Array.isArray(coverage.passes)) return <p className="workspace-muted">This run has no search-check record.</p>;
  const passes = Array.isArray(coverage.passes) ? coverage.passes : [];
  const completed = new Set(passes.filter((pass) => pass?.status === "completed").map((pass) => pass.name));
  const completedCount = ["primary", "gap_check"].filter((name) => completed.has(name)).length;
  const verification = coverage.verification || {};
  const groups = Array.isArray(verification.batches) ? verification.batches : [];
  const reuse = coverage.resourceReuse;
  const limitations = recordedText(coverage.limitations);
  return <details className="workspace-card workspace-disclosure">
    <summary>{completedCount} of 2 discovery passes completed · source verification: {verificationStatuses[verification.status] || "Not recorded"}</summary>
    <p className="workspace-muted">Reporting window: {readableUTCDate(coverage.windowStart)} – {readableUTCDate(coverage.windowEnd)}.</p>
    {passes.filter((pass) => pass && typeof pass === "object").map((pass, index) => <section key={`${pass.name}-${index}`}>
      <h4>{passNames[pass.name] || "Discovery pass"}: {passStatuses[pass.status] || "Not recorded"}</h4>
      <p>{recordedCount(pass.leadsFound)} leads returned · {recordedCount(pass.sourceCount)} source URLs recorded</p>
      <SearchQueries queries={pass.queries} />
    </section>)}
    <p>Verification: {recordedCount(verification.leadsSelected)} leads selected · {recordedCount(verification.leadsDeferred)} deferred · {recordedCount(verification.recheckedReports)} existing drafts rechecked · {recordedCount(verification.updatedReports)} drafts updated.</p>
    {groups.length > 0 && <section aria-label="Verification groups">
      <h4>Verification groups</h4>
      <p>{groups.filter((group) => group.status === "completed").length} of {groups.length} groups completed · {groups.filter((group) => group.status === "failed").length} failed</p>
      <ol>{groups.map((group, index) => <li key={index}>
        <strong>{verificationStatuses[group.status] || "Not recorded"}</strong> · {recordedCount(group.leadsSelected)} {group.leadsSelected === 1 ? "lead" : "leads"} selected · up to {recordedCount(group.maxToolCalls)} web actions
      </li>)}</ol>
    </section>}
    {reuse && <section aria-label="Research reuse">
      <h4>Research reuse</h4>
      <p>{recordedCount(reuse.skippedLeads)} repeated leads skipped before verification · {recordedCount(reuse.knownResources)} previously checked pages and {recordedCount(reuse.knownQueries)} earlier queries available to this run.</p>
      <p className="workspace-muted">{recordedCount(reuse.openedResources)} page opens recorded · {recordedCount(reuse.repeatedResourceOpens)} repeat page opens observed. Search tools may revisit a page; the journal records these repeats.</p>
    </section>}
    {limitations.length > 0 && <><h4>Remaining gaps and limits</h4><ul>{limitations.map((note, index) => <li key={`${index}-${note}`}>{note}</li>)}</ul></>}
    <p className="admin-help">Both discovery passes and source verification share the run’s tool allowance. Completed searches do not establish complete coverage of the open web.</p>
  </details>;
}

export function MonitorUsageHistory({ history }) {
  const [period, setPeriod] = useState(7);
  if (!history?.days?.length) return <section className="monitor-usage" aria-label="API usage history">
    <h3>API usage history</h3>
    <p className="workspace-muted">Usage history is unavailable.</p>
  </section>;

  const days = history.days.slice(-period).reverse();
  const totals = { runs: 0, failedRuns: 0, unpricedRuns: 0, candidatesCreated: 0, knownEstimatedUsd: null };
  for (const day of days) {
    totals.runs += day.runs;
    totals.failedRuns += day.failedRuns;
    totals.unpricedRuns += day.unpricedRuns;
    totals.candidatesCreated += day.candidatesCreated;
    if (day.knownEstimatedUsd != null) {
      totals.knownEstimatedUsd = (totals.knownEstimatedUsd ?? 0) + day.knownEstimatedUsd;
    }
  }

  return <section className="monitor-usage" aria-label="API usage history">
    <div className="monitor-usage-header">
      <h3>API usage history</h3>
      <label>Usage period
        <select value={period} onChange={(event) => setPeriod(Number(event.target.value))}>
          <option value={7}>Last 7 days</option>
          <option value={30}>Last 30 days</option>
        </select>
      </label>
    </div>
    <div className="workspace-stats">
      {[["Recorded API spend", usd(totals.knownEstimatedUsd)],
        ["Runs", usageCount(totals.runs)],
        ["Failed runs", usageCount(totals.failedRuns)],
        ["Drafts added", usageCount(totals.candidatesCreated)]].map(([label, value]) =>
        <div className="workspace-card workspace-stat" key={label}><p>{label}</p><strong>{value}</strong></div>)}
    </div>
    <p className="admin-help">OpenAI search and verification estimates in USD. Totals include all priced stages. Provider billing may differ.</p>
    {totals.unpricedRuns > 0 && <p className="workspace-muted">{usageCount(totals.unpricedRuns)} {totals.unpricedRuns === 1 ? "run has" : "runs have"} incomplete or unavailable cost estimates.</p>}
    {totals.runs === 0 ? <p className="workspace-muted">No runs were recorded in this period.</p> :
      <div className="monitor-usage-table" role="region" aria-label="Daily API usage in UTC" tabIndex={0}>
        <table aria-label="Daily API usage in UTC">
          <thead><tr>
            <th scope="col">Date (UTC)</th>
            <th scope="col">Estimated spend</th>
            <th scope="col">Runs</th>
            <th scope="col">Failed</th>
            <th scope="col">Incomplete estimates</th>
            <th scope="col">Input tokens</th>
            <th scope="col">Output tokens</th>
            <th scope="col">Recorded billable searches</th>
            <th scope="col">Drafts added</th>
          </tr></thead>
          <tbody>{days.map((day) => <tr key={day.dateUTC}>
            <th scope="row"><time dateTime={day.dateUTC}>{day.dateUTC}</time></th>
            <td>{day.runs > 0 && day.knownEstimatedUsd == null ? "Unavailable" : usd(day.knownEstimatedUsd)}
              {day.unpricedRuns > 0 && day.knownEstimatedUsd != null && <small>Partial</small>}
            </td>
            <td>{usageCount(day.runs)}</td>
            <td>{usageCount(day.failedRuns)}</td>
            <td>{usageCount(day.unpricedRuns)}</td>
            <td>{usageCount(day.inputTokens)}</td>
            <td>{usageCount(day.outputTokens)}</td>
            <td>{usageCount(day.billableSearchCalls)}</td>
            <td>{usageCount(day.candidatesCreated)}</td>
          </tr>)}</tbody>
        </table>
      </div>
    }
  </section>;
}

export function MonitorRunSpend({ entry }) {
  const cost = entry.knownEstimatedUsd ?? entry.estimatedUsd;
  if (cost == null) return <span>Estimate unavailable</span>;
  const partial = entry.estimatedUsd == null || ["running", "interrupted"].includes(entry.status);
  return <span>{usd(cost)}{partial ? " recorded (partial estimate)" : ""}</span>;
}

export function runPresentation(entry) {
  const verification = entry.coverage?.verification?.status;
  const passes = entry.coverage?.passes;
  if (entry.status === "running") return { label: "In progress", tone: "neutral" };
  if (["failed", "interrupted"].includes(entry.status)) return { label: entry.status === "failed" ? "Failed" : "Interrupted", tone: "warning" };
  if (entry.status !== "completed") return { label: "Status unavailable", tone: "neutral" };
  if (verification === "partial" || verification === "failed" || entry.coverage?.verification?.leadsDeferred > 0 || recordedText(entry.coverage?.limitations).length > 0 || (Array.isArray(passes) && passes.some(pass => pass?.candidateLimitReached || ["failed", "skipped_budget", "pending", "running"].includes(pass?.status)))) return { label: "Completed with gaps", tone: "warning" };
  if (!Array.isArray(passes) || !["primary", "gap_check"].every(name => passes.some(pass => pass?.name === name && pass.status === "completed")) || !["completed", "not_needed"].includes(verification)) return { label: "Finished · checks not confirmed", tone: "neutral" };
  return { label: "Completed", tone: "positive" };
}

function RunState({ entry }) {
  const presentation = runPresentation(entry);
  return <span className={`monitor-badge monitor-badge--${presentation.tone}`}>{presentation.label}</span>;
}

function runExplanation(entry) {
  if (entry.status === "running") return "Research is in progress.";
  if (["failed", "interrupted"].includes(entry.status)) return "Search did not finish normally. Check the details for any saved results or unfinished work.";
  if (runPresentation(entry).tone === "warning") return "Some research remains incomplete. Open the source-check details to see what happened.";
  if (runPresentation(entry).tone === "neutral") return "Search-check records are incomplete or unavailable.";
  return "Eligible drafts are saved for human review; no automatic publication.";
}

export function DiscoverySummary({ status, busy, running, onRun, onRefresh, onSettings }) {
  const usage = status.usageToday;
  const latest = status.runs?.[0];
  const activeRun = running || status.runs?.some(entry => entry.status === "running");
  const label = activeRun ? "Search in progress" : !status.serverEnabled ? "Disabled on server" : !status.keyConfigured ? "API key missing" : status.effectiveEnabled ? "Enabled" : "Paused";
  const explanation = activeRun ? "Wait for the current search to finish before starting another." : !status.serverEnabled ? "AI searches are disabled by the server configuration. Ask the administrator to enable them when ready." : !status.keyConfigured ? "An OpenAI API key must be configured on the server before searching." : status.effectiveEnabled ? "AI searches are allowed. The next eligible search time is shown below; automatic scheduling also requires background workers." : "No new AI search can start until you enable and save search settings.";
  const quotaReached = usage?.runs != null && usage.runs >= status.runsPerDay;
  return <div className="monitor-summary">
    <div className="monitor-status-panel">
      <div><p className="monitor-eyebrow">Search status</p><h3>{label}</h3><p>{explanation}</p></div>
      <div className="monitor-controls">
        <button className="primary-action" type="button" disabled={busy || activeRun || !status.effectiveEnabled || quotaReached} onClick={onRun}>{running ? "Searching…" : "Run AI search now"}</button>
        <button className="secondary-action" type="button" disabled={busy} onClick={onRefresh}>Refresh status</button>
        {!status.effectiveEnabled && <button className="secondary-action" type="button" onClick={onSettings}>Open search settings</button>}
      </div>
      {quotaReached && <p className="admin-help">The daily search allowance has been reached (UTC).</p>}
      <p className="admin-help">Manual searches can incur OpenAI API charges. Incidents are never published automatically.</p>
    </div>
    <div className="workspace-stats" aria-label="UTC daily discovery usage">
      {[["Searches today (UTC)", `${usage?.runs ?? "—"} / ${status.runsPerDay ?? "—"}`],
        ["Drafts added today (UTC)", status.usageHistory?.days?.at(-1)?.candidatesCreated ?? "—"],
        ["Estimated API spend today", usd(usage?.knownEstimatedUsd ?? usage?.estimatedUsd)],
        ["Next eligible search (local time)", status.effectiveEnabled ? readableDate(status.nextRunAt) : "Not scheduled"]].map(([label, value]) => <div className="workspace-card workspace-stat" key={label}><p>{label}</p><strong>{value}</strong></div>)}
    </div>
    {usage?.warning && <p className="inline-error" role="alert">Estimated spending reached the daily warning threshold of {usd(status.dailyWarningUsd)}. This does not stop searches.</p>}
    {usage?.unpricedRuns > 0 && <p className="admin-help">Today's spending estimate is incomplete for {usage.unpricedRuns} run(s).</p>}
    {latest && <div className="monitor-latest"><div className="monitor-run-heading"><strong>Latest search · {readableDate(latest.startedAt)}</strong><RunState entry={latest} /></div><p>{latest.candidatesCreated ?? "—"} new drafts · <MonitorRunSpend entry={latest} /></p><p className="admin-help">{runExplanation(latest)}</p></div>}
  </div>;
}

export function AIMonitorSettings({ client, onRunComplete }) {
  const [status, setStatus] = useState(null);
  const [draft, setDraft] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [view, setView] = useState("activity");
  const [showAllRuns, setShowAllRuns] = useState(false);
  const [running, setRunning] = useState(false);

  function accept(result) {
    setStatus(result);
    setDraft(monitorSettingsDraft(result));
  }

  useEffect(() => {
    const controller = new AbortController();
    client.aiStatus({ signal: controller.signal }).then((result) => {
      if (!controller.signal.aborted) accept(result);
    }).catch((failure) => {
      if (!controller.signal.aborted) setError(failure.message);
    });
    return () => controller.abort();
  }, [client]);

  async function refresh() {
    setBusy(true);
    setError("");
    try { accept(await client.aiStatus()); }
    catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }

  async function save(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const entries = Object.keys(rateLabels).filter((key) => draft.costRates[key] !== undefined && draft.costRates[key] !== "");
      if (entries.length > 0 && entries.length !== Object.keys(rateLabels).length) throw new Error("Enter every rate or leave them all blank.");
      const costRates = entries.length ? {
        ...draft.costRates,
        ...Object.fromEntries(entries.map((key) => [key, Number(draft.costRates[key])])),
      } : {};
      const result = await client.saveAISettings({ ...draft, costRates, dailyWarningUsd: Number(draft.dailyWarningUsd), enabled: status.serverEnabled && draft.enabled });
      accept(result);
      setMessage(result.effectiveEnabled ? "Search settings saved. AI searches are enabled." : "Search settings saved. AI search remains paused.");
    } catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }

  async function run() {
    if (!status?.effectiveEnabled || busy) return;
    setBusy(true);
    setRunning(true);
    setError("");
    setMessage("");
    try {
      const result = await client.runAI();
      const failed = ["failed", "interrupted"].includes(result.status);
      if (failed) setError(result.error || `The search run ${result.status}. Review the run history below.`);
      else setMessage(result.candidatesCreated > 0
        ? `Search run finished. ${result.candidatesCreated} drafts added for human review.`
        : "Search run finished. No new drafts were added in this run. Check the recorded searches and remaining gaps below.");
      try {
        accept(await client.aiStatus());
        await onRunComplete?.();
      } catch (failure) {
        setError(`${failed ? `The search run ${result.status}. ` : "The search run finished. "}The view could not refresh. ${failure.message}`);
      }
    } catch (failure) { setError(failure.message); }
    finally { setBusy(false); setRunning(false); }
  }

  return (
    <section className="workspace-card ai-monitor-settings">
      <h2>AI incident discovery</h2>
      <p className="admin-help">Find possible maritime cyber incidents, check sources, and send drafts for human review. Nothing is published automatically.</p>
      {error && <p className="inline-error" role="alert">{error}</p>}
      {message && <p className="success-message" role="status">{message}</p>}
      {!status ? (
        <div>
          <p>{error ? "AI settings are unavailable. Report review remains available." : "Loading saved monitor settings…"}</p>
          {error && <button className="secondary-action" type="button" onClick={refresh} disabled={busy}>Retry settings</button>}
        </div>
      ) : (
        <>
          <DiscoverySummary status={status} busy={busy} running={running} onRun={run} onRefresh={refresh} onSettings={() => setView("settings")} />
          <nav className="monitor-views" aria-label="AI discovery views">
            {[["activity", "Search activity"], ["settings", "Search settings"], ["costs", "API costs"], ["diagnostics", "Diagnostics"]].map(([key, label]) =>
              <button key={key} type="button" className="secondary-action" aria-pressed={view === key} onClick={() => setView(key)}>{label}</button>)}
          </nav>
          <div className="monitor-view" hidden={view !== "settings"}>
            <h3>Search settings</h3>
            <p className="admin-help">Choose how often MCAD searches, how much research it may perform and what topics to prioritise. Changes take effect after saving.</p>
            <form onSubmit={save}>
            <label className="monitor-toggle">
              <input type="checkbox" checked={draft.enabled} disabled={busy || !status.serverEnabled || (!status.keyConfigured && !draft.enabled)}
                onChange={(event) => setDraft({ ...draft, enabled: event.target.checked })} />
              Enable AI searches (manual and scheduled)
            </label>
            <p className="admin-help">Turn this off and save to pause future searches. Automatic scheduling also requires background workers.</p>
            <div className="incident-form-grid">
              <label>Searches per day
                <select value={draft.runsPerDay} disabled={busy} onChange={(event) => setDraft({ ...draft, runsPerDay: Number(event.target.value) })}>
                  {[3, 4, 6].map((count) => <option key={count} value={count}>{count} runs per day</option>)}
                </select>
              </label>
              <label>Maximum leads selected per search
                <small className="workspace-muted">Limits how many leads are selected for verification.</small>
                <input type="number" min="1" max="10" step="1" required value={draft.maxCandidates} disabled={busy}
                  onChange={(event) => setDraft({ ...draft, maxCandidates: Number(event.target.value) })} />
              </label>
              <label>Web research allowance per search
                <small className="workspace-muted">Shared by discovery and verification; not a dollar limit.</small>
                <input type="number" min="2" max="60" step="1" required value={draft.maxToolCalls} disabled={busy}
                  onChange={(event) => setDraft({ ...draft, maxToolCalls: Number(event.target.value) })} />
              </label>
              <label className="wide-field">Search priorities (optional)
                <input maxLength={350} placeholder="e.g. North Sea ports, vessel navigation and satellite interference" value={draft.scopeFocus} disabled={busy}
                  onChange={(event) => setDraft({ ...draft, scopeFocus: event.target.value })} />
              </label>
            </div>
            <p className="admin-help">Priorities guide the search across the open web. Source-checked reports may be sent to Telegram for review; publishing to the public archive requires a reviewer.</p>
            <details className="workspace-card workspace-disclosure">
              <summary>Advanced: API pricing and daily spending warning</summary>
              <p className="admin-help">Enter the rates from your <a href="https://developers.openai.com/api/docs/pricing" target="_blank" rel="noopener noreferrer">OpenAI pricing plan</a> for future estimates. Estimates exclude prompt analysis and may differ from billing. This warning appears in the dashboard; it does not stop a run.</p>
              <div className="incident-form-grid">
                {Object.entries(rateLabels).map(([key, label]) => <label key={key}>{label}
                  <input type="number" min="0" max="1000" step="0.001" value={draft.costRates[key] ?? ""} disabled={busy} onChange={(e) => setDraft({ ...draft, costRates: { ...draft.costRates, [key]: e.target.value } })} />
                </label>)}
                <label>Daily warning (USD, 0 = off)
                  <input type="number" min="0" max="1000" step="0.01" value={draft.dailyWarningUsd} disabled={busy} onChange={(e) => setDraft({ ...draft, dailyWarningUsd: e.target.value })} />
                </label>
              </div>
            </details>
            <div className="admin-actions">
              <button className="primary-action" type="submit" disabled={busy}>{busy ? "Saving…" : "Save search settings"}</button>
            </div>
            </form>
          </div>
          <div className="monitor-view" hidden={view !== "activity"}>
            <h3>Search activity</h3>
            <p className="admin-help">Each search looks for reports, checks sources and saves eligible drafts for human review. A completed search is not proof that every incident was found.</p>
            {!status.runs?.length ? <div className="monitor-empty"><strong>No searches recorded yet</strong><p>Results will appear here after the first search.</p></div> : <>
              <ul className="monitor-history">
                {(showAllRuns ? status.runs : status.runs.slice(0, 5)).map((entry) => <li key={entry.id}>
                  <div className="monitor-run-heading"><strong>{readableDate(entry.startedAt)}</strong><RunState entry={entry} /></div>
                  <p className="monitor-run-result">{entry.candidatesCreated ?? "—"} new drafts · <MonitorRunSpend entry={entry} /></p>
                  <p className="admin-help">{runExplanation(entry)}</p>
                  {entry.error && <p className="inline-error">{entry.error}</p>}
                  <RunSearchCoverage coverage={entry.coverage} />
                  <details className="workspace-disclosure"><summary>Technical usage</summary><p>{entry.skippedLeads ?? 0} screened out before verification · {entry.webSearchCalls ?? 0} web tool items · {entry.billableSearchCalls == null ? "billable searches unavailable" : `${entry.billableSearchCalls} billable searches`} · {entry.inputTokens ?? 0} input / {entry.outputTokens ?? 0} output tokens</p></details>
                </li>)}
              </ul>
              {status.runs.length > 5 && <button className="secondary-action" type="button" onClick={() => setShowAllRuns(!showAllRuns)}>{showAllRuns ? "Show latest 5 searches" : `Show all ${status.runs.length} recent searches`}</button>}
            </>}
          </div>
          <div className="monitor-view" hidden={view !== "costs"}>
            <h3>Spending and usage</h3>
            <p className="admin-help">Costs are estimates, not the OpenAI invoice. A spending warning is informational and does not stop searches.</p>
            <p>Estimated cost per approved incident today (UTC): <strong>{usd(status.usageToday?.estimatedUsdPerApproved)}</strong></p>
            <MonitorUsageHistory history={status.usageHistory} />
            <button type="button" className="secondary-action" onClick={() => setView("settings")}>Change pricing or spending warning</button>
          </div>
          <div className="monitor-view" hidden={view !== "diagnostics"}>
            <h3>Search diagnostics</h3>
            <p className="admin-help">For troubleshooting search coverage, delayed leads and provider usage.</p>
            <DailySearchCoverage coverage={status.coverageToday} />
            <AutomaticReportingWindow window={status.automaticWindow} />
            <p className="admin-help">Discovery model: {status.discoveryModel || "Not recorded"} · Verification model: {status.verificationModel || "Not recorded"}.</p>
          </div>
        </>
      )}
    </section>
  );
}
