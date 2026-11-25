"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ArrowRight, ArrowUpRight, Bookmark, Compass, EyeOff, MessageCircle, RefreshCw, Search, SlidersHorizontal } from "lucide-react";
import { Dialog, Evidence, Filters } from "../components";
import { api, criteriaChips, emptyCriteria, placeName, verified, type Card, type Criteria } from "../types";

type Account = { username: null } | {
  username: string;
  preferences: Criteria | null;
  digest_enabled: boolean;
  telegram: { available: boolean; linked: boolean; blocked: boolean };
  conversations: { id: string; label: string; created_at: string }[];
};

export default function AccountPage() {
  const [account, setAccount] = useState<Account | null>(null);
  const [jobs, setJobs] = useState<Card[]>([]);
  const [register, setRegister] = useState(false);
  const [filter, setFilter] = useState<"saved" | "hidden">("saved");
  const [query, setQuery] = useState("");
  const [code, setCode] = useState("");
  const [active, setActive] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [dialog, setDialog] = useState<"filters" | "password" | "unlink" | "delete" | null>(null);
  const [evidence, setEvidence] = useState<Card | null>(null);

  const refresh = useCallback(async () => {
    const state = await api<Account>("/account");
    const decisions = state.username ? await api<{ cards: Card[] }>("/me/jobs") : null;
    setAccount(state);
    setJobs(decisions?.cards ?? []);
    if (!state.username || state.telegram.linked) setCode("");
  }, []);

  useEffect(() => { void refresh().catch((failure: Error) => setError(failure.message)); }, [refresh]);

  async function act(work: () => Promise<void>) {
    setActive(true);
    setError("");
    setNotice("");
    try { await work(); }
    catch (failure) { setError((failure as Error).message); }
    finally { setActive(false); }
  }

  function authenticate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    void act(async () => {
      await api(register ? "/account/register" : "/account/login", "POST", {
        username: fields.get("username"), password: fields.get("password"),
      });
      form.reset();
      await refresh();
    });
  }

  function signOut(erase = false) {
    setDialog(null);
    void act(async () => {
      await api(erase ? "/me" : "/account/logout", erase ? "DELETE" : "POST");
      localStorage.removeItem("campusmatch-conversation");
      setAccount({ username: null });
      setJobs([]);
      setCode("");
      setNotice(erase ? "Account and CampusMatch data deleted." : "Signed out.");
    });
  }

  function savePreferences(criteria: Criteria) {
    setDialog(null);
    void act(async () => {
      await api("/me/profile", "PUT", { consent: true, preferences: criteria });
      await refresh();
      setNotice("Preferences saved for new searches.");
    });
  }

  function requestLink() {
    void act(async () => {
      const link = await api<{ code: string }>("/account/telegram", "POST");
      setCode(link.code);
    });
  }

  function changePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    void act(async () => {
      await api("/account/password", "PUT", {
        current_password: fields.get("current"), new_password: fields.get("replacement"),
      });
      setDialog(null);
      setNotice("Password updated. Other browser sessions were signed out.");
    });
  }

  const saved = jobs.filter((job) => job.feedback === "saved");
  const hidden = jobs.filter((job) => job.feedback === "hidden");
  const visible = (filter === "saved" ? saved : hidden).filter(
    (job) => `${job.title} ${job.company}`.toLowerCase().includes(query.trim().toLowerCase()),
  );

  return <>
    <header className="topbar"><div className="top-inner">
      <a className="brand account-brand" href="/"><span className="brand-icon"><Compass size={23}/></span>Campus<span>Match</span></a>
      <nav className="top-right" aria-label="Account navigation">
        <a className="top-action" href="/">Search</a>
        <a className="top-action" href="/inbox/">Inbox</a>
        {account?.username && <button className="top-action" onClick={() => signOut()} disabled={active}>Sign out</button>}
      </nav>
    </div></header>
    <main className="account-shell">
      {error && <p role="alert" className="alert">{error}</p>}
      {notice && <p role="status" className="notice">{notice}</p>}
      {account === null && <div className="panel account-panel">{error
        ? <button className="secondary" disabled={active} onClick={() => void act(refresh)}>Try again</button>
        : <p role="status">Loading your account…</p>}</div>}
      {account && !account.username && <section className="panel account-entry" aria-labelledby="account-title">
        <div className="account-entry-copy">
          <h1 id="account-title">{register ? "Create your account" : "Sign in"}</h1>
          <p>Keep your searches and saved internships across devices. Link Telegram to use the same preferences there.</p>
          <a className="text-button" href="/">Continue as a guest <ArrowRight size={16}/></a>
        </div>
        <form className="filter-form account-login" onSubmit={authenticate}>
          <label>Username<input name="username" autoComplete="username" autoCapitalize="none" spellCheck={false} minLength={3} maxLength={32} required/></label>
          <label>Password<input name="password" type="password" autoComplete={register ? "new-password" : "current-password"} minLength={12} maxLength={256} required aria-describedby={register ? "password-note" : undefined}/></label>
          {register && <p className="muted" id="password-note">Use at least 12 characters. Save it in a password manager. Email recovery is unavailable.</p>}
          <button className="primary" disabled={active} type="submit">{register ? "Create account" : "Sign in"} <ArrowRight size={16}/></button>
          <button className="text-button" disabled={active} type="button" onClick={() => { setRegister(!register); setError(""); }}>
            {register ? "Already have an account? Sign in" : "New here? Create an account"}
          </button>
        </form>
      </section>}
      {account?.username && <>
        <div className="account-heading">
          <div><h1>Your workspace</h1><p className="muted">Signed in as {account.username}</p></div>
          <div className="account-actions">
            <button className="secondary" onClick={() => void act(refresh)} disabled={active}><RefreshCw size={15}/> Refresh</button>
            <a className="primary" href="/?new=1">New search <ArrowRight size={16}/></a>
          </div>
        </div>
        <div className="account-grid">
          <div className="account-library">
            <section className="panel account-panel" aria-labelledby="library-title">
              <div className="account-section-head"><h2 id="library-title">Job library</h2></div>
              <div className="account-library-tools">
                <div className="account-pills" aria-label="Library filters">
                  <button className="secondary" aria-pressed={filter === "saved"} onClick={() => setFilter("saved")}><Bookmark size={15}/> Saved <strong>{saved.length}</strong></button>
                  <button className="secondary" aria-pressed={filter === "hidden"} onClick={() => setFilter("hidden")}><EyeOff size={15}/> Hidden <strong>{hidden.length}</strong></button>
                </div>
                <label className="keyword"><Search size={17}/><input aria-label="Find in library" placeholder="Find a role or company" value={query} onChange={(event) => setQuery(event.target.value)}/></label>
              </div>
              {visible.length ? <ul className="account-list">{visible.map((job) => <li key={job.id} className="account-job">
                <div><h3>{job.title}</h3><p className="muted">{job.company} · {job.source_mode === "fixture" ? "Demo listing" : "Employer listing"}</p>
                  <p className="muted">{job.locations.map(placeName).join(", ") || "Location unspecified"} · {job.pay}</p>
                  {job.status !== "open" && <span className="fact uncertain">{job.status === "closed" ? "Closed" : "Verification overdue"}</span>}
                </div>
                <div className="account-actions">
                  <button className="text-button" disabled={active} onClick={() => void act(async () => {
                    const current = await api<Card>(`/jobs/${encodeURIComponent(job.id)}`);
                    setEvidence({ ...current, revision_changed: current.revision !== job.revision });
                  })}>Evidence</button>
                  <button className="secondary" disabled={active} onClick={() => void act(async () => {
                    await api(`/me/jobs/${encodeURIComponent(job.id)}/feedback`, "PUT", { state: "clear" });
                    await refresh();
                    setNotice(filter === "saved" ? "Bookmark removed." : "Internship unhidden.");
                  })}>{filter === "saved" ? "Remove bookmark" : "Unhide"}</button>
                </div>
              </li>)}</ul> : <p className="account-empty muted">{query.trim() ? "No jobs match your filter." : filter === "saved"
                ? "Save a job from a search to find it here." : "Jobs you hide from either channel appear here."}</p>}
            </section>
            <section className="panel account-panel" aria-labelledby="recent-title">
              <div className="account-section-head"><h2 id="recent-title">Recent searches</h2></div>
              {account.conversations.length ? <ul className="account-list account-searches">{account.conversations.map((item) => <li key={item.id}>
                <a href={`/?conversation=${encodeURIComponent(item.id)}`}><span>{item.label}</span><small>{verified(item.created_at)}</small><ArrowUpRight size={17}/></a>
              </li>)}</ul> : <p className="muted">Start a search to see it here.</p>}
            </section>
          </div>
          <aside className="account-settings" aria-label="Account settings">
            <section className="panel account-panel">
              <div className="account-section-head"><MessageCircle size={19}/><h2>Telegram</h2></div>
              {account.telegram.linked ? <>
                <p className="account-connected">{account.telegram.blocked ? "Bot blocked in Telegram" : "Connected"}</p>
                <p className="muted">Saved jobs, hidden jobs and your saved filters are shared with Telegram.</p>
                <button className="secondary" disabled={active} onClick={() => setDialog("unlink")}>Disconnect</button>
              </> : account.telegram.available ? <>
                <p className="muted">Open the CampusMatch bot you use and accept its consent prompt. Then send the command below and tap Connect account.</p>
                {code ? <div className="account-link-code">
                  <label>Command for Telegram<input readOnly value={`/link ${code}`} onFocus={(event) => event.target.select()}/></label>
                  <p className="muted">Send this only to your CampusMatch bot. The code expires after 10 minutes.</p>
                  <div className="account-actions">
                    <button className="secondary" disabled={active} onClick={() => void act(async () => {
                      await navigator.clipboard.writeText(`/link ${code}`);
                      setNotice("Command copied.");
                    })}>Copy command</button>
                    <button className="text-button" disabled={active} onClick={requestLink}>New code</button>
                  </div>
                </div> : <button className="primary" disabled={active} onClick={requestLink}>Get link code</button>}
              </> : <p className="muted">Telegram is disabled in this environment.</p>}
            </section>
            <section className="panel account-panel">
              <div className="account-section-head"><SlidersHorizontal size={19}/><h2>Search defaults</h2></div>
              <p className="muted">Applied when you start a new search.</p>
              {account.preferences && <div className="chips">{criteriaChips(account.preferences).map((item, index) => <span key={`${item}-${index}`}>{item}</span>)}</div>}
              <div className="account-actions">
                <button className="secondary" disabled={active} onClick={() => setDialog("filters")}>Edit preferences</button>
                <a className="text-button" href="/inbox/">{account.digest_enabled ? "View digest" : "Set up digest"}</a>
              </div>
            </section>
            <section className="account-privacy">
              <button className="text-button" onClick={() => setDialog("password")} disabled={active}>Change password</button>
              <button className="text-button account-delete" onClick={() => setDialog("delete")} disabled={active}>Delete account</button>
            </section>
          </aside>
        </div>
        {dialog === "filters" && <Filters criteria={account.preferences ?? emptyCriteria} apply={savePreferences} remember={savePreferences} profileOnly close={() => setDialog(null)}/>}
      </>}
      {evidence && <Evidence card={evidence} close={() => setEvidence(null)}/>}
      {dialog === "password" && <Dialog title="Change password" close={() => setDialog(null)}>
        <form className="filter-form" onSubmit={changePassword}>
          {error && <p className="alert" role="alert">{error}</p>}
          <label>Current password<input name="current" type="password" autoComplete="current-password" minLength={12} maxLength={256} required/></label>
          <label>New password<input name="replacement" type="password" autoComplete="new-password" minLength={12} maxLength={256} required/></label>
          <p className="muted">Changing your password signs out your other browsers.</p>
          <button className="primary" disabled={active} type="submit">Update password</button>
        </form>
      </Dialog>}
      {dialog === "unlink" && <Dialog title="Disconnect Telegram?" close={() => setDialog(null)}>
        <p className="muted">Your searches, preferences and saved jobs stay in your web account. The bot starts a separate session the next time you use it.</p>
        <div className="dialog-actions"><button className="secondary" onClick={() => setDialog(null)}>Cancel</button>
          <button className="primary" onClick={() => {
            setDialog(null);
            void act(async () => { await api("/account/telegram", "DELETE"); await refresh(); setNotice("Telegram disconnected."); });
          }}>Disconnect Telegram</button></div>
      </Dialog>}
      {dialog === "delete" && <Dialog title="Delete your CampusMatch account?" close={() => setDialog(null)}>
        <p className="muted">This permanently deletes your account, searches, preferences and job library, including data from a linked Telegram chat.</p>
        <div className="dialog-actions"><button className="secondary" onClick={() => setDialog(null)}>Cancel</button>
          <button className="primary account-danger" onClick={() => signOut(true)}>Delete my account</button></div>
      </Dialog>}
    </main>
  </>;
}
