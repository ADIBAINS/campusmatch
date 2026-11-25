"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Bookmark, EyeOff, Search } from "lucide-react";
import { AppShell } from "../app-shell";
import { api, ApiError, type Card, placeName, verified } from "../types";

type View = "saved" | "hidden";

export default function SavedPage() {
  const [jobs, setJobs] = useState<Card[]>([]);
  const [view, setView] = useState<View>("saved");
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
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
    } catch (failure) {
      setError(failure instanceof ApiError && failure.status === 401
        ? "Sign in to manage saved roles."
        : failure instanceof Error ? failure.message : "Could not update this role.");
    } finally { setBusy(null); }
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
          <label className="library-search"><Search size={16}/><span className="sr-only">Find by role or company</span>
            <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Find by role or company"/>
          </label>
        </div>
        {error && <p className="inline-error" role="alert">{error}<button className="text-button" type="button" onClick={() => void refresh()}>Retry</button></p>}
        {loading && <div className="role-skeletons" aria-hidden="true">{[1, 2, 3].map((item) => <div key={item}><i/><i/><i/></div>)}</div>}
        {!loading && !error && visible.length === 0 && <p className="library-empty">{query ? "No roles match this search." : view === "saved" ? "Saved roles will appear here." : "Hidden roles will appear here."}</p>}
        {!loading && visible.map((job, index) => <article className="library-row" aria-label={job.title} key={job.id}>
          <div><h2>{job.title}</h2><p>{job.company}</p>
            <p className="library-facts"><span>{job.locations.map(placeName).join(", ") || "Location not stated"}</span><span>{job.unknowns.includes("pay") ? "Pay not stated" : job.pay}</span></p>
            <p className={`library-state${job.status !== "open" ? " is-warning" : ""}`}>
              {job.status === "closed" ? "Closed" : job.status !== "open" ? "Verification overdue" : job.verification_status !== "verified" ? "Unverified" : ""}
              <span>Source checked {verified(job.last_verified)}</span>
            </p>
          </div>
          <button type="button" className="secondary" disabled={busy === job.id} onClick={() => void clear(job)}>
            {view === "saved" ? "Remove saved role" : "Unhide role"}
          </button>
        </article>)}
      </section>
    </main>
  </AppShell>;
}
