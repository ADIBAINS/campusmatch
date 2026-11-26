"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { AppShell } from "../app-shell";
import { Dialog } from "../components";
import { api, verified } from "../types";

type SearchRecord = { id: string; label: string; created_at: string };
type HistoryPage = { items: SearchRecord[]; next_offset: number | null };

export default function HistoryPage() {
  const [items, setItems] = useState<SearchRecord[]>([]);
  const [nextOffset, setNextOffset] = useState<number | null>(0);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [saving, setSaving] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [remove, setRemove] = useState<SearchRecord | null>(null);

  const fetchPage = useCallback(async (offset: number, append: boolean) => {
    setError("");
    if (append) setLoadingMore(true);
    else setLoading(true);
    try {
      const page = await api<HistoryPage>(`/me/history?limit=20&offset=${offset}`);
      setItems((current) => append ? [...current, ...page.items] : page.items);
      setNextOffset(page.next_offset);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not load search history.");
    } finally {
      setLoading(false);
      setLoadingMore(false);
    }
  }, []);

  useEffect(() => { void fetchPage(0, false); }, [fetchPage]);

  async function rename(event: FormEvent<HTMLFormElement>, item: SearchRecord) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const label = String(form.get("label") ?? "").trim();
    if (!label || label === item.label) return;
    setSaving(item.id);
    setError("");
    try {
      await api(`/conversations/${encodeURIComponent(item.id)}/label`, "PUT", { label });
      setItems((current) => current.map((entry) => entry.id === item.id ? { ...entry, label } : entry));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not rename this search.");
    } finally { setSaving(null); }
  }

  async function deleteSearch() {
    if (!remove) return;
    setSaving(remove.id);
    setError("");
    try {
      await api(`/conversations/${encodeURIComponent(remove.id)}`, "DELETE");
      setItems((current) => current.filter((entry) => entry.id !== remove.id));
      setRemove(null);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not delete this search.");
    } finally { setSaving(null); }
  }

  return <AppShell active="history">
    <main className="standard-page">
      <header className="page-heading"><h1>Search history</h1><p>Reopen, rename or delete your previous searches.</p></header>
      {error && <p className="inline-error" role="alert">{error}<button className="text-button" type="button" onClick={() => void fetchPage(0, false)}>Retry</button></p>}
      {loading && <div className="role-skeletons" aria-hidden="true">{[1, 2, 3].map((row) => <div key={row}><i/><i/><i/></div>)}</div>}
      {!loading && items.length === 0 && !error && <p className="library-empty">Searches you start will appear here.</p>}
      <ol className="history-list">
        {items.map((item) => <li key={item.id}>
          <div className="history-record">
            <Link href={`/search/?conversation=${encodeURIComponent(item.id)}`} title="Resume search">{item.label}</Link>
            <time dateTime={item.created_at}>{verified(item.created_at)}</time>
          </div>
          <form className="history-rename" onSubmit={(event) => void rename(event, item)}>
            <label className="sr-only" htmlFor={`history-label-${item.id}`}>Search name for {item.label}</label>
            <input id={`history-label-${item.id}`} name="label" defaultValue={item.label} maxLength={80}/>
            <button type="submit" className="secondary" disabled={saving === item.id}>Rename</button>
          </form>
          <button type="button" className="text-button history-delete" onClick={() => setRemove(item)} disabled={saving === item.id}>
            Delete search
          </button>
        </li>)}
      </ol>
      {nextOffset !== null && !loading && <button className="load-more" type="button" onClick={() => void fetchPage(nextOffset, true)} disabled={loadingMore}>
        {loadingMore ? "Loading searches…" : "Load more"}
      </button>}
      {remove && <Dialog title="Delete this search?" close={() => setRemove(null)}>
        <p>This removes the search and its conversation history.</p>
        <div className="dialog-actions">
          <button type="button" className="secondary" onClick={() => setRemove(null)}>Cancel</button>
          <button type="button" className="primary" onClick={() => void deleteSearch()} disabled={saving === remove.id}>Delete search</button>
        </div>
      </Dialog>}
    </main>
  </AppShell>;
}
