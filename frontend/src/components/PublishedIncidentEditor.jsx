import { useEffect, useState } from "react";
import { UPDATE_TEXT_FIELDS } from "../data/incidentUpdates.js";
import { IncidentRevisionHistory } from "./IncidentRevisionHistory.jsx";

function RecordEditor({ client, id, onSaved, onDirty }) {
  const [record, setRecord] = useState(null);
  const [field, setField] = useState("summary");
  const [draft, setDraft] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [stale, setStale] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    client.incident(id, { signal: controller.signal }).then((result) => {
      if (controller.signal.aborted) return;
      setRecord(result);
      setDraft(result.summary || "");
    }).catch((failure) => { if (!controller.signal.aborted) setError(failure.message); });
    return () => controller.abort();
  }, [client, id, attempt]);

  const changed = Boolean(record && draft.trim() !== (record[field] || ""));
  useEffect(() => { onDirty(changed); }, [changed, onDirty]);

  async function save(event) {
    event.preventDefault();
    if (busy || stale || !confirmed) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await client.saveIncident(id, {
        reviewVersion: record.reviewVersion, [field]: draft, independentSourcesConfirmed: true,
      });
      setRecord(result);
      setDraft(result[field] || "");
      setConfirmed(false);
      setMessage("Edit saved. You can see it in the history below.");
      onSaved(result);
    } catch (failure) {
      setError(failure.message);
      if (failure.code === "stale_target") {
        setStale(true);
        setConfirmed(false);
      }
    } finally { setBusy(false); }
  }

  async function compare() {
    setBusy(true);
    try {
      setRecord(await client.incident(id));
      setStale(false);
      setError("");
      setMessage("Latest version loaded. Compare the saved value with your draft before saving.");
    } catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }
  if (!record) return error ? <div role="alert">{error} <button type="button" onClick={() => {
    setError(""); setAttempt(attempt + 1);
  }}>Retry loading incident</button></div> : <p role="status">Loading incident…</p>;
  const references = [...new Set([record.sourceUrl, ...record.sources.map((s) => s.url)].filter(Boolean))];
  return <section className="workspace-card incident-editor">
    <h2>{record.title}</h2>
    <form onSubmit={save}>
      <fieldset disabled={busy}>
        <label>Field to edit<select value={field} disabled={changed || stale} onChange={(event) => {
          const key = event.target.value;
          setField(key); setDraft(record[key] || ""); setConfirmed(false); setMessage(""); setError("");
        }}>{UPDATE_TEXT_FIELDS.map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
        <div className="edit-comparison">
          <div><strong>Saved value</strong><p>{record[field] || "Not recorded"}</p></div>
          <label>Your draft<textarea rows={5} value={draft} onChange={(event) => {
            setDraft(event.target.value); setConfirmed(false); setMessage("");
          }} /></label>
        </div>
        <details><summary>Supporting sources ({references.length})</summary>
          <ul>{references.map((url) => <li key={url}><a href={url} target="_blank" rel="noreferrer">{url}</a></li>)}</ul>
        </details>
        <label><input type="checkbox" checked={confirmed} disabled={!changed || stale}
          onChange={(event) => setConfirmed(event.target.checked)} /> I checked two independent sources that support this edit.</label>
        {error && <p className="inline-error" role="alert">{error}</p>}
        {stale ? <button className="primary-action" type="button" onClick={compare}>Compare with latest version</button> :
          <button className="primary-action" disabled={!changed || !confirmed} type="submit">Save edit</button>}
        {changed && <button className="secondary-action" type="button" onClick={() => {
          setDraft(record[field] || ""); setConfirmed(false); setMessage("");
        }}>Discard draft</button>}
      </fieldset>
    </form>
    <p role="status">{message}</p>
    <h3>Edit history</h3>
    <IncidentRevisionHistory key={record.reviewVersion} client={client} incidentId={id} />
  </section>;
}

export function PublishedIncidentEditor({ client }) {
  const [items, setItems] = useState(null);
  const [id, setId] = useState("");
  const [dirty, setDirty] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    client.incidents({ signal: controller.signal }).then((rows) => {
      if (!controller.signal.aborted) setItems(rows);
    }).catch((failure) => { if (!controller.signal.aborted) setError(failure.message); });
    return () => controller.abort();
  }, [client, attempt]);
  return <div className="workspace-stack">
    <section className="workspace-card incident-editor">
      {error ? <p role="alert">{error} <button type="button" onClick={() => {
        setError(""); setAttempt(attempt + 1);
      }}>Retry</button></p> : items === null ? <p role="status">Loading published incidents…</p> :
        items.length === 0 ? <p>No published incidents yet.</p> :
          <label>Choose an incident<select value={id} onChange={(event) => {
            if (!dirty || window.confirm("Discard your draft and open another incident?")) setId(event.target.value);
          }}>
            <option value="">Select a record…</option>
            {items.map((item) => <option key={item.id} value={item.id}>{item.title}{item.year ? ` (${item.year})` : ""}</option>)}
          </select></label>}
    </section>
    {id && <RecordEditor key={id} id={id} client={client} onDirty={setDirty} onSaved={(result) =>
      setItems((rows) => rows.map((row) => row.id === id ? result : row))} />}
  </div>;
}
