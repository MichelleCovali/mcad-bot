import { useEffect, useState } from "react";
import { MissedEvents } from "./MissedEvents.jsx";

const MAX_USERS = 500;

export function isTelegramUserId(id) {
  return typeof id === "string" && /^[1-9][0-9]{0,15}$/.test(id) && Number(id) <= 4503599627370495;
}

export function telegramEditorPreview(access, ids) {
  const saved = new Set(access.allowedUserIds);
  const subscribers = new Set(access.subscribedChatIds);
  const listed = new Set(ids.filter(isTelegramUserId));
  return {
    active: [...listed].filter(id => subscribers.has(id)).length,
    added: [...listed].filter(id => !saved.has(id)),
    removed: [...saved].filter(id => !listed.has(id)),
  };
}

export function TelegramAccess({ access, activeSubscribers, reviewListedUsers = false, reviewConfigured, client, onSaved, onReload }) {
  const [restricted, setRestricted] = useState(access.restricted);
  const [ids, setIds] = useState(access.allowedUserIds);
  const [input, setInput] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [stale, setStale] = useState(false);
  const [saved, setSaved] = useState(false);
  const [confirmed, setConfirmed] = useState(false);

  const allowed = new Set(ids);
  const subscribers = new Set(access.subscribedChatIds);
  const others = access.subscribedChatIds.filter(id => !allowed.has(id));
  const eligible = restricted ? ids.filter(id => subscribers.has(id)).length : activeSubscribers;
  const changed = restricted !== access.restricted || ids.length !== access.allowedUserIds.length
    || access.allowedUserIds.some(id => !allowed.has(id));
  const editors = reviewListedUsers ? telegramEditorPreview(access, ids) : null;
  const needsConfirmation = editors?.added.length > 0;
  const canSave = changed && !busy && !stale && !input.trim() && (!needsConfirmation || confirmed);
  const full = ids.length >= MAX_USERS;
  const pendingId = input.trim();
  const invalid = !pendingId ? "" : !isTelegramUserId(pendingId)
    ? "Enter the positive number from /id without spaces, signs or leading zeros."
    : allowed.has(pendingId) ? "This ID is already on the list." : "";

  function edit() {
    setError("");
    setSaved(false);
    setConfirmed(false);
  }

  function add(id) {
    if (busy || stale || full || !isTelegramUserId(id) || allowed.has(id)) return;
    edit();
    setIds([...ids, id]);
    if (pendingId === id) setInput("");
  }

  async function save() {
    if (!canSave) return;
    edit();
    setBusy(true);
    try {
      const updated = await client.saveTelegramAccess({ restricted, allowedUserIds: ids, revision: access.revision,
        confirmEditors: needsConfirmation && confirmed });
      setRestricted(updated.restricted);
      setIds(updated.allowedUserIds);
      onSaved(updated);
      setSaved(true);
    } catch (failure) {
      if (failure.status === 409) setStale(true);
      else setError(failure.message);
    } finally { setBusy(false); }
  }

  return <section className="workspace-card telegram-section telegram-access" aria-labelledby="telegram-access-heading">
    <div className="telegram-row">
      <h2 id="telegram-access-heading">{editors ? "Editors and subscribers" : "Subscriber access"}</h2>
      <span className="workspace-muted">{changed ? "Unsaved changes" : "Saved settings"}</span>
    </div>
    <fieldset disabled={busy || stale}>
      <label className="monitor-toggle telegram-switch">
        <input type="checkbox" checked={restricted} onChange={event => {
          edit();
          setRestricted(event.target.checked);
        }} />
        {editors ? "Limit publication alerts to listed users" : "Only send alerts to allowed user IDs"}
      </label>
      <div className={`status-callout ${restricted && !eligible ? "is-warning" : "is-neutral"}`} role="status">
        <div>
          <strong>{changed ? "After saving" : "Current access"} · {restricted ? "Restricted" : "Open"} · {eligible} of {activeSubscribers} eligible{editors && " for publication alerts"}</strong>
          {editors && <p>{reviewConfigured
            ? <><strong>{editors.active} active {editors.active === 1 ? "editor" : "editors"}</strong> · Only listed users who subscribe in a private chat can review drafts.</>
            : <><strong>Telegram review unavailable</strong> · {editors.active} listed {editors.active === 1 ? "subscriber" : "subscribers"} will qualify when review is enabled.</>}</p>}
          <p>{!restricted ? (editors ? "Anyone can subscribe. Unlisted subscribers receive only published incidents." : "Anyone can subscribe. You can prepare a list before turning on restrictions.")
            : !eligible ? "No current subscribers will receive alerts. An empty list pauses all subscriber alerts."
              : "Only listed subscribers can receive alerts. Groups and channels are excluded."}</p>
        </div>
      </div>
      {editors && <p id="telegram-editor-rights" className="admin-help">
        <strong>Editors can publish incidents.</strong> Once subscribed, listed users can accept or reject drafts even in open mode. Accept publishes an eligible report.
      </p>}
      <p className="admin-help">Users can find their number with <code>/id</code> in a private chat, then use <code>/subscribe</code> or <code>/unsubscribe</code>.</p>
      <form className="workspace-inline-form" onSubmit={event => { event.preventDefault(); add(pendingId); }}>
        <label>{editors ? "Editor’s Telegram user ID" : "Telegram user ID"}
          <input type="text" inputMode="numeric" placeholder="Enter a numeric ID" autoComplete="off" disabled={full && !pendingId}
            value={input} aria-invalid={Boolean(invalid)} aria-describedby={editors ? "telegram-editor-rights telegram-id-note" : "telegram-id-note"}
            onChange={event => { edit(); setInput(event.target.value); }} />
        </label>
        <button type="submit" className="secondary-action" disabled={full || !pendingId || Boolean(invalid)}>{editors ? "Add editor" : "Add ID"}</button>
      </form>
      <p id="telegram-id-note" className="workspace-muted" role="status">
        {full ? "The list is full. Remove an ID before adding another." : invalid || (pendingId ? "Add this ID or clear the field before saving." : "")}
      </p>
      <div className="telegram-lists">
        <div>
          <h4>{editors ? "Editor IDs" : "Allowed IDs"} · {ids.length} of {MAX_USERS}</h4>
          {ids.length === 0 ? <p className="workspace-muted">Add a user ID or choose an existing subscriber.</p> :
            <ul aria-label={editors ? "Editor IDs" : "Allowed user IDs"}>{ids.map(id => <li className="telegram-row" key={id}>
              <span><code>{id}</code><small>{editors?.added.includes(id) && "New · "}{subscribers.has(id) ? "Subscribed" : "Not subscribed"}</small></span>
              <button type="button" className="secondary-action tertiary-action" aria-label={`Remove ${editors ? "editor " : ""}${id}`}
                onClick={() => { edit(); setIds(ids.filter(item => item !== id)); }}>Remove</button>
            </li>)}</ul>}
        </div>
        <div>
          <h4>Subscribers outside the list · {others.length}</h4>
          {others.length === 0 ? <p className="workspace-muted">No other subscribers.</p> :
            <ul aria-label="Subscribers outside the list">{others.map(id => <li className="telegram-row" key={id}>
              <code>{id}</code>
              {isTelegramUserId(id)
                ? <button type="button" className="secondary-action tertiary-action" disabled={full}
                    aria-label={editors ? `Add editor ${id}` : `Add subscriber ${id}`} onClick={() => add(id)}>{editors ? "Add editor" : "Add to list"}</button>
                : <small>Personal IDs only</small>}
            </li>)}</ul>}
        </div>
      </div>
      {needsConfirmation && <label className="monitor-toggle telegram-switch">
        <input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} />
        I authorise {editors.added.length === 1 ? "this new editor" : `these ${editors.added.length} new editors`} to publish eligible incidents once subscribed.
      </label>}
    </fieldset>
    {editors && <p className="admin-help">
      {editors.removed.length > 0
        ? <strong>Saving revokes review rights for {editors.removed.length} removed {editors.removed.length === 1 ? "ID" : "IDs"}. </strong>
        : "Removing an ID revokes review rights. "}
      Saving keeps subscriptions unchanged and sends no past alerts.
    </p>}
    {restricted && changed && access.subscribedChatIds.some(id => !allowed.has(id) && (!access.restricted || access.allowedUserIds.includes(id)))
      ? <p className="admin-help">Saving will cancel unsent alerts for excluded subscribers. Their subscriptions will stay on file.</p>
      : !editors && <p className="admin-help">Adding an ID does not subscribe the user or grant review permissions.</p>}
    {error && <p className="inline-error" role="alert">{error}</p>}
    {stale && <p className="inline-error" role="alert">Another administrator changed access. Reload the latest list and reapply your changes.</p>}
    {saved && <p className="success-message" role="status">Telegram access saved.</p>}
    <div className="admin-actions">
      <button type="button" className="primary-action" disabled={!canSave} onClick={save}>
        {busy ? "Saving…" : needsConfirmation ? "Save editor access" : "Save access"}
      </button>
      <button type="button" className="secondary-action" disabled={busy} onClick={onReload}>
        {stale || changed || pendingId ? "Discard edits and reload" : "Refresh subscribers"}
      </button>
    </div>
  </section>;
}

