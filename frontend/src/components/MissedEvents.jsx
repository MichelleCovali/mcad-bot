import { useEffect, useState } from "react";

const PAGE_SIZE = 20;

function dateLabel(value) {
  const date = value && new Date(value);
  return date && !Number.isNaN(date.valueOf()) ? date.toLocaleString() : "Time unavailable";
}

// Show untrusted reports as text, never as links, embedded content or previews.
export function MissedEventRows({ items, onCopy }) {
  if (!items.length) return <p className="workspace-muted">No missed-event links have been saved on this page.</p>;
  return <ul className="missed-event-list" aria-label="Unverified submitted links">
    {items.map(item => <li key={item.id}>
      <div>
        <time dateTime={item.submittedAt}>{dateLabel(item.submittedAt)}</time>
        <code>{item.sourceUrl}</code>
      </div>
      <button type="button" className="secondary-action" onClick={() => onCopy(item.sourceUrl)}>Copy link</button>
    </li>)}
  </ul>;
}

export function MissedEvents({ client }) {
  const [offset, setOffset] = useState(0);
  const [attempt, setAttempt] = useState(0);
  const [page, setPage] = useState(null);
  const [error, setError] = useState("");
  const [copyMessage, setCopyMessage] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    client.missedEvents({ signal: controller.signal, limit: PAGE_SIZE, offset }).then(result => {
      if (!controller.signal.aborted) setPage(result);
    }).catch(failure => {
      if (!controller.signal.aborted) setError(failure.message);
    });
    return () => controller.abort();
  }, [client, offset, attempt]);

  function load(nextOffset) {
    setPage(null);
    setError("");
    setCopyMessage("");
    setOffset(nextOffset);
    setAttempt(value => value + 1);
  }

  async function copy(value) {
    setCopyMessage("");
    try {
      await navigator.clipboard.writeText(value);
      setCopyMessage("Link copied. Check the source manually before using it.");
    } catch {
      setCopyMessage("Could not copy automatically. Select and copy the displayed text.");
    }
  }

  return <section className="workspace-card telegram-section" aria-labelledby="missed-heading">
    <div className="telegram-row">
      <h2 id="missed-heading">Missed event links</h2>
      <button className="secondary-action" type="button" onClick={() => load(0)}>Refresh links</button>
    </div>
    <p className="admin-help">People can submit a link using Send missed events in Telegram. These are unverified leads, not incidents. Copy a link only when you want to inspect it manually. Viewing this list does not open links, run AI, create candidates, or publish reports.</p>
    {error && <p className="inline-error" role="alert">{error}</p>}
    {!page && !error && <p className="workspace-muted" role="status">Loading submitted links…</p>}
    {page && <>
      <p className="workspace-muted" role="status">{page.items.length ? `${page.offset + 1}–${page.offset + page.items.length} of ${page.total} links` : `${page.total} saved links`}</p>
      <MissedEventRows items={page.items} onCopy={copy} />
      <div className="admin-actions">
        <button type="button" className="secondary-action" disabled={!page.offset} onClick={() => load(Math.max(0, page.offset - PAGE_SIZE))}>Previous</button>
        <button type="button" className="secondary-action" disabled={page.offset + PAGE_SIZE >= page.total} onClick={() => load(page.offset + PAGE_SIZE)}>Next</button>
      </div>
    </>}
    {copyMessage && <p className="workspace-muted" role="status">{copyMessage}</p>}
  </section>;
}
