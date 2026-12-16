import { useEffect, useState } from "react";
import { safeReferenceUrl } from "../data/incidents.js";

const reasons = { relevant: "Relevant", duplicate: "Duplicate", old_news: "Old news",
  not_maritime: "Not maritime-related", incorrect_information: "Incorrect information", insufficient_evidence: "Insufficient evidence" };
const blank = { summary: "", discoveryInstructions: "", verificationInstructions: "" };
const date = (value) => value ? new Date(value).toLocaleDateString() : "—";
const label = (value) => reasons[value] || (value ?? "").replaceAll("_", " ");
const feedbackTone = { pending: "is-warning", confirmed: "is-success" };

function versionState(item, isActive) {
  if (isActive) return ["is-success", "Active"];
  if (item.lastActivatedAt) return ["is-neutral", "Previously active"];
  return ["is-info", "Draft"];
}

function FeedbackCard({ item, busy, onReview }) {
  const [notes, setNotes] = useState("");
  const source = safeReferenceUrl(item.sourceUrl);
  return <li className="feedback-row">
    <div className="feedback-head">
      <strong>{item.title}</strong>
      <span className={`status-badge ${feedbackTone[item.status] || "is-neutral"}`}>{item.status}</span>
    </div>
    <p className="feedback-meta">{[item.editorialDecision ? "Editorial rejection" : null, label(item.reason), date(item.createdAt)].filter(Boolean).join(" · ")}</p>
    {source && <a href={source} target="_blank" rel="noopener noreferrer">Open report source</a>}
    {item.comment && <p>{item.comment}</p>}
    {item.reviewNotes && <p className="feedback-meta">Reviewer notes: {item.reviewNotes}</p>}
    {item.status === "pending" && <form className="workspace-stack" onSubmit={(e) => {
      e.preventDefault();
      if (notes.trim()) onReview(item.id, { status: "confirmed", notes: notes.trim() });
    }}>
      <label>Verified facts for the regression case<textarea maxLength={2000} rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="For example: the report republishes the same incident from July 2024." /></label>
      <div className="admin-actions">
        <button className="primary-action" disabled={busy || !notes.trim()}>Confirm as test case</button>
        <button className="secondary-action" type="button" disabled={busy} onClick={() => onReview(item.id, { status: "dismissed", notes: notes.trim() })}>Dismiss</button>
      </div>
    </form>}
  </li>;
}

