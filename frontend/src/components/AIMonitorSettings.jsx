import { useEffect, useState } from "react";
import { runFigureRows, UsagePanel } from "./UsagePanel.jsx";

const rateLabels = {
  discoveryInput: "Discovery input ($ / 1M tokens)", discoveryOutput: "Discovery output ($ / 1M tokens)",
  verificationInput: "Verification input ($ / 1M tokens)", verificationOutput: "Verification output ($ / 1M tokens)",
  webCalls: "Web search ($ / 1,000 calls)",
};
const usd = (amount) => amount == null ? "—" : new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 4 }).format(amount);

function SummaryMetric({ label, value, text = false }) {
  return <div className="summary-metric">
    <span>{label}</span>
    <strong className={text ? "metric-text" : undefined}>{value}</strong>
  </div>;
}

// A finished provider request is not proof of complete incident coverage.
export function runPresentation(entry) {
  if (entry.status === "running") return { label: "In progress", tone: "is-neutral" };
  if (entry.status === "failed") return { label: "Failed", tone: "is-danger" };
  if (entry.status === "interrupted") return { label: "Interrupted", tone: "is-danger" };
  if (entry.status !== "completed") return { label: "Status unavailable", tone: "is-neutral" };
  const coverage = entry.coverage;
  const passes = Array.isArray(coverage?.passes) ? coverage.passes : [];
  const verification = coverage?.verification;
  const incomplete = pass => pass && (
    pass.candidateLimitReached || ["failed", "skipped_budget", "skipped_provider", "pending", "running"].includes(pass.status)
  );
  if (passes.some(incomplete) || incomplete(coverage?.recentPass) ||
      ["partial", "failed", "skipped_provider", "pending", "running"].includes(verification?.status) ||
      verification?.leadsDeferred > 0 || verification?.locationLookup === "failed" ||
      entry.error || coverage?.providerMessage || recordedText(coverage?.limitations).length) {
    return { label: "Finished with gaps", tone: "is-warning" };
  }
  if (!["completed", "not_needed"].includes(verification?.status) ||
      !["primary", "gap_check"].every(name => passes.some(pass => pass?.name === name && ["completed", "reused"].includes(pass.status)))) {
    return { label: "Finished · checks not recorded", tone: "is-neutral" };
  }
  if (passes.some(pass => pass?.status === "reused")) return { label: "Finished · reused discovery", tone: "is-neutral" };
  return { label: "Checks completed", tone: "is-success" };
}

export function discoveryAvailability(status, tracking = false) {
  if (status?.runs?.some(run => run.status === "running") || tracking) {
    return { label: "Search in progress", detail: "See progress and recent results below.", tone: "is-info" };
  }
  if (!status?.serverEnabled) return { label: "Blocked on server", detail: "The server switch is off. You can prepare settings without starting a search.", tone: "is-warning" };
  if (!status.keyConfigured) return { label: "API key missing", detail: "Configure the OpenAI API key on the server before enabling search.", tone: "is-warning" };
  if (!status.effectiveEnabled) return { label: "Paused", detail: "Enable and save search settings to allow future searches.", tone: "is-neutral" };
  if (Number.isInteger(status.usageToday?.runs) && Number.isInteger(status.runsPerDay) && status.usageToday.runs >= status.runsPerDay) {
    return { label: "Daily allowance reached", detail: "No further search can start until the UTC allowance resets or the saved limit changes.", tone: "is-warning" };
  }
  return { label: "Enabled", detail: "Manual searches are allowed. Automatic scheduling also requires background workers.", tone: "is-success" };
}

