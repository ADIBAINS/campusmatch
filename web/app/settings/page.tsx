"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ArrowRight, ArrowUpRight, Bookmark, EyeOff, MessageCircle, RefreshCw, Search, SlidersHorizontal } from "lucide-react";
import { useRouter } from "next/navigation";
import { AppShell } from "../app-shell";
import { Dialog, Evidence, Filters } from "../components";
import { api, criteriaChips, emptyCriteria, placeName, verified, type Card, type Criteria } from "../types";

type Account = { username: null; account_id?: null } | {
  account_id: string;
  username: string | null;
  email: string | null;
  email_verified: boolean;
  preferences: Criteria | null;
  digest_enabled: boolean;
  digest_email: boolean;
  telegram: { available: boolean; linked: boolean; blocked: boolean };
  conversations: { id: string; label: string; created_at: string }[];
};
type BrowserSession = { id: string; expires_at: string; current: boolean };

export default function AccountPage() {
  const router = useRouter();
  const [account, setAccount] = useState<Account | null>(null);
  const [jobs, setJobs] = useState<Card[]>([]);
  const [sessions, setSessions] = useState<BrowserSession[]>([]);
  const [theme, setTheme] = useState<"light" | "dark" | "system">("system");
  const [filter, setFilter] = useState<"saved" | "hidden">("saved");
  const [query, setQuery] = useState("");
  const [code, setCode] = useState("");
  const [active, setActive] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [dialog, setDialog] = useState<"filters" | "password" | "unlink" | "delete" | null>(null);
  const [evidence, setEvidence] = useState<Card | null>(null);
  const [deleteConfirmation, setDeleteConfirmation] = useState("");
  const [onboardingStep, setOnboardingStep] = useState<number | null>(null);
  const [onboarding, setOnboarding] = useState({
    graduationYear: "",
    roles: "",
    skills: "",
    locations: "",
  });

  const refresh = useCallback(async () => {
    const state = await api<Account>("/account");
    const signedIn = Boolean(state.account_id);
    const [decisions, browserSessions] = signedIn
      ? await Promise.all([
        api<{ cards: Card[] }>("/me/jobs"),
        api<{ items: BrowserSession[] }>("/account/sessions"),
      ])
      : [null, null];
    setAccount(state);
    setJobs(decisions?.cards ?? []);
    setSessions(browserSessions?.items ?? []);
    if ("account_id" in state && state.account_id && !state.preferences) {
      setOnboardingStep((step) => step ?? 1);
    }
    if (!signedIn || ("telegram" in state && state.telegram.linked)) setCode("");
    if (!signedIn) router.replace("/signin/");
  }, [router]);

  useEffect(() => { void refresh().catch((failure: Error) => setError(failure.message)); }, [refresh]);
  useEffect(() => {
    const stored = localStorage.getItem("campusmatch-theme");
    if (stored === "light" || stored === "dark" || stored === "system") setTheme(stored);
  }, []);

  function changeTheme(value: "light" | "dark" | "system") {
    setTheme(value);
    document.documentElement.dataset.theme = value;
    localStorage.setItem("campusmatch-theme", value);
  }

  async function act(work: () => Promise<void>) {
    setActive(true);
    setError("");
    setNotice("");
    try { await work(); }
    catch (failure) { setError((failure as Error).message); }
    finally { setActive(false); }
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
      router.replace("/signin/");
    });
  }

  function savePreferences(criteria: Criteria) {
    setDialog(null);
    void act(async () => {
      await api("/me/profile", "PUT", { consent: true, preferences: criteria });
      await refresh();
      setOnboardingStep(null);
      setNotice("Preferences saved for new searches.");
    });
  }

  function finishOnboarding() {
    const year = Number(onboarding.graduationYear);
    const role = onboarding.roles.trim();
    const skills = onboarding.skills.split(",").map((skill) => skill.trim()).filter(Boolean);
    const locations = onboarding.locations.split(",").map((city) => city.trim()).filter(Boolean)
      .map((city) => ({ mode: "office" as const, city }));
    savePreferences({
      ...emptyCriteria,
      graduation_year: Number.isInteger(year) && year >= 2000 && year <= 2100 ? year : null,
      query: role,
      role: role || null,
      required_skills: skills,
      locations,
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

  function addEmail(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const email = new FormData(event.currentTarget).get("email");
    void act(async () => {
      await api("/account/email/verification", "POST", { email });
      await refresh();
      setNotice("If email delivery is available, a verification link will arrive shortly.");
    });
  }

  function revokeSession(id: string) {
    void act(async () => {
      await api(`/account/sessions/${encodeURIComponent(id)}`, "DELETE");
      if (sessions.find((item) => item.id === id)?.current) {
        setAccount({ username: null });
        router.replace("/signin/");
      } else {
        await refresh();
        setNotice("Session signed out.");
      }
    });
  }

  function revokeOtherSessions() {
    void act(async () => {
      const result = await api<{ revoked: number }>("/account/sessions", "DELETE");
      await refresh();
      setNotice(`${result.revoked} other session${result.revoked === 1 ? "" : "s"} signed out.`);
    });
  }

  function downloadData() {
    void act(async () => {
      const data = await api<Record<string, unknown>>("/me/export");
      const file = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const link = document.createElement("a");
      const url = URL.createObjectURL(file);
      link.href = url;
      link.download = "campusmatch-data.json";
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setNotice("Your data export downloaded.");
    });
  }

  const saved = jobs.filter((job) => job.feedback === "saved");
  const hidden = jobs.filter((job) => job.feedback === "hidden");
  const visible = (filter === "saved" ? saved : hidden).filter(
    (job) => `${job.title} ${job.company}`.toLowerCase().includes(query.trim().toLowerCase()),
  );

  return <AppShell active="settings">
    <main className="account-shell">
      {error && <p role="alert" className="alert">{error}</p>}
      {notice && <p role="status" className="notice">{notice}</p>}
      {account === null && <div className="panel account-panel">{error
        ? <button className="secondary" disabled={active} onClick={() => void act(refresh)}>Try again</button>
        : <p role="status">Loading your account…</p>}</div>}
      {account?.account_id && <>
        <div className="account-heading">
          <div><h1>Your workspace</h1><p className="muted">Signed in as {account.email ?? account.username}</p></div>
          <div className="account-actions">
            <button className="secondary" onClick={() => void act(refresh)} disabled={active}><RefreshCw size={15}/> Refresh</button>
            <a className="primary" href="/search/?new=1">New search <ArrowRight size={16}/></a>
          </div>
        </div>
        {onboardingStep !== null && <section className="panel account-panel onboarding" aria-labelledby="onboarding-title">
          <div className="account-section-head"><h2 id="onboarding-title">Set up search preferences</h2></div>
          <p role="status">Step {onboardingStep} of 3</p>
          {onboardingStep === 1 && <label>Graduation year
            <input inputMode="numeric" value={onboarding.graduationYear}
              onChange={(event) => setOnboarding({ ...onboarding, graduationYear: event.target.value })}/>
          </label>}
          {onboardingStep === 2 && <>
            <label>Roles you want
              <input value={onboarding.roles} onChange={(event) => setOnboarding({ ...onboarding, roles: event.target.value })}/>
            </label>
            <label>Skills, separated by commas
              <input value={onboarding.skills} onChange={(event) => setOnboarding({ ...onboarding, skills: event.target.value })}/>
            </label>
          </>}
          {onboardingStep === 3 && <label>Work locations, separated by commas
            <input value={onboarding.locations} onChange={(event) => setOnboarding({ ...onboarding, locations: event.target.value })}/>
          </label>}
          <p className="muted">Nothing is saved until you choose Finish. Saving records your consent.</p>
          <div className="account-actions">
            {onboardingStep < 3
              ? <button className="primary" type="button" onClick={() => setOnboardingStep(onboardingStep + 1)}>Next</button>
              : <button className="primary" type="button" disabled={active} onClick={finishOnboarding}>Finish and save preferences</button>}
            <button className="text-button" type="button" onClick={() => {
              if (onboardingStep < 3) setOnboardingStep(onboardingStep + 1);
              else setOnboardingStep(null);
            }}>{onboardingStep < 3 ? "Skip this step" : "Skip setup"}</button>
          </div>
        </section>}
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
                  <button className="text-button" onClick={() => setEvidence(job)}>Evidence</button>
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
                <a href={`/search/?conversation=${encodeURIComponent(item.id)}`}><span>{item.label}</span><small>{verified(item.created_at)}</small><ArrowUpRight size={17}/></a>
              </li>)}</ul> : <p className="muted">Start a search to see it here.</p>}
            </section>
          </div>
          <aside className="account-settings" aria-label="Account settings">
            <section className="account-panel">
              <div className="account-section-head"><h2>Appearance</h2></div>
              <label className="theme-setting">Theme
                <select value={theme} onChange={(event) => {
                  const value = event.target.value;
                  if (value === "light" || value === "dark" || value === "system") changeTheme(value);
                }}>
                  <option value="light">Light</option><option value="dark">Dark</option><option value="system">System</option>
                </select>
              </label>
            </section>
            <section className="account-panel" aria-labelledby="email-title">
              <div className="account-section-head"><h2 id="email-title">Email</h2></div>
              {account.email && <p className="muted">{account.email} · {account.email_verified ? "Verified" : "Not verified"}</p>}
              <form className="filter-form" onSubmit={addEmail}>
                <label>{account.email ? "Add or change email" : "Add email"}
                  <input name="email" type="email" autoComplete="email" autoCapitalize="none" required/>
                </label>
                <button className="secondary" type="submit" disabled={active}>Send verification link</button>
              </form>
            </section>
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
                <a className="text-button" href="/alerts/">{account.digest_enabled ? "View alerts" : "Set up alerts"}</a>
              </div>
            </section>
            <section className="account-privacy">
              <button className="text-button" onClick={() => setDialog("password")} disabled={active}>Change password</button>
              <button className="text-button" onClick={downloadData} disabled={active}>Download my data</button>
              <button className="text-button account-delete" onClick={() => setDialog("delete")} disabled={active}>Delete account</button>
              <button className="text-button" onClick={() => signOut(false)} disabled={active}>Sign out</button>
            </section>
            <section className="account-panel" aria-labelledby="sessions-title">
              <div className="account-section-head"><h2 id="sessions-title">Active sessions</h2>
                <button className="text-button" type="button" disabled={active || sessions.length < 2} onClick={revokeOtherSessions}>Sign out other sessions</button>
              </div>
              <ul className="session-list">
                {sessions.map((session) => <li key={session.id}>
                  <span>{session.current ? "This browser" : "Another browser"} · Expires {verified(session.expires_at)}</span>
                  {!session.current && <button className="text-button" type="button" disabled={active} onClick={() => revokeSession(session.id)}>Sign out</button>}
                </li>)}
              </ul>
            </section>
            <section className="account-panel">
              <div className="account-section-head"><h2>Privacy</h2></div>
              <p className="muted">Read the <a href="/privacy/">privacy draft</a> and <a href="/terms/">terms draft</a>. Both need human review.</p>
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
        <label className="delete-confirmation">Type DELETE to confirm
          <input value={deleteConfirmation} onChange={(event) => setDeleteConfirmation(event.target.value)} autoComplete="off"/>
        </label>
        <div className="dialog-actions"><button className="secondary" onClick={() => setDialog(null)}>Cancel</button>
          <button className="primary account-danger" disabled={deleteConfirmation !== "DELETE"} onClick={() => signOut(true)}>Delete my account</button></div>
      </Dialog>}
    </main>
  </AppShell>;
}