function VersionResults({ client, id }) {
  const [view, setView] = useState(null);
  const [error, setError] = useState("");
  return <div className="workspace-stack">
    <button className="secondary-action" type="button" onClick={async () => {
      setError("");
      try { setView((await client.versionResults(id)).items); }
      catch (failure) { setError(failure.message); }
    }}>View case results</button>
    {error && <p className="inline-error" role="alert">{error}</p>}
    {view && (view.length ? <ul className="workspace-rows workspace-feedback">
      {view.map((entry) => <li key={entry.caseId + ":" + entry.model}><strong>{entry.title}</strong><small>{entry.passed ? "Passed" : "Failed"} · {entry.expected === "other" ? "Rejection expected" : `${label(entry.expected)} expected`} · {label(entry.actual)} returned · {entry.model}</small><p>{entry.rationale}</p></li>)}
    </ul> : <p className="workspace-muted">No results yet.</p>)}
  </div>;
}
export function LearningPanel({ client }) {
  const [data, setData] = useState(null);
  const [draft, setDraft] = useState(blank);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    client.learning({ signal: controller.signal }).then(setData).catch((failure) => {
      if (!controller.signal.aborted) setError(failure.message);
    });
    return () => controller.abort();
  }, [client]);
  async function act(work, success) {
    if (busy) return;
    setBusy(true); setError(""); setMessage("");
    try {
      await work();
      setMessage(success);
      try { setData(await client.learning()); }
      catch (failure) { setError("The change was saved, but this view could not refresh. " + failure.message); }
    } catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }
  const active = data?.versions.find((item) => item.id === data.activeVersionId);
  return <div className="workspace-stack">
    {error && <p className="inline-error" role="alert">{error}</p>}
    {message && <p className="success-message" role="status">{message}</p>}
    {!data ? <p role="status">{error ? "Feedback is unavailable." : "Loading feedback and versions…"}</p> : <>
      <div className="summary-grid">
        <div className="summary-metric"><span>Awaiting review</span><strong>{data.pendingFeedbackCount}</strong></div>
        <div className="summary-metric"><span>Confirmed cases</span><strong>{data.regressionCaseCount}</strong></div>
        <div className="summary-metric">
          <span>Prompt in use</span>
          <strong className="metric-text">{active ? "Custom" : "Built-in"}</strong>
          {active?.summary && <span>{active.summary}</span>}
        </div>
      </div>
      <section className="workspace-card">
        <h2>Editorial feedback</h2>
        {!data.feedback.length ? <p className="empty-state">No editorial feedback yet.</p> : <ul className="workspace-rows workspace-feedback">
          {data.feedback.map((item) => <FeedbackCard key={item.id} item={item} busy={busy} onReview={(id, payload) => act(() => client.reviewFeedback(id, payload), payload.status === "confirmed" ? "Feedback confirmed and added to regression cases." : "Feedback dismissed.")} />)}
        </ul>}
      </section>
      <section className="workspace-card" id="prompt-draft">
        <h2>Prompt draft</h2>
        {!data.aiEnabled && <p className="status-callout is-warning"><span className="status-badge is-warning">Paused</span> Suggestions and evaluations are off. A draft can still be written here.</p>}
        <form className="workspace-stack" onSubmit={(e) => {
          e.preventDefault();
          act(async () => { await client.createVersion(draft); setDraft(blank); }, "Prompt draft saved.");
        }}>
          <label>What does this change fix?<input maxLength={500} required value={draft.summary} onChange={(e) => setDraft({ ...draft, summary: e.target.value })} /></label>
          <div className="incident-form-grid">
            <label>Discovery instructions<textarea rows={6} maxLength={1400} value={draft.discoveryInstructions} onChange={(e) => setDraft({ ...draft, discoveryInstructions: e.target.value })} /></label>
            <label>Verification instructions<textarea rows={6} maxLength={1400} value={draft.verificationInstructions} onChange={(e) => setDraft({ ...draft, verificationInstructions: e.target.value })} /></label>
          </div>
          <div className="admin-actions">
            <button className="primary-action" disabled={busy || !(draft.discoveryInstructions.trim() || draft.verificationInstructions.trim())}>Save new draft</button>
            <button type="button" className="secondary-action" disabled={busy || !data.aiEnabled || !data.regressionCaseCount} onClick={() => act(() => client.proposeVersion(), "AI suggestion saved as a draft for review.")}>Suggest an update with AI</button>
          </div>
        </form>
      </section>
      <section className="workspace-card">
        <h2>Versions</h2>
        {active && <div className="admin-actions"><button type="button" className="secondary-action" disabled={busy} onClick={() => act(() => client.restoreVersion(null), "Built-in prompt restored.")}>Restore built-in prompt</button></div>}
        {!data.versions.length && <p className="empty-state">No custom versions yet.</p>}
        {data.versions.map((item) => {
          const isActive = item.id === data.activeVersionId;
          const ready = data.regressionCaseCount > 0 && item.pendingCases === 0 && item.failedCases === 0 && item.passedCases === data.regressionCaseCount;
          const [tone, state] = versionState(item, isActive);
          return <article className="version-row" key={item.id}>
            <div className="feedback-head">
              <strong>{item.summary}</strong>
              <span className={`status-badge ${tone}`}>{state}</span>
            </div>
            <p className="feedback-meta">{item.createdByAI ? "AI suggestion" : "Manual"} · {date(item.createdAt)} · {item.passedCases} passed · {item.failedCases} failed · {item.pendingCases} pending</p>
            <details><summary>Instructions and case results</summary>
              <h3>Discovery</h3><pre className="workspace-prompt">{item.discoveryInstructions || "No additions"}</pre>
              <h3>Verification</h3><pre className="workspace-prompt">{item.verificationInstructions || "No additions"}</pre>
              <VersionResults client={client} id={item.id} />
            </details>
            <div className="admin-actions">
              <button className="secondary-action" type="button" disabled={busy || !data.aiEnabled || !item.pendingCases} onClick={() => act(() => client.evaluateVersion(item.id), "Regression results recorded.")}>Evaluate next cases</button>
              <button className="secondary-action" type="button" disabled={busy} onClick={() => {
                setDraft({ summary: item.summary, discoveryInstructions: item.discoveryInstructions, verificationInstructions: item.verificationInstructions });
                document.querySelector("#prompt-draft input")?.focus();
              }}>Use as new draft</button>
              {!isActive && <button className="primary-action" type="button" disabled={busy || !ready} onClick={() => act(() => client.activateVersion(item.id), "Prompt version activated for future searches.")}>Activate version</button>}
              {!isActive && item.lastActivatedAt && <button className="secondary-action" type="button" disabled={busy} onClick={() => act(() => client.restoreVersion(item.id), "Previous prompt version restored.")}>Roll back to this version</button>}
            </div>
          </article>;
        })}
      </section>
    </>}
  </div>;
}
