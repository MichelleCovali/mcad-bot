import { useEffect, useMemo, useRef, useState } from "react";
import { createIncidentSearchIndex, searchIncidentIndex } from "../data/incidentSearch.js";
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
  if (!record) return error ? <div className="inline-error" role="alert">{error} <button className="secondary-action" type="button" onClick={() => {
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

const PAGE_SIZE = 6;

function IncidentPicker({ items, selectedId, choose }) {
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);
  const [open, setOpen] = useState(true);
  const toggle = useRef(null);
  const search = useRef(null);
  const index = useMemo(() => createIncidentSearchIndex(items), [items]);
  const matches = useMemo(() => searchIncidentIndex(index, query, {}), [index, query]);
  const pages = Math.ceil(matches.length / PAGE_SIZE);
  const current = Math.min(page, Math.max(0, pages - 1));
  const start = current * PAGE_SIZE;
  const selected = items.find((item) => item.id === selectedId);
  useEffect(() => { if (open && selectedId) search.current?.focus(); }, [open, selectedId]);

  return <>
    {selected && <button className="secondary-action" ref={toggle} type="button" aria-expanded={open}
      onClick={() => setOpen(!open)}>{open ? "Close search" : "Choose another incident"}</button>}
    {open && <>
      <label>Find an incident<input type="search" ref={search} value={query}
        placeholder="Search title, year, country or reference" onChange={(event) => {
          setQuery(event.target.value); setPage(0);
        }} /></label>
      <p role="status">{matches.length
        ? `Showing ${start + 1}–${Math.min(start + PAGE_SIZE, matches.length)} of ${matches.length} incidents`
        : "No incidents match your search."}</p>
      {!matches.length && <button type="button" className="secondary-action" onClick={() => {
        setQuery(""); setPage(0); search.current?.focus();
      }}>Clear search</button>}
      <ul className="incident-picker-results">
        {matches.slice(start, start + PAGE_SIZE).map((item) => <li key={item.id}>
          <button type="button" aria-current={item.id === selectedId ? "true" : undefined} onClick={() => {
            if (choose(item.id)) {
              setOpen(false);
              requestAnimationFrame(() => toggle.current?.focus());
            }
          }}>
            <strong>{item.title}</strong>
            <span>{[item.year, item.locationName || item.incidentCountry, item.referenceNumber, item.victimIdentity]
              .filter(Boolean).join(" · ")}</span>
          </button>
        </li>)}
      </ul>
      {pages > 1 && <nav aria-label="Incident search pages">
        <button className="secondary-action" type="button" disabled={!current}
          onClick={() => setPage(current - 1)}>Previous</button>
        <button className="secondary-action" type="button" disabled={current + 1 === pages}
          onClick={() => setPage(current + 1)}>Next</button>
      </nav>}
    </>}
  </>;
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
    {error ? <p className="inline-error" role="alert">{error} <button className="secondary-action" type="button" onClick={() => {
      setError(""); setAttempt(attempt + 1);
    }}>Retry</button></p> : items === null ? <p role="status">Loading published incidents…</p> :
      items.length === 0 ? <p className="empty-state">No published incidents yet.</p> :
        <section className="workspace-card incident-editor">
          <IncidentPicker items={items} selectedId={id} choose={(next) => {
            if (next !== id && dirty && !window.confirm("Discard your draft and open another incident?")) return false;
            setId(next);
            return true;
          }} />
        </section>}
    {id && <RecordEditor key={id} id={id} client={client} onDirty={setDirty} onSaved={(result) =>
      setItems((rows) => rows.map((row) => row.id === id ? result : row))} />}
  </div>;
}
