"use client";

import { useEffect, useState } from "react";
import { Compass } from "lucide-react";
import { api, type Card } from "../types";

type Digest = {
  enabled: boolean;
  profile_saved: boolean;
  day: string | null;
  matches: { card: Card; reason: string }[];
};

export default function Inbox() {
  const [digest, setDigest] = useState<Digest | null>(null);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api<Digest>("/me/digest").then(setDigest).catch((failure: Error) => setError(failure.message));
  }, []);

  async function toggle() {
    if (!digest) return;
    setSaving(true);
    setError("");
    try {
      const response = await api<{ enabled: boolean }>("/me/digest", "PUT", { enabled: !digest.enabled });
      setDigest({ ...digest, enabled: response.enabled });
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return <>
    <header className="topbar"><div className="top-inner">
      <a className="brand account-brand" href="/"><span className="brand-icon"><Compass size={23}/></span>Campus<span>Match</span></a>
      <nav className="top-right" aria-label="Primary navigation">
        <a className="top-action" href="/">Search</a>
        <a className="top-action" href="/account/">Account</a>
      </nav>
    </div></header>
    <main className="shell">
      <div className="intro inbox-heading">
        <h1>Internship inbox</h1>
      </div>
      <section className="panel results-body inbox-content" aria-label="Daily digest">
        {error && <p className="alert" role="alert">{error}</p>}
        {!digest && !error && <p role="status">Loading inbox…</p>}
        {digest && <>
          {digest.profile_saved
            ? <button className="secondary" disabled={saving} onClick={toggle}>
                {digest.enabled ? "Turn off daily digest" : "Turn on daily digest"}
              </button>
            : <p>Save preferences from Filters in your search to enable daily digests.</p>}
          {digest.matches.length === 0 && <p>No matches in your inbox.</p>}
          {digest.matches.length > 0 && <div className="job-list">
            <h2>Matches for {digest.day}</h2>
            {digest.matches.map(({ card, reason }) => <article className="job-card" key={card.id}>
              <h3>{card.title}</h3>
              <p className="muted">{card.company}</p>
              <p>{reason}</p>
              {card.url && <a className="primary" href={card.url} target="_blank" rel="noreferrer">Employer listing</a>}
            </article>)}
          </div>}
        </>}
      </section>
    </main>
  </>;
}