export function DiscoveryStatus({ status, tracking = false, busy = false, reading = false, onRun, onRefresh, onSettings }) {
  const availability = discoveryAvailability(status, tracking);
  const latest = status.runs?.[0];
  const result = latest && runPresentation(latest);
  const quotaReached = availability.label === "Daily allowance reached";
  return <section className="workspace-card discovery-status" aria-label="Search status">
    <div className="discovery-status-heading">
      <div>
        <h2>Search status</h2>
        <span className={`status-badge ${availability.tone}`}>{availability.label}</span>
        <p className="admin-help">{availability.detail}</p>
      </div>
      <div className="admin-actions">
        <button type="button" className="primary-action" disabled={busy || reading || tracking || !status.effectiveEnabled || quotaReached || availability.label === "Search in progress"} onClick={onRun}>Run AI search now</button>
        <button type="button" className="secondary-action" disabled={busy} onClick={onRefresh}>Refresh status</button>
        {!status.effectiveEnabled && <button type="button" className="secondary-action" onClick={onSettings}>Open search settings</button>}
      </div>
    </div>
    <p className="admin-help">A manual search can incur API charges. Drafts require human review; no automatic publication.</p>
    {latest && <div className="discovery-latest">
      <strong>Latest run · {readableDate(latest.startedAt)}</strong>
      <span className={`status-badge ${result.tone}`}>{result.label}</span>
      <span>{recordedCount(latest.candidatesCreated)} new drafts</span>
      <p className="workspace-muted">See the source checks in Search activity. Even completed checks do not prove complete coverage.</p>
    </div>}
  </section>;
}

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
  skipped_provider: "Skipped because OpenAI blocked requests",
  reused: "Reused saved search; no new web discovery",
};
const verificationStatuses = {
  pending: "Not started", running: "In progress", completed: "Completed", partial: "Partial results saved",
  not_needed: "No candidates required verification", failed: "Failed",
  skipped_provider: passStatuses.skipped_provider,
};

function runIssue(run) {
  const coverage = run?.coverage;
  const issues = [];
  if (run?.status === "interrupted") issues.push("The latest search was interrupted.");
  if (run?.status === "failed") issues.push("The latest search failed.");
  if (run?.status === "completed") {
    if (coverage?.recentPass?.status === "failed") issues.push("The check for recent reports failed.");
    if (coverage?.recentPass?.status === "skipped_provider") issues.push("OpenAI blocked the check for recent reports.");
    if (coverage?.verification?.status === "partial") issues.push("The latest search finished with partial verification.");
    if (coverage?.providerMessage) {
      if (Array.isArray(coverage.passes) && coverage.passes.some((pass) => pass?.status === "failed")) {
        issues.push("A discovery pass failed during the latest search.");
      }
      if (coverage.verification?.locationLookup === "failed") issues.push("The latest location lookup failed.");
    }
  }
  if (!issues.length) return "";
  return [...issues, coverage?.providerMessage || run.error].filter(Boolean).join(" ");
}

