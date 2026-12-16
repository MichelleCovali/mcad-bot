const money = (amount) => amount == null || Number.isNaN(Number(amount))
  ? "—"
  : new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 4 }).format(amount);

const started = (value) => {
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? "—" : date.toLocaleString();
};

const dayLabel = (value) => {
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? "—" : date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
};

const count = (value) => Number.isFinite(value) ? value.toLocaleString() : "0";

function runTone(status) {
  if (status === "failed" || status === "interrupted") return "is-danger";
  if (status === "completed") return "is-success";
  return "is-warning";
}

function estimateOf(entry) {
  if (typeof entry.estimatedUsd === "number") return { amount: entry.estimatedUsd, kind: "estimate" };
  if (typeof entry.knownEstimatedUsd === "number") return { amount: entry.knownEstimatedUsd, kind: "partial" };
  return { amount: null, kind: "missing" };
}

function estimateLabel(entry) {
  const estimate = estimateOf(entry);
  if (estimate.kind === "estimate") return money(estimate.amount);
  if (estimate.kind === "partial") return `${money(estimate.amount)} partial`;
  return "No estimate";
}

export function runFigureRows(entry) {
  return [
    ["Drafts added", count(entry.candidatesCreated ?? 0)],
    ["Screened out before verification", count(entry.skippedLeads ?? 0)],
    ["Web tool items", count(entry.webSearchCalls ?? 0)],
    ["Billable searches", entry.billableSearchCalls == null ? "Unavailable" : count(entry.billableSearchCalls)],
    ["Input tokens", count(entry.inputTokens ?? 0)],
    ["Output tokens", count(entry.outputTokens ?? 0)],
    ["Estimated spend", estimateLabel(entry)],
  ];
}

function RunQuota({ used, limit }) {
  const slots = Math.max(limit, used, 1);
  const remaining = Math.max(limit - used, 0);
  return <div className="usage-meter">
    <div className="usage-meter-head"><span>Runs today</span><strong>{used} / {limit || "—"}</strong></div>
    <div className="usage-slots" aria-hidden="true">
      {Array.from({ length: slots }, (_, index) => <i key={index} className={index < limit ? (index < used ? "is-used" : "") : "is-over"} />)}
    </div>
    <p>{!limit ? "No daily run allowance is set." : used > limit ? `${used - limit} ${used - limit === 1 ? "run is" : "runs are"} past today's allowance.` : `${remaining} remaining today.`}</p>
  </div>;
}

function SpendMeter({ usage, warning }) {
  const spend = usage.estimatedUsd;
  const comparable = warning > 0 && typeof spend === "number";
  const ratio = comparable ? Math.min(1, spend / warning) : 0;
  const over = Boolean(usage.warning) || (comparable && spend >= warning);
  return <div className="usage-meter">
    <div className="usage-meter-head"><span>Estimated spend</span><strong className={typeof spend === "number" ? undefined : "metric-text"}>{money(spend)}</strong></div>
    {comparable && <div className="usage-track" aria-hidden="true"><i className={over ? "is-over" : ""} style={{ width: `${ratio * 100}%` }} /></div>}
    <p>{comparable ? `${money(spend)} of ${money(warning)} daily warning.` : warning > 0 ? "No priced runs yet." : "Daily warning is off."}{usage.unpricedRuns > 0 ? ` ${usage.unpricedRuns} ${usage.unpricedRuns === 1 ? "run has" : "runs have"} no estimate and ${usage.unpricedRuns === 1 ? "is" : "are"} excluded from the total.` : ""}</p>
  </div>;
}

