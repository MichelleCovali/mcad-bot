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

export function AIMonitorSettings({ client, onRunComplete }) {
  const [status, setStatus] = useState(null);
  const [draft, setDraft] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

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
      setMessage(result.effectiveEnabled ? "Monitor settings saved. Scheduled AI searches are enabled." : "Monitor settings saved. AI search remains paused.");
    } catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }

  async function run() {
    if (!status?.effectiveEnabled || busy) return;
    setBusy(true);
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
    finally { setBusy(false); }
  }

  return (
    <section className="workspace-card ai-monitor-settings">
      <h2>Open-web monitoring</h2>
      {error && <p className="inline-error" role="alert">{error}</p>}
      {message && <p className="success-message" role="status">{message}</p>}
      {!status ? (
        <div>
          <p>{error ? "AI settings are unavailable. Report review remains available." : "Loading saved monitor settings…"}</p>
          {error && <button className="secondary-action" type="button" onClick={refresh} disabled={busy}>Retry settings</button>}
        </div>
      ) : (
        <>
          <p className="monitor-state" role="status">
            {status.effectiveEnabled ? "AI monitoring is enabled." : "AI search is paused. No AI search is scheduled."}
          </p>
          {!status.serverEnabled && <p className="admin-help">OpenAI search is disabled on the server. You can prepare the schedule, but enabling or running a search is locked.</p>}
          <p className="admin-help">OpenAI API key: {status.keyConfigured ? "configured on the server" : "not configured"}. Discovery: {status.discoveryModel}. Verification: {status.verificationModel}.</p>
          <div className="workspace-stats" aria-label="UTC daily discovery usage">
            {[["Runs today (UTC)", `${status.usageToday?.runs ?? 0} / ${status.runsPerDay}`],
              ["Recorded spend today", usd(status.usageToday?.knownEstimatedUsd ?? status.usageToday?.estimatedUsd)],
              ["Per approved incident", usd(status.usageToday?.estimatedUsdPerApproved)],
              ["Next search", readableDate(status.nextRunAt)]].map(([label, value]) => <div className="workspace-card workspace-stat" key={label}><p>{label}</p><strong>{value}</strong></div>)}
          </div>
          {status.usageToday?.warning && <p className="inline-error" role="alert">Estimated discovery spend reached the daily warning threshold of {usd(status.dailyWarningUsd)}.</p>}
          {status.usageToday?.unpricedRuns > 0 && <p className="workspace-muted">Today’s spend includes all priced stages. Estimates are incomplete for some runs.</p>}
          <MonitorUsageHistory history={status.usageHistory} />
          <DailySearchCoverage coverage={status.coverageToday} />
          <AutomaticReportingWindow window={status.automaticWindow} />
          <form onSubmit={save}>
            <label className="monitor-toggle">
              <input type="checkbox" checked={draft.enabled} disabled={busy || !status.serverEnabled || (!status.keyConfigured && !draft.enabled)}
                onChange={(event) => setDraft({ ...draft, enabled: event.target.checked })} />
              Enable scheduled AI searches
            </label>
            <div className="incident-form-grid">
              <label>Runs per day
                <select value={draft.runsPerDay} disabled={busy} onChange={(event) => setDraft({ ...draft, runsPerDay: Number(event.target.value) })}>
                  {[3, 4, 6].map((count) => <option key={count} value={count}>{count} runs per day</option>)}
                </select>
              </label>
              <label>Maximum candidates per run
                <input type="number" min="1" max="10" step="1" required value={draft.maxCandidates} disabled={busy}
                  onChange={(event) => setDraft({ ...draft, maxCandidates: Number(event.target.value) })} />
              </label>
              <label>Web tool calls per run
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
              <summary>Spend estimates and warning threshold</summary>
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
              <button className="primary-action" type="submit" disabled={busy}>{busy ? "Saving…" : "Save monitor settings"}</button>
              <button className="secondary-action" type="button" disabled={busy || !status.effectiveEnabled} onClick={run}>Run AI search now</button>
              <button className="secondary-action" type="button" disabled={busy} onClick={refresh}>Refresh status</button>
            </div>
          </form>
          <h3>Recent runs</h3>
          {!status.runs?.length ? <p>No AI searches have been run.</p> : <ul className="monitor-runs">
            {status.runs.map((entry) => <li key={entry.id}>
              <strong>{entry.status}</strong> · {readableDate(entry.startedAt)}
              <p>{entry.candidatesCreated ?? 0} drafts added · {entry.skippedLeads ?? 0} screened out before verification · {entry.webSearchCalls ?? 0} web tool items · {entry.billableSearchCalls == null ? "billable searches unavailable" : `${entry.billableSearchCalls} billable searches`} · {entry.inputTokens ?? 0} input / {entry.outputTokens ?? 0} output tokens · <MonitorRunSpend entry={entry} /></p>
              {entry.error && <p className="inline-error">{entry.error}</p>}
              <RunSearchCoverage coverage={entry.coverage} />
            </li>)}
          </ul>}
        </>
      )}
    </section>
  );
}