export function LatestRunNotice({ status }) {
  const issue = runIssue(status?.runs?.[0]);
  return issue ? <p className="inline-error" role="alert">{issue}</p> : null;
}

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
    <dl className="coverage-list">
      {[["Completed two-pass sweeps", coverage.sweepRunsCompleted],
        ["Incomplete attempts", coverage.runsIncomplete],
        ["Drafts awaiting source checks", coverage.pendingVerification],
        ["Source-supported drafts", coverage.confirmedReports]].map(([label, value]) =>
        <div key={label}><dt>{label}</dt><dd><strong>{recordedCount(value)}</strong></dd></div>)}
    </dl>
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
  const recent = coverage.recentPass?.name === "recent" ? coverage.recentPass : null;
  const recentStatus = passStatuses[recent?.status] || "Not recorded";
  const verification = coverage.verification || {};
  const groups = Array.isArray(verification.batches)
    ? verification.batches.filter((group) => group && typeof group === "object") : [];
  const reuse = coverage.resourceReuse;
  const limitations = recordedText(coverage.limitations);
  return <details className="workspace-card workspace-disclosure">
    <summary>{completedCount} of 2 discovery passes completed{recent && ` · recent reports: ${recentStatus}`} · source verification: {verificationStatuses[verification.status] || "Not recorded"}</summary>
    <p className="workspace-muted">{recent ? "Historical reporting window" : "Reporting window"}: {readableUTCDate(coverage.windowStart)} – {readableUTCDate(coverage.windowEnd)}.</p>
    {passes.filter((pass) => pass && typeof pass === "object").map((pass, index) => <section key={`${pass.name}-${index}`}>
      <h4>{passNames[pass.name] || "Discovery pass"}: {passStatuses[pass.status] || "Not recorded"}</h4>
      <p>{recordedCount(pass.leadsFound)} leads returned · {recordedCount(pass.sourceCount)} source URLs recorded</p>
      <SearchQueries queries={pass.queries} />
    </section>)}
    {recent && <section aria-label="Recent reports">
      <h4>Recent reports · {recentStatus}</h4>
      <p className="workspace-muted">{readableUTCDate(recent.windowStart)} – {readableUTCDate(recent.windowEnd)} · up to {recordedCount(recent.maxToolCalls)} web actions</p>
      {recent.status === "completed" && <p>{recordedCount(recent.leadsFound)} leads returned · {recordedCount(recent.sourceCount)} source URLs recorded</p>}
      {recent.candidateLimitReached && <p className="status-callout is-warning">The recent search reached its lead limit. More reports may be available.</p>}
      <SearchQueries queries={recent.queries} />
      <p className="admin-help">This search checks recent reports while MCAD catches up on earlier dates. Only the two historical passes can advance the discovery checkpoint.</p>
    </section>}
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
    <p className="admin-help">All searches and source verification share the run’s tool allowance. Completed searches do not establish complete coverage of the open web.</p>
  </details>;
}

// One cancellable read at a time. Only an explicit click may submit a search.
export function readMonitorProgress(client, request, update) {
  const controller = new AbortController();
  const { signal } = controller;
  async function read() {
    let status;
    try { status = await client.aiStatus({ signal }); }
    catch (failure) {
      if (!signal.aborted) {
        const retry = (request.runId || request.recover) && ![401, 403].includes(failure.status);
        update({ failure, next: retry ? { ...request, wait: true } : null });
      }
      return;
    }
    if (signal.aborted) return;
    const runs = status.runs || [];
    const tracked = request.runId && runs.find(run => run.id === request.runId);
    const finished = tracked && tracked.status !== "running" ? tracked : null;
    const active = runs.find(run => run.status === "running");
    // Allow one stale snapshot, but a long-suspended tab can outlive run history.
    const missing = Boolean(request.runId && !tracked);
    const expired = missing && request.missing;
    const runId = request.runId && !finished && !expired ? request.runId : active?.id;
    update({ status, finished, expired, next: runId ? { runId, wait: true, missing: missing && !expired } : null });
  }
  const timer = setTimeout(read, request.wait ? 12000 : 0);
  return () => { clearTimeout(timer); controller.abort(); };
}

export function SearchProgress({ run }) {
  const coverage = run?.coverage;
  const stage = coverage?.verification?.status === "running" ? "Verifying sources"
    : coverage?.recentPass?.status === "running" ? "Checking recent reports"
      : passNames[coverage?.passes?.find(pass => pass?.status === "running")?.name] || "Search in progress";
  return <p className="status-callout is-neutral" role="status">{stage} · Progress updates every 12 seconds.
    You can leave this page or pause the monitor in Search settings (future searches only).</p>;
}

