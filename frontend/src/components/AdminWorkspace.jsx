import { useEffect, useMemo, useState } from "react";
import { createWorkspaceClient } from "../data/incidents.js";
import { PublishedIncidentEditor } from "./PublishedIncidentEditor.jsx";
import { AdminPanel } from "./AdminPanel.jsx";
import { AIMonitorSettings } from "./AIMonitorSettings.jsx";
import { TelegramSettings } from "./TelegramSettings.jsx";
import { LearningPanel } from "./LearningPanel.jsx";
import { UsagePanel } from "./UsagePanel.jsx";
import "./admin-workspace.css";

const navigation = [
  ["Incidents", [
    ["overview", "Overview", "dashboard"],
    ["review", "Review queue", "inbox"],
    ["incidents", "Published incidents", "database"],
  ]],
  ["AI", [
    ["monitor", "AI discovery", "radar"],
    ["learning", "Feedback and prompts", "message"],
  ]],
  ["Administration", [
    ["telegram", "Telegram", "telegram"],
    ["team", "Team access", "users"],
  ]],
];

const formatDate = (value) => value ? new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value)) : "—";
const explorerUrl = import.meta.env.VITE_PUBLIC_ORIGIN || "/";

function SummaryMetric({ label, value, text = false }) {
  return <div className="summary-metric"><span>{label}</span><strong className={text ? "metric-text" : undefined}>{value}</strong></div>;
}

function Brand({ caption, className = "admin-brand" }) {
  return <div className={className}>
    <span><strong>MCAD</strong><small>{caption}</small></span>
  </div>;
}

function Icon({ name }) {
  const paths = {
    dashboard: "M4 4h6v6H4zM14 4h6v4h-6zM14 12h6v8h-6zM4 14h6v6H4z",
    inbox: "M3 5h18v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM3 13h5l2 2h4l2-2h5",
    database: "M12 3c5 0 8 1.3 8 3s-3 3-8 3-8-1.3-8-3 3-3 8-3zM4 6v6c0 1.7 3 3 8 3s8-1.3 8-3V6M4 12v6c0 1.7 3 3 8 3s8-1.3 8-3v-6",
    radar: "M12 12l5-5M12 3a9 9 0 1 0 9 9M12 8a4 4 0 1 0 4 4",
    telegram: "M21 3L3 10.5l7 3L13 21l8-18zM10 13.5L21 3",
    message: "M5 5h14v10H8l-3 3z",
    users: "M9 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM3 19a6 6 0 0 1 12 0M16 8a2.5 2.5 0 1 1 0 5M17 19a6 6 0 0 0-3-5.2",
  };
  return <svg className="nav-icon" viewBox="0 0 24 24" aria-hidden="true"><path d={paths[name]} /></svg>;
}

function SignIn({ client, inviteToken, loading, onSignedIn, sessionError, retry }) {
  const [email, emailChange] = useState("");
  const [password, passwordChange] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const result = await (inviteToken ? client.acceptInvite({ token: inviteToken, password }) : client.login({ email, password }));
      passwordChange("");
      onSignedIn(result.user);
    } catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }
  return <div className="workspace">
    <header className="admin-topbar">
      <Brand className="admin-brand-inline" caption="Maritime Cyber Attack Database" />
      <a className="explorer-link" href={explorerUrl}>Public incident map</a>
    </header>
    <main className="workspace-main workspace-auth">
      <section className="workspace-card workspace-signin" aria-labelledby="workspace-signin-title">
        <h1 id="workspace-signin-title">{inviteToken ? "Join the MCAD team" : "Sign in to MCAD"}</h1>
        {inviteToken && <p className="workspace-muted">Set a password for the account in your invitation.</p>}
        {loading ? <p role="status">Checking your session…</p> : <>
          <form className="workspace-stack" onSubmit={submit}>
            {!inviteToken && <label>Email<input autoComplete="username" type="email" maxLength={254} required value={email} onChange={(e) => emailChange(e.target.value)} /></label>}
            <label>Password<input type="password" autoComplete={inviteToken ? "new-password" : "current-password"} minLength={inviteToken ? 12 : undefined} maxLength={256} required value={password} onChange={(e) => passwordChange(e.target.value)} /></label>
            {inviteToken && <small className="workspace-muted">Use at least 12 characters.</small>}
            <button type="submit" className="primary-action" disabled={busy}>{busy ? "Please wait…" : inviteToken ? "Accept invitation" : "Sign in"}</button>
          </form>
          {(error || sessionError) && <p className="inline-error" role="alert">{error || sessionError}</p>}
          {sessionError && <button className="secondary-action" type="button" onClick={retry}>Retry connection</button>}
          <p className="workspace-muted workspace-signin-foot">{inviteToken ? <a href="/admin">Back to sign in</a> : "Need an account? Ask your MCAD administrator for an invitation."}</p>
        </>}
      </section>
    </main>
  </div>;
}