export function DeliveryHistory({ history }) {
  const last = history.lastSentAt ? new Date(history.lastSentAt) : null;
  return <section className="workspace-card telegram-section">
    <h2>Delivery history</h2>
    <dl className="telegram-totals">
      <div><dt>Sent</dt><dd>{history.sent}</dd></div>
      <div><dt>Retrying</dt><dd>{history.retry}</dd></div>
      <div><dt>Failed</dt><dd>{history.failed}</dd></div>
    </dl>
    <p className="admin-help">{last && Number.isFinite(last.getTime())
      ? <>Last accepted by Telegram <time dateTime={history.lastSentAt}>{last.toLocaleString()}</time>.</>
      : "No recorded successful alerts yet."} Counts include draft and publication alerts, excluding tests.</p>
  </section>;
}

// These are descriptions of server configuration, not a notification settings editor.
export function NotificationRouting({ status }) {
  const format = status.messageFormat === "link" ? "Source link" : status.messageFormat === "rich" ? "Incident details" : "Not reported";
  const editorMode = status.reviewConfigured ? (status.reviewListedUsers ? "Listed editors" : "Private review chat") : "Web review only";
  return <section className="workspace-card telegram-section" aria-labelledby="telegram-routing-heading">
    <h2 id="telegram-routing-heading">Who receives which alerts?</h2>
    <dl className="notification-routing">
      <div>
        <dt>Subscribers <span className="status-badge is-neutral">{format}</span></dt>
        <dd>{status.reviewConfigured
          ? "Eligible subscribers receive published incident alerts after a human approves a draft."
          : "Eligible subscribers may also receive early alerts for independently supported new AI reports. Web review is still required."}
          {" "}A report already sent to a recipient is not sent again on publication.</dd>
      </div>
      <div>
        <dt>Editorial review <span className={`status-badge ${status.reviewConfigured ? "is-success" : "is-neutral"}`}>{editorMode}</span></dt>
        <dd>{status.reviewConfigured
          ? status.reviewListedUsers
            ? "Listed, subscribed editors receive private review cards. Only authorized editors can accept, reject or apply an eligible update."
            : "Drafts go to the configured private review chat. Only authorized editors can accept, reject or apply an eligible update."
          : "Review drafts in the web queue. Telegram review requires the server's review configuration, bot, background workers and polling."}
          {" "}Publication requires two independent sources. Uncertain or related drafts can require further web review.</dd>
      </div>
      <div>
        <dt>Test destination <span className={`status-badge ${status.testChatConfigured ? "is-success" : "is-warning"}`}>{status.testChatConfigured ? "Configured" : "Missing"}</span></dt>
        <dd>The test sends one labelled message to the server's configured test chat. It is not a subscriber broadcast or an editorial decision.</dd>
      </div>
    </dl>
    {status.deliveryEnabled === false && <p className="admin-help">Automatic delivery is disabled on this server. A single-chat connection test can still work.</p>}
    <details className="workspace-disclosure">
      <summary>Server configuration</summary>
      <p className="admin-help">Set <code>TELEGRAM_MESSAGE_FORMAT</code> to <code>link</code> or <code>rich</code> on the server. These are alternative formats, not two alerts. <code>TELEGRAM_CHAT_ID</code> is the test destination and may also seed a subscriber. For editorial review, use <code>TELEGRAM_REVIEW_LISTED_USERS</code> or the private review chat and reviewer IDs. Restart the backend after changes; never share the bot token.</p>
    </details>
  </section>;
}

