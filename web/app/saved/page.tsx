"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Bookmark, EyeOff, Search } from "lucide-react";
import Link from "next/link";
import { Compare } from "../components";
import { AppShell } from "../app-shell";
import { api, ApiError, type Card, hiringLocation, compensation, careerStage, compareFields, verified } from "../types";

type View = "saved" | "hidden";

export default function SavedPage() {
  const [jobs, setJobs] = useState<Card[]>([]);
  const [view, setView] = useState<View>("saved");
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<string[]>([]);
  const [comparison, setComparison] = useState<Card[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setError("");
    setLoading(true);
    try {
      const response = await api<{ cards: Card[] }>("/me/jobs");
      setJobs(response.cards);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not load saved roles.");
    } finally { setLoading(false); }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  const saved = jobs.filter((job) => job.feedback === "saved");
  const hidden = jobs.filter((job) => job.feedback === "hidden");
  const visible = useMemo(() => (view === "saved" ? saved : hidden).filter((job) =>
    `${job.title} ${job.company}`.toLowerCase().includes(query.trim().toLowerCase()),
  ), [view, saved, hidden, query]);

  async function clear(job: Card) {
    setBusy(job.id);
    setError("");
    try {
      await api(`/me/jobs/${encodeURIComponent(job.id)}/feedback`, "PUT", { state: "clear" });
      setJobs((current) => current.filter((item) => item.id !== job.id));
      setSelected((current) => current.filter((id) => id !== job.id));
    } catch (failure) {
      setError(failure instanceof ApiError && failure.status === 401
        ? "Sign in to manage saved roles."
        : failure instanceof Error ? failure.message : "Could not update this role.");
    } finally { setBusy(null); }
  }

  async function compareSaved() {
    setError("");
    try {
      setComparison(await Promise.all(selected.map((id) => api<Card>(`/jobs/${encodeURIComponent(id)}`))));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not compare saved roles.");
    }
  }

  return <AppShell active="saved">
    <main className="standard-page">
      <header className="page-heading"><h1>Saved roles</h1><p>Saved and hidden roles in your library.</p></header>
      <section className="library-panel" aria-label="Saved and hidden roles">
        <div className="library-tools">
          <div className="library-tabs" role="group" aria-label="Library view">
            <button type="button" aria-pressed={view === "saved"} onClick={() => setView("saved")}><Bookmark size={16}/>Saved <span>{saved.length}</span></button>
            <button type="button" aria-pressed={view === "hidden"} onClick={() => setView("hidden")}><EyeOff size={16}/>Hidden <span>{hidden.length}</span></button>
          </div>
          {view === "saved" && selected.length > 0 && <button className="secondary" type="button" disabled={selected.length < 2} onClick={() => void compareSaved()}>Compare {selected.length}</button>}
          <label className="library-search"><Search size={16}/><span className="sr-only">Find by role or company</span>
            <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Find by role or company"/>
          </label>
        </div>
        {error && <p className="inline-error" role="alert">{error}<button className="text-button" type="button" onClick={() => void refresh()}>Retry</button></p>}
        {loading && <div className="role-skeletons" aria-hidden="true">{[1, 2, 3].map((item) => <div key={item}><i/><i/><i/></div>)}</div>}
        {!loading && !error && visible.length === 0 && <p className="library-empty">{query ? "No roles match this search." : view === "saved" ? "Saved roles will appear here." : "Hidden roles will appear here."}</p>}
        {!loading && visible.map((job) => <article className="library-row" aria-label={job.title} key={job.id}>
          <div><h2><Link href={`/search/?job=${encodeURIComponent(job.id)}`}>{job.title}</Link></h2><p>{job.company}</p>
            <p className="library-facts"><span>{hiringLocation(job)}</span><span>{careerStage(job)}</span><span>{compensation(job)}</span></p>
            <p className={`library-state${job.status !== "open" ? " is-warning" : ""}`}>
              {job.status === "closed" ? "Closed" : job.status !== "open" ? "Verification overdue" : job.verification_status !== "verified" ? "Unverified" : ""}
              {job.last_checked && <span>Last checked {verified(job.last_checked)}</span>}
            </p>
          </div>
          <div className="library-row-actions">
          {view === "saved" && <button type="button" className="secondary" aria-pressed={selected.includes(job.id)}
            onClick={() => setSelected((current) => current.includes(job.id) ? current.filter((id) => id !== job.id) : [...current.slice(-2), job.id])}>
            {selected.includes(job.id) ? "Remove from comparison" : "Add to comparison"}
          </button>}
          <button type="button" className="secondary" disabled={busy === job.id} onClick={() => void clear(job)}>
            {view === "saved" ? "Remove saved role" : "Unhide role"}
          </button>
          </div>
        </article>)}
      </section>
      {comparison && <Compare cards={comparison} fields={compareFields} close={() => setComparison(null)}/>}
    </main>
  </AppShell>;
}