function Team({ client, user }) {
  const [team, setTeam] = useState(null);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("reviewer");
  const [link, setLink] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    client.team({ signal: controller.signal }).then(setTeam).catch((failure) => {
      if (!controller.signal.aborted) setError(failure.message);
    });
    return () => controller.abort();
  }, [client]);
  async function act(operation) {
    if (busy) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await operation();
      setTeam(await client.team());
    } catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }
  function invite(event) {
    event.preventDefault();
    setLink("");
    return act(async () => {
      const result = await client.invite({ email, role });
      setLink(new URL("/admin#invite=" + encodeURIComponent(result.token), window.location.origin).href);
      setEmail("");
      setMessage("Invitation created. Copy the private link and share it with the intended recipient.");
    });
  }
  return <div className="workspace-stack">
    {error && <p className="inline-error" role="alert">{error}</p>}
    {message && <p className="success-message" role="status">{message}</p>}
    <section className="workspace-card">
      <h2>Invite a team member</h2>
      <table className="role-table">
        <caption className="workspace-sr">Role permissions</caption>
        <thead><tr><th>Role</th><th>Permissions</th></tr></thead>
        <tbody>
          <tr><th scope="row">Reviewer</th><td>Verify and publish queued reports</td></tr>
          <tr><th scope="row">Administrator</th><td>Reviewer permissions, plus team management and workspace settings</td></tr>
        </tbody>
      </table>
      <form className="workspace-inline-form invite-form" onSubmit={invite}>
        <label>Email address<input type="email" required maxLength={254} placeholder="name@example.com" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <label>Role<select value={role} onChange={(e) => setRole(e.target.value)}><option value="reviewer">Reviewer</option><option value="admin">Administrator</option></select></label>
        <button type="submit" className="primary-action" disabled={busy}>Create invitation</button>
      </form>
      {link && <div className="workspace-invite">
        <label>One-time invitation URL<input readOnly value={link} onFocus={(e) => e.target.select()} /></label>
        <button type="button" className="secondary-action" onClick={async () => {
          try { await navigator.clipboard.writeText(link); setMessage("Invitation link copied."); }
          catch { setMessage("Select the invitation URL and copy it manually."); }
        }}>Copy link</button>
      </div>}
    </section>
    <section className="workspace-card">
      <h2>Members</h2>
      {!team ? <p>{error ? "Member list unavailable." : "Loading team…"}</p> : <div className="table-wrap"><table className="data-table">
        <thead><tr><th>Member</th><th>Status</th><th>Role</th><th><span className="workspace-sr">Actions</span></th></tr></thead>
        <tbody>
          {team.members.map((member) => <tr key={member.id}>
            <td><strong>{member.email}</strong>{member.id === user.id && <span className="you-mark">You</span>}</td>
            <td><span className={`status-badge ${member.active ? "is-success" : "is-neutral"}`}>{member.active ? "Active" : "Disabled"}</span></td>
            <td>
              <label className="workspace-sr" htmlFor={"role-" + member.id}>Role for {member.email}</label>
              <select id={"role-" + member.id} disabled={busy || member.id === user.id} value={member.role} onChange={(e) => {
                const nextRole = e.target.value;
                act(() => client.updateMember(member.id, { role: nextRole }));
              }}><option value="admin">Administrator</option><option value="reviewer">Reviewer</option></select>
            </td>
            <td>{member.id !== user.id && <button type="button" className="secondary-action" disabled={busy} onClick={() => act(() => client.updateMember(member.id, { active: !member.active }))}>{member.active ? "Disable" : "Enable"}</button>}</td>
          </tr>)}
        </tbody>
      </table></div>}
    </section>
    <section className="workspace-card">
      <h2>Invitations</h2>
      {!team?.invites.length ? <p className="empty-state">No invitations to show.</p> : <div className="table-wrap"><table className="data-table">
        <thead><tr><th>Email</th><th>Role</th><th>Status</th><th>Expires</th><th><span className="workspace-sr">Actions</span></th></tr></thead>
        <tbody>
          {team.invites.map((item) => <tr key={item.id}>
            <td>{item.email}</td>
            <td>{item.role}</td>
            <td><span className="status-badge is-neutral">{item.status}</span></td>
            <td>{formatDate(item.expiresAt)}</td>
            <td>{(item.status === "pending" || item.status === "active") && <button className="secondary-action" type="button" disabled={busy} onClick={() => act(async () => { await client.revokeInvite(item.id); setLink(""); })}>Revoke</button>}</td>
          </tr>)}
        </tbody>
      </table></div>}
    </section>
  </div>;
}

