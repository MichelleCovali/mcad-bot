import { useEffect, useState } from "react";

export function TelegramConnectionDetails({ status }) {
  const configured = status.configured;
  return <>
    <div className="monitor-status-panel">
      <p className="monitor-eyebrow">Bot configuration</p>
      <h3>{configured ? "Bot token configured" : "Bot not configured"}</h3>
      <p>{configured ? "A token is present on the server. Send a test message to check whether Telegram accepts it." : "An administrator must configure TELEGRAM_BOT_TOKEN on the server before messages can be sent."}</p>
    </div>
    <div className="telegram-purpose-grid">
      <section className="workspace-card"><h3>1. Subscriber notifications</h3>
        <p>Subscribers can receive published incident alerts. When no editorial review destination is active, eligible draft alerts may also go to subscribers. Subscribing does not grant editorial review access.</p>
        <strong className="telegram-count">{status.activeSubscribers ?? "—"}</strong><p className="workspace-muted">Active subscribers</p>
        <p className="admin-help">Subscribe with <code>/subscribe</code> or stop notifications with <code>/unsubscribe</code> in Telegram.</p>
      </section>
      <section className="workspace-card"><h3>2. Editorial review chat</h3>
        <p className="monitor-badge" data-state={status.reviewConfigured ? "ready" : "unavailable"}>{status.reviewConfigured ? "Review configured and workers enabled" : "Review not enabled or not fully configured"}</p>
        <p>A private chat or internal group receives eligible drafts. Authorized editors can accept or reject reports; evidence and review rules still apply.</p>
        <p className="admin-help">Review access is separate from the subscriber list and is managed on the server.</p>
      </section>
      <section className="workspace-card"><h3>3. Test message destination</h3>
        <p className="monitor-badge" data-state={status.testChatConfigured ? "ready" : "unavailable"}>{status.testChatConfigured ? "Test chat ID configured" : "Test chat ID missing"}</p>
        <p>The test button sends one labelled message to the chat configured by <code>TELEGRAM_CHAT_ID</code>. This chat can also be an initial subscriber; it is not necessarily the editorial review chat.</p>
      </section>
    </div>
    <div className="monitor-latest"><strong>{status.pendingDeliveries ?? "—"} pending deliveries</strong><p className="admin-help">Combined incident and candidate messages waiting, retrying or being sent. This is not a count of failed messages or incidents.</p></div>
  </>;
}

export function TelegramSettings({ client }) {
  const [status, setStatus] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    client.telegramStatus({ signal: controller.signal }).then(result => {
      if (!controller.signal.aborted) setStatus(result);
    }).catch((failure) => {
      if (!controller.signal.aborted) setError(failure.message);
    });
    return () => controller.abort();
  }, [client]);
  async function refresh() {
    if (busy) return;
    setBusy(true); setError("");
    try { setStatus(await client.telegramStatus()); }
    catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }
  async function sendTest() {
    if (busy || !status?.configured || !status?.testChatConfigured) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await client.testTelegram();
      setMessage("Telegram accepted the test message. Check the configured test chat to confirm receipt. No AI search or incident publication was started.");
    } catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }
  return <section className="workspace-card telegram-settings">
    <h2>Telegram notifications</h2>
    <p className="admin-help">See where messages go, who can review incidents and whether the bot is ready for a connection test.</p>
    {error && <p className="inline-error" role="alert">{error}</p>}
    {status ? <TelegramConnectionDetails status={status} /> : <p role="status">{error ? "Telegram status unavailable. Retry the connection below." : "Loading Telegram configuration…"}</p>}
    <div className="telegram-test-panel">
      <h3>Test the bot</h3>
      <p>This sends a real test message to the configured test chat only. It does not notify every subscriber, run AI or publish an incident. Tests are limited to one per minute.</p>
      {status && (!status.configured || !status.testChatConfigured) && <p className="admin-help">Test unavailable: configure { !status.configured && !status.testChatConfigured ? "the bot token and test chat ID" : !status.configured ? "the bot token" : "the test chat ID"} on the server first.</p>}
      <div className="monitor-controls">
        <button type="button" className="primary-action" onClick={sendTest} disabled={busy || !status?.configured || !status?.testChatConfigured}>{busy ? "Please wait…" : "Send test message"}</button>
        <button type="button" className="secondary-action" onClick={refresh} disabled={busy}>Refresh status</button>
      </div>
      {message && <p className="success-message" role="status">{message}</p>}
    </div>
    <details className="workspace-disclosure workspace-card">
      <summary>Administrator setup instructions</summary>
      <p className="admin-help">These values are managed in the local root .env file or the deployment environment. This page cannot change them. Restart the server after editing; never share the bot token.</p>
      <dl className="telegram-config-list">
        <dt><code>TELEGRAM_BOT_TOKEN</code></dt><dd>Bot credential from BotFather.</dd>
        <dt><code>TELEGRAM_CHAT_ID</code></dt><dd>Test destination and optional initial subscriber chat.</dd>
        <dt><code>TELEGRAM_REVIEW_CHAT_ID</code></dt><dd>Private editorial review chat or internal group.</dd>
        <dt><code>TELEGRAM_REVIEWER_IDS</code></dt><dd>Comma-separated numeric Telegram user IDs allowed to review.</dd>
        <dt><code>ENABLE_BACKGROUND_WORKERS</code> and <code>ENABLE_TELEGRAM_POLLING</code></dt><dd>Both must be enabled for Telegram editorial review. Add the bot to the review chat and grant appropriate access.</dd>
      </dl>
    </details>
  </section>;
}