function SpendChart({ runs, warning }) {
  const ordered = [...runs].reverse();
  const points = ordered.map((entry) => ({ entry, ...estimateOf(entry) }));
  const priced = points.filter((point) => point.amount != null);
  const peak = priced.length ? Math.max(...priced.map((point) => point.amount)) : 0;
  // A warning far above the tallest bar would flatten the chart, so it stays off this scale.
  const showWarning = warning > 0 && (!priced.length || peak === 0 || warning <= peak * 2);
  const scaleMax = Math.max(peak, showWarning ? warning : 0) || 1;
  const emptyMessage = !points.length ? "No search runs yet." : !priced.length ? "No spend estimate for these runs yet." : "";
  const labels = points.map((point) => {
    const date = new Date(point.entry.startedAt);
    const day = dayLabel(point.entry.startedAt);
    if (Number.isNaN(date.valueOf())) return day;
    const shared = points.filter((item) => dayLabel(item.entry.startedAt) === day).length > 1;
    const clock = date.toLocaleTimeString(undefined, { hour: "numeric" });
    return shared ? `${day}, ${clock}` : day;
  });
  const plotW = 640;
  const plotH = 168; // Keep in step with .usage-plot svg in admin-workspace.css.
  const slot = points.length ? plotW / points.length : plotW;
  const barW = Math.min(28, slot * 0.56);
  const labelEvery = Math.ceil((points.length || 1) / 8);
  const yFor = (amount) => 10 + (plotH - 20) * (1 - amount / scaleMax);
  const baseline = yFor(0);
  const grid = [scaleMax, scaleMax / 2, 0];
  const tickLabels = emptyMessage && !showWarning ? [0] : grid;
  return <figure className="usage-chart">
    <figcaption>Estimated spend for {points.length === 20 ? "the latest 20 runs" : "recent runs"}, oldest to newest. Estimates can differ from billing.</figcaption>
    <div className="usage-chart-body">
      <div className="usage-scale" aria-hidden="true">
        {tickLabels.map((tick) => <span key={tick} style={{ top: `${(yFor(tick) / plotH) * 100}%` }}>{money(tick)}</span>)}
      </div>
      <div className="usage-plot-wrap">
        <div className="usage-plot">
          <svg viewBox={`0 0 ${plotW} ${plotH}`} role="img" aria-label="Estimated spend for recent discovery runs">
            {grid.map((tick) => <line key={tick} x1="0" x2={plotW} y1={yFor(tick)} y2={yFor(tick)} />)}
            {showWarning && <line className="is-warning" x1="0" x2={plotW} y1={yFor(warning)} y2={yFor(warning)} />}
            {points.map((point, index) => {
              const amount = point.amount ?? 0;
              const barH = Math.max(baseline - yFor(amount), amount === 0 ? 2 : 3);
              const x = slot * index + (slot - barW) / 2;
              const labelX = x + barW / 2;
              return <g key={point.entry.id ?? index}>
                <title>{`${started(point.entry.startedAt)}: ${estimateLabel(point.entry)}`}</title>
                {point.kind === "missing"
                  ? <circle className="is-missing" cx={labelX} cy={baseline} r="5" />
                  : <rect className={`is-${point.kind}`} x={x} y={baseline - barH} width={barW} height={barH} rx="4" />}
              </g>;
            })}
          </svg>
          {emptyMessage && <p className="usage-empty">{emptyMessage}</p>}
        </div>
        {points.length > 0 && <div className="usage-axis" aria-hidden="true">
          {points.map((point, index) => <span key={point.entry.id ?? index}>{index % labelEvery === 0 || index === points.length - 1 ? labels[index] : ""}</span>)}
        </div>}
      </div>
    </div>
    {(priced.length > 0 || showWarning || points.some((point) => point.kind === "missing")) && <ul className="usage-legend">
      {priced.some((point) => point.kind === "estimate") && <li><i className="is-estimate" />Estimate</li>}
      {points.some((point) => point.kind === "partial") && <li><i className="is-partial" />Partial estimate</li>}
      {points.some((point) => point.kind === "missing") && <li><i className="is-missing" />No estimate</li>}
      {showWarning && <li><i className="is-warning" />Daily warning</li>}
    </ul>}
  </figure>;
}

function TokenShare({ entry, maxTokens }) {
  const input = entry.inputTokens ?? 0;
  const output = entry.outputTokens ?? 0;
  return <span className="token-share">
    <span className="token-bar" aria-hidden="true">
      <i className="is-input" style={{ width: `${(input / maxTokens) * 100}%` }} />
      <i className="is-output" style={{ width: `${(output / maxTokens) * 100}%` }} />
    </span>
    <span>{count(input)} in · {count(output)} out</span>
  </span>;
}

export function UsagePanel({ usageToday, runsPerDay = 0, dailyWarningUsd = 0, runs = [], summary = false }) {
  const usage = usageToday || {};
  const chart = <SpendChart runs={runs} warning={dailyWarningUsd} />;
  if (summary) {
    return <section className="workspace-card usage-panel" aria-labelledby="overview-usage-title">
      <h2 id="overview-usage-title">Usage</h2>
      {chart}
    </section>;
  }
  const maxTokens = Math.max(1, ...runs.map((entry) => (entry.inputTokens ?? 0) + (entry.outputTokens ?? 0)));
  return <section className="workspace-card usage-panel" aria-labelledby="discovery-usage-title">
    <h2 id="discovery-usage-title">Usage</h2>
    <div className="usage-meters">
      <RunQuota used={usage.runs ?? 0} limit={runsPerDay} />
      <SpendMeter usage={usage} warning={dailyWarningUsd} />
    </div>
    <h3>Spend by run</h3>
    {chart}
    {runs.length > 0 && <div className="table-wrap">
      <p id="usage-table-note">Blue marks input tokens and lighter blue marks output tokens. Screened out means leads removed before verification.</p>
      <table className="data-table usage-table" aria-describedby="usage-table-note">
        <thead>
          <tr>
            <th>Started</th>
            <th>Status</th>
            <th>Estimate</th>
            <th>Drafts</th>
            <th>Screened out</th>
            <th>Web tools</th>
            <th>Billable searches</th>
            <th>Tokens</th>
          </tr>
        </thead>
        <tbody>
          {runs.map((entry) => <tr key={entry.id}>
            <td>{started(entry.startedAt)}</td>
            <td><span className={`status-badge ${runTone(entry.status)}`}>{entry.status}</span></td>
            <td>{estimateLabel(entry)}</td>
            <td>{count(entry.candidatesCreated ?? 0)}</td>
            <td>{count(entry.skippedLeads ?? 0)}</td>
            <td>{count(entry.webSearchCalls ?? 0)}</td>
            <td>{entry.billableSearchCalls == null ? "Unavailable" : count(entry.billableSearchCalls)}</td>
            <td><TokenShare entry={entry} maxTokens={maxTokens} /></td>
          </tr>)}
        </tbody>
      </table>
    </div>}
  </section>;
}