function Overview({ client, admin }) {
  const [health, setHealth] = useState(null);
  const [status, setStatus] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    function report(failure) { if (!controller.signal.aborted) setError(failure.message); }
    client.health({ signal: controller.signal }).then(setHealth).catch(report);
    if (admin) client.aiStatus({ signal: controller.signal }).then(setStatus).catch(report);
    return () => controller.abort();
  }, [client, admin]);
  const discoveryOn = Boolean(status?.effectiveEnabled);
  const counts = [
    ["Awaiting review", health?.feed.pendingCandidates ?? "—"],
    ["Published", health?.incidents.total ?? "—"],
    ["On the map", health?.incidents.mapped ?? "—"],
  ];
  if (admin) counts.push(["Runs today", status ? `${status.usageToday?.runs ?? 0} / ${status.runsPerDay ?? "—"}` : "—"]);
  const nextSearch = status ? (status.nextRunAt ? formatDate(status.nextRunAt) : "Not scheduled") : "—";
  return <div className="workspace-stack">
    {error && <p className="inline-error" role="alert">{error}</p>}
    <div className="summary-grid">
      {admin && <div className="summary-metric"><span>Discovery</span><span className={`status-badge ${status ? (discoveryOn ? "is-success" : "is-warning") : "is-neutral"}`}>{status ? (discoveryOn ? "Active" : "Paused") : "—"}</span></div>}
      {counts.map(([label, value]) => <SummaryMetric key={label} label={label} value={value} />)}
      {admin && <SummaryMetric label="Next search" value={nextSearch} text />}
    </div>
    {admin && status && <UsagePanel summary runs={status.runs} dailyWarningUsd={status.dailyWarningUsd} />}
  </div>;
}

function WorkbookImport({ client }) {
  const [file, setFile] = useState(null);
  const [status, setStatus] = useState(null);
  const [busy, setBusy] = useState(false);
  return <details className="workspace-card workspace-disclosure">
    <summary>Historical workbook import</summary>
    <p className="workspace-muted">Import existing MCAD records from an Excel workbook. This is separate from daily discovery.</p>
    <ul className="requirement-list">
      <li>.xlsx format</li>
      <li>Maximum file size: 10 MiB</li>
      <li>Original fields are preserved</li>
      <li>Historical imports do not generate notifications</li>
    </ul>
    <form className="workspace-inline-form" onSubmit={async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      setBusy(true);
      setStatus(null);
      try {
        const result = await client.importWorkbook(file);
        setStatus({ message: result.reusedBatch ? "This workbook was already imported." : `Import complete: ${result.createdRecords} added, ${result.quarantinedRows} held for review.` });
        setFile(null);
        form.reset();
      } catch (failure) { setStatus({ error: failure.message }); }
      finally { setBusy(false); }
    }}>
      <label>Excel workbook<input type="file" required accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" onChange={(event) => setFile(event.target.files[0])} /></label>
      <button type="submit" className="secondary-action" disabled={busy || !file}>{busy ? "Importing…" : "Import historical data"}</button>
    </form>
    {status && <p className={status.error ? "inline-error" : "success-message"} role={status.error ? "alert" : "status"}>{status.error || status.message}</p>}
  </details>;
}

