"use client";

import { useEffect, useState } from "react";
import { AppShell } from "../app-shell";
import { api, type Card } from "../types";

type Digest = {
  enabled: boolean;
  email_enabled: boolean;
  email_available: boolean;
  profile_saved: boolean;
  day: string | null;
  matches: { card: Card; reason: string }[];
};

export default function AlertsPage() {
  const [digest, setDigest] = useState<Digest | null>(null);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [loading, setLoading] = useState(true);

  async function load() {
    setError("");
    setLoading(true);
    try { setDigest(await api<Digest>("/me/digest")); }
    catch (failure) { setError((failure as Error).message); }
    finally { setLoading(false); }
  }

  useEffect(() => { void load(); }, []);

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

  async function toggleEmail() {
    if (!digest) return;
    setSaving(true);
    setError("");
    try {
      const response = await api<{ enabled: boolean }>("/me/digest/email", "PUT", {
        enabled: !digest.email_enabled,
      });
      setDigest({ ...digest, email_enabled: response.enabled });
    } catch (failure) {
      setError((failure as Error).message);
    } finally { setSaving(false); }
  }

  return <AppShell active="alerts">
      <main className="standard-page">
      <header className="page-heading"><h1>Alerts</h1><p>Your in-app digest for saved search preferences.</p></header>
      <section className="standard-panel" aria-label="Daily digest">
        {error && <p className="alert" role="alert">{error}<button className="text-button" type="button" onClick={() => void load()}>Try again</button></p>}
        {loading && !error && <p role="status">Loading alerts…</p>}
        {digest && <>
          {digest.profile_saved
            ? <button className="secondary" disabled={saving} onClick={toggle}>
                {digest.enabled ? "Turn off daily digest" : "Turn on daily digest"}
              </button>
            : <p>Save preferences from Filters in your search to enable daily digests.</p>}
          <section className="email-alert-setting" aria-labelledby="email-alert-title">
            <h2 id="email-alert-title">Email digest</h2>
            {!digest.email_available
              ? <p className="muted">Email delivery is not configured in this deployment.</p>
              : <button className="secondary" disabled={saving || !digest.profile_saved}
                  onClick={() => void toggleEmail()}>
                  {digest.email_enabled ? "Turn off email digest" : "Turn on email digest"}
                </button>}
            <p className="muted">Off by default. Requires a verified account email. Each message includes an unsubscribe link.</p>
          </section>
          {digest.matches.length === 0 && <p>No matches in your inbox.</p>}
          {digest.matches.length > 0 && <div className="alert-list">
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
  </AppShell>;
}