export function TelegramSettings({ client }) {
  const [status, setStatus] = useState(null);
  const [bot, setBot] = useState(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [testError, setTestError] = useState("");
  const [sent, setSent] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    client.telegramStatus({ signal: controller.signal }).then(result => {
      if (!controller.signal.aborted) setStatus(result);
    }).catch(failure => {
      if (!controller.signal.aborted) setError(failure.message);
    });
    return () => controller.abort();
  }, [client, attempt]);

  function reload() {
    setError("");
    setTestError("");
    setStatus(null);
    setSent(false);
    setAttempt(attempt + 1);
  }

  async function run(action) {
    if (busy) return;
    setBusy(action);
    try {
      if (action === "check") {
        setError("");
        setBot(null);
        setBot(await client.checkTelegram());
      } else if (action === "test") {
        setTestError("");
        setSent(false);
        await client.testTelegram();
        setSent(true);
      }
    } catch (failure) {
      if (action === "test") setTestError(failure.message);
      else setError(failure.message);
    }
    finally { setBusy(""); }
  }

  async function saved(access) {
    setStatus(previous => previous && { ...previous, access, activeSubscribers: access.subscribedChatIds.length });
    try {
      const updated = await client.telegramStatus();
      setStatus(previous => previous?.access?.revision === access.revision
        ? { ...previous, pendingDeliveries: updated.pendingDeliveries, deliveryHistory: updated.deliveryHistory } : previous);
    } catch { /* The policy is saved. The next refresh will update queue counts. */ }
  }

  return <div className="workspace-stack telegram-settings">
    {error && <p className="inline-error" role="alert">{error}</p>}
    {!status && (error ? <button className="secondary-action" type="button" onClick={reload}>Retry</button>
      : <p className="workspace-muted" role="status">Loading Telegram settings…</p>)}
    {status && <>
      <section className="workspace-card telegram-connection" aria-label="Bot connection">
        <div className="telegram-bot">
          <svg width="40" height="40" viewBox="0 0 40 40" aria-hidden="true">
            <circle cx="20" cy="20" r="20" fill="var(--primary-light)" />
            <path d="M30 10L10 19l8 3 3 8 9-20ZM18 22l12-12" fill="none" stroke="var(--primary)" strokeWidth="2" strokeLinejoin="round" />
          </svg>
          <div>
            <h2>{bot ? `@${bot.username}` : "Notification bot"}</h2>
            <span className="workspace-muted">{bot ? "Identity verified" : status.configured ? "Token configured" : "Token missing"}</span>
          </div>
        </div>
        <dl>
          <div><dt>Polling</dt><dd className={`status-badge ${status.pollingEnabled && !bot?.webhookConfigured ? "is-success" : "is-warning"}`}>
            {bot?.webhookConfigured ? "Blocked" : status.pollingEnabled ? "Enabled" : "Disabled"}
          </dd></div>
          <div><dt>Delivery worker</dt><dd className={`status-badge ${status.deliveryEnabled ? "is-success" : "is-neutral"}`}>{status.deliveryEnabled == null ? "Not reported" : status.deliveryEnabled ? "Enabled" : "Disabled"}</dd></div>
          <div><dt>Subscriptions</dt><dd>{status.activeSubscribers}</dd></div>
          <div><dt>Pending alerts</dt><dd>{status.pendingDeliveries}</dd></div>
        </dl>
        <button type="button" className="secondary-action" title="Check bot identity without sending a message" onClick={() => run("check")} disabled={Boolean(busy) || !status.configured}>
          {busy === "check" ? "Checking…" : "Check bot"}
        </button>
        {bot && <p className={bot.webhookConfigured ? "status-callout is-warning" : "workspace-muted"} role="status">
          {bot.webhookConfigured ? "A webhook is active. MCAD cannot poll for commands until it is removed." : "Telegram responded. No webhook is configured."}
          {" "}{bot.pendingUpdates} pending updates. This check sends no messages.
        </p>}
      </section>
      <div className="telegram-layout">
        {status.access ? <TelegramAccess access={status.access} activeSubscribers={status.activeSubscribers} client={client}
          reviewListedUsers={status.reviewListedUsers} reviewConfigured={status.reviewConfigured} onSaved={saved} onReload={reload} />
          : <p className="workspace-card workspace-muted">Access settings are unavailable on this server.</p>}
        <div className="workspace-stack telegram-tools">
          {status.deliveryHistory && <DeliveryHistory history={status.deliveryHistory} />}
          <NotificationRouting status={status} />
          <section className="workspace-card telegram-section" aria-labelledby="telegram-test-heading">
            <h2 id="telegram-test-heading">Test notification</h2>
            <p className="admin-help">{status.testChatConfigured
              ? "Send one message to the configured test chat only. No AI search or publication. Limited to one test per minute."
              : "Configure the test chat ID on the server to send a separate test message."}</p>
            {testError && <p className="inline-error" role="alert">{testError}</p>}
            {sent && <p className="success-message" role="status">Telegram accepted the test message. Check the configured test chat to confirm receipt.</p>}
            <button type="button" className="secondary-action" onClick={() => run("test")} disabled={Boolean(busy) || !status.configured || !status.testChatConfigured}>
              {busy === "test" ? "Sending test…" : "Send test message"}
            </button>
          </section>
        </div>
      </div>
      <MissedEvents client={client} />
    </>}
  </div>;
}