export function AdminWorkspace() {
  const [inviteToken, setInviteToken] = useState(() => new URLSearchParams(window.location.hash.slice(1)).get("invite"));
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [section, setSection] = useState(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.has("candidate")) return "review";
    return params.get("section") || "overview";
  });
  const [signingOut, setSigningOut] = useState(false);
  const client = useMemo(() => createWorkspaceClient({ onSessionExpired: () => {
    setUser(null);
    setError("Your session expired. Please sign in again.");
  } }), []);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError("");
    client.session({ signal: controller.signal }).then((result) => {
      if (!controller.signal.aborted) setUser(result.user);
    }).catch((failure) => {
      if (!controller.signal.aborted) setError(failure.message);
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false);
    });
    return () => controller.abort();
  }, [client, attempt]);
  function openSection(key) {
    const url = new URL(window.location.href);
    if (key !== "review") url.searchParams.delete("candidate");
    if (key === "overview") url.searchParams.delete("section");
    else url.searchParams.set("section", key);
    window.history.replaceState(null, "", url);
    setSection(key);
  }
  function signedIn(account) {
    if (inviteToken) window.history.replaceState(null, "", window.location.pathname + window.location.search);
    setInviteToken(null);
    setUser(account);
    setError("");
  }
  if (loading || !user || inviteToken) return <SignIn client={client} inviteToken={inviteToken} loading={loading} sessionError={error} retry={() => setAttempt(attempt + 1)} onSignedIn={signedIn} />;
  const admin = user.role === "admin";
  const allowed = new Set(admin ? ["overview", "review", "incidents", "monitor", "learning", "telegram", "team"] : ["overview", "review"]);
  const groups = navigation.map(([label, items]) => [label, items.filter(([key]) => allowed.has(key))]).filter(([, items]) => items.length);
  const selected = groups.flatMap(([, items]) => items).find(([key]) => key === section) ?? groups[0][1][0];
  return <div className="workspace admin-shell">
    <aside className="admin-sidebar" aria-label="Administration">
      <Brand caption="Administration" />
      <nav className="admin-nav">
        {groups.map(([label, items]) => <div key={label}>
          <p>{label}</p>
          {items.map(([key, name, icon]) => <button type="button" key={key} aria-current={key === selected[0] ? "page" : undefined} onClick={() => openSection(key)}><Icon name={icon} />{name}</button>)}
        </div>)}
      </nav>
    </aside>
    <div className="admin-main">
      <header className="admin-topbar">
        <Brand className="admin-brand-inline" caption="Administration" />
        <div className="admin-account">
          <a className="explorer-link" href={explorerUrl}>Public incident map</a>
          <p><strong>{user.email}</strong><span>{admin ? "Administrator" : "Reviewer"}</span></p>
          <button type="button" className="secondary-action" disabled={signingOut} onClick={async () => {
            setSigningOut(true);
            setError("");
            try { await client.logout(); setUser(null); }
            catch (failure) { setError(failure.message); }
            finally { setSigningOut(false); }
          }}>{signingOut ? "Signing out…" : "Sign out"}</button>
        </div>
      </header>
      <main className="workspace-main">
        <div className="page-header">
          <h1>{selected[1]}</h1>
        </div>
        {error && <p className="inline-error" role="alert">{error}</p>}
        {selected[0] === "overview" && <Overview client={client} admin={admin} />}
        {selected[0] === "review" && <AdminPanel client={client} canCreate={admin} />}
        {selected[0] === "incidents" && <PublishedIncidentEditor client={client} />}
        {selected[0] === "monitor" && <div className="workspace-stack"><AIMonitorSettings client={client} /><WorkbookImport client={client} /></div>}
        {selected[0] === "learning" && <LearningPanel client={client} />}
        {selected[0] === "telegram" && <TelegramSettings client={client} />}
        {selected[0] === "team" && <Team client={client} user={user} />}
      </main>
    </div>
  </div>;
}