export function AIMonitorSettings({ client, onRunComplete }) {
  const [status, setStatus] = useState(null);
  const [edits, setDraft] = useState(null);
  const draft = edits ?? (status && monitorSettingsDraft(status));
  const [request, setRequest] = useState({});
  const [readError, setReadError] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [view, setView] = useState("activity");

  async function finish(result) {
    if (!runIssue(result)) setMessage(result.candidatesCreated > 0
      ? `Search run finished. ${result.candidatesCreated} drafts added for human review.`
      : "Search run finished. No new drafts were added in this run. Check the recorded searches and remaining gaps below.");
    else setMessage("");
    try { await onRunComplete?.(); }
    catch (failure) { setError(failure.message); }
  }

  useEffect(() => {
    if (busy || !request) return;
    return readMonitorProgress(client, request, ({ status, finished, expired, failure, next }) => {
      setRequest(next);
      if (failure) {
        setReadError(next ? "Could not refresh progress. MCAD will retry the status check automatically." : failure.message);
        return;
      }
      setReadError(expired ? "The tracked search is no longer in recent history. Its outcome is unknown." : "");
      if (request.recover && next?.runId) setError("");
      setStatus(status);
      if (finished) finish(finished);
    });
  }, [client, busy, request, onRunComplete]);

  function refresh() {
    setError("");
    setReadError("");
    setMessage("");
    setRequest({ ...request, wait: false });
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
      setStatus(result);
      setDraft(null);
      setRequest({ ...request, wait: false });
      setMessage(result.effectiveEnabled ? "Search settings saved. AI searches are enabled." : "Search settings saved. AI search remains paused.");
    } catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }

  async function run() {
    if (!status?.effectiveEnabled || busy || request) return;
    setBusy(true);
    setReadError("");
    setError("");
    setMessage("");
    try {
      const result = await client.runAI();
      if (result.status === "running") setRequest({ runId: result.id });
      else {
        finish(result);
        setRequest({});
      }
    } catch (failure) {
      setError(failure.message);
      // The server might already have accepted the run. Reconcile with GET only.
      setRequest({ recover: true });
    }
    finally { setBusy(false); }
  }

  return (
    <section className="ai-monitor-settings">
      {error && <p className="inline-error" role="alert">{error}</p>}
      {readError && <p className="inline-error" role="alert">{readError}</p>}
      {message && <p className="success-message" role="status">{message}</p>}
      {request?.runId ? <SearchProgress run={status?.runs?.find(run => run.id === request.runId)} />
        : <LatestRunNotice status={status} />}
      {!status ? (
        <div>
          <p>{readError ? "AI settings are unavailable. Report review remains available." : "Loading saved monitor settings…"}</p>
          {readError && <button className="secondary-action" type="button" onClick={refresh} disabled={busy}>Retry settings</button>}
        </div>
      ) : (
        <>
          <DiscoveryStatus status={status} tracking={Boolean(request?.runId)} busy={busy} reading={Boolean(request)}
            onRun={run} onRefresh={refresh} onSettings={() => setView("settings")} />
          <div className="summary-grid" aria-label="UTC daily discovery usage">
            <SummaryMetric label="Runs today" value={`${status.usageToday?.runs ?? "—"} / ${status.runsPerDay ?? "—"}`} />
            <SummaryMetric label="Estimated spend" value={usd(status.usageToday?.estimatedUsd)} />
            <SummaryMetric label="Per approved incident" value={usd(status.usageToday?.estimatedUsdPerApproved)} />
            <SummaryMetric label="Next eligible search (local time)" value={status.nextRunAt ? readableDate(status.nextRunAt) : "Not scheduled"} text />
          </div>
          {status.usageToday?.warning && <p className="inline-error" role="alert">Estimated discovery spend reached the daily warning threshold of {usd(status.dailyWarningUsd)}.</p>}
          <nav className="discovery-views" aria-label="AI discovery views">
            {[["activity", "Search activity"], ["settings", "Search settings"], ["costs", "API costs"]].map(([key, label]) =>
              <button type="button" className="secondary-action" key={key} aria-pressed={view === key} onClick={() => setView(key)}>{label}</button>)}
          </nav>
          <div className="discovery-view" hidden={view !== "costs"}>
            <UsagePanel usageToday={status.usageToday} runsPerDay={status.runsPerDay} dailyWarningUsd={status.dailyWarningUsd} runs={status.runs} />
            <p className="admin-help">Costs are estimates, not actual billing. Edit rates and the warning in Search settings.</p>
          </div>
          <div className="discovery-view" hidden={view !== "settings"}>
          <form className="workspace-card" onSubmit={save}>
            <label className="monitor-toggle">
              <input type="checkbox" checked={draft.enabled} disabled={busy || !status.serverEnabled || (!status.keyConfigured && !draft.enabled)}
                onChange={(event) => setDraft({ ...draft, enabled: event.target.checked })} />
              Enable AI searches (manual and scheduled)
            </label>
            <p className="admin-help">Turn this off and save to pause future searches. This does not cancel an in-progress request.</p>
            <div className="incident-form-grid">
              <label>Runs per day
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
                <small className="workspace-muted">Shared by discovery and verification; not a dollar cap.</small>
                <input type="number" min="2" max="60" step="1" required value={draft.maxToolCalls} disabled={busy}
                  onChange={(event) => setDraft({ ...draft, maxToolCalls: Number(event.target.value) })} />
              </label>
              <label className="wide-field">Search priorities
                <input maxLength={350} placeholder="e.g. North Sea ports, vessel navigation and satellite interference" value={draft.scopeFocus} disabled={busy}
                  onChange={(event) => setDraft({ ...draft, scopeFocus: event.target.value })} />
              </label>
            </div>
            <details className="workspace-disclosure">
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
              <p className="admin-help">Priorities guide the search across the open web. Source-checked reports may be sent to Telegram for review; publishing to the public archive requires a reviewer.</p>
            </details>
            <div className="admin-actions">
              <button className="primary-action" type="submit" disabled={busy}>{busy ? "Saving…" : "Save monitor settings"}</button>
            </div>
          </form>
          <details className="workspace-card workspace-disclosure">
            <summary>Models and connection</summary>
            <dl className="fact-list">
              <div><dt>OpenAI API key</dt><dd>{status.keyConfigured ? "Configured on the server" : "Not configured"}</dd></div>
              <div><dt>Discovery model</dt><dd>{status.discoveryModel}</dd></div>
              <div><dt>Verification model</dt><dd>{status.verificationModel}</dd></div>
            </dl>
            {status.usageToday?.unpricedRuns > 0 && <p className="workspace-muted">{status.usageToday.unpricedRuns} runs without an estimate are excluded from totals.</p>}
          </details>
          </div>
          <div className="discovery-view" hidden={view !== "activity"}>
          <details className="workspace-card workspace-disclosure">
            <summary>Reporting window</summary>
            <AutomaticReportingWindow window={status.automaticWindow} />
          </details>
          <details className="workspace-card workspace-disclosure">
            <summary>Daily search checks</summary>
            <DailySearchCoverage coverage={status.coverageToday} />
          </details>
          <details className="workspace-card workspace-disclosure" open>
            <summary>Recent runs{status.runs?.length ? ` (${status.runs.length})` : ""}</summary>
            {!status.runs?.length ? <p className="empty-state">No search runs yet.</p> : <ul className="monitor-runs">
              {status.runs.map((entry) => <li key={entry.id}>
                <div className="run-line">
                  <strong className={`status-badge ${runPresentation(entry).tone}`}>{runPresentation(entry).label}</strong>
                  <span>{readableDate(entry.startedAt)}</span>
                  <span>{recordedCount(entry.candidatesCreated)} drafts</span>
                </div>
                {entry.error && <p className="inline-error">{entry.error}</p>}
                <details className="workspace-disclosure">
                  <summary>Run figures</summary>
                  <dl className="fact-list">
                    {runFigureRows(entry).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
                  </dl>
                </details>
                <RunSearchCoverage coverage={entry.coverage} />
              </li>)}
            </ul>}
          </details>
          </div>
        </>
      )}
    </section>
  );
}
