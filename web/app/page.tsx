"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowDownRight, ArrowRight, ArrowUp, Bookmark, ChevronDown, ChevronRight, Compass, GitCompareArrows, Info, Layers3, ListFilter, Plus, Search, SlidersHorizontal, Sparkles } from "lucide-react";
import { Compare, Dialog, Evidence, Filters, JobCard } from "./components";
import { api, ApiError, type Card, type Conversation, type Criteria, type EligibilityExplanation, type Mode, type SearchSuggestion, type ServiceDiagnostics, type Turn, emptyCriteria, compareFields, criteriaChips } from "./types";

const examples = [
  ["Backend internships in Delhi NCR", "I graduate in 2028. Find backend internships in Delhi NCR. I know Go and SQL."],
  ["Paid, remote-friendly roles", "Paid backend internships remote within India"],
  ["Roles that accept the 2028 batch", "I graduate in 2028. Only roles that explicitly accept my batch."],
];
const sessionKey = "campusmatch-conversation";
const webBuildRevision = process.env.NEXT_PUBLIC_BUILD_REVISION ?? "unknown";
type Pending = { id: string; message: string; criteria?: Criteria };
type DialogState = "filters" | "compare" | "forget" | "hide" | null;

export default function Home() {
  const [signedIn, setSignedIn] = useState(false);
  const [mode, setMode] = useState<Mode | null>(null);
  const [serviceDiagnostics, setServiceDiagnostics] = useState<ServiceDiagnostics | null>(null);
  const [diagnosticsUnavailable, setDiagnosticsUnavailable] = useState(false);
  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [cards, setCards] = useState<Card[]>([]);
  const [saved, setSaved] = useState<Card[]>([]);
  const [view, setView] = useState<"matches" | "saved">("matches");
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState<Pending | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [warnings, setWarnings] = useState<string[]>([]);
  const [chatOpen, setChatOpen] = useState(true);
  const [booting, setBooting] = useState(true);
  const [retry, setRetry] = useState<Pending | null>(null);
  const [dialog, setDialog] = useState<DialogState>(null);
  const [evidence, setEvidence] = useState<Card | null>(null);
  const [explanation, setExplanation] = useState<EligibilityExplanation>();
  const [suggestions, setSuggestions] = useState<SearchSuggestion[]>([]);
  const [hide, setHide] = useState<Card | null>(null);
  const [reason, setReason] = useState("");
  const [compare, setCompare] = useState<Card[]>([]);
  const [fields, setFields] = useState(compareFields);
  const [trace, setTrace] = useState<unknown>(null);
  const [keyword, setKeyword] = useState("");
  const [feedbackPending, setFeedbackPending] = useState<string | null>(null);
  const inFlight = useRef(false);
  const messages = useRef<HTMLDivElement>(null);

  const restore = useCallback(async () => {
    setBooting(true); setError("");
    try {
      const info = await api<Mode>("/sessions", "POST");
      setMode(info);
      let state: Conversation | null = null;
      const url = new URL(window.location.href);
      const requested = url.searchParams.get("conversation");
      const fresh = url.searchParams.has("new");
      const prior = fresh ? null : requested ?? localStorage.getItem(sessionKey);
      if (requested || fresh) {
        url.searchParams.delete("conversation");
        url.searchParams.delete("new");
        window.history.replaceState(window.history.state, "", url);
      }
      if (prior && /^[a-f0-9-]{36}$/i.test(prior)) {
        try { state = await api<Conversation>(`/conversations/${prior}`); }
        catch (failure) {
          if (!(failure instanceof ApiError && [401, 404].includes(failure.status))) throw failure;
        }
      }
      if (!state) {
        const route = info.data_mode === "live" ? "/conversations?early_career=true" : "/conversations";
        state = { ...await api<Omit<Conversation, "turns">>(route, "POST"), turns: [] };
      }
      localStorage.setItem(sessionKey, state.id);
      setConversation(state);
      const lastSearch = [...state.turns].reverse().find((turn) => turn.response.operation === "search_jobs")?.response;
      const [decisions, current, account, health] = await Promise.all([
        api<{ cards: Card[] }>("/me/jobs"),
        api<{ cards: Card[]; warnings: string[]; suggestions?: SearchSuggestion[] }>("/search", "POST", { criteria: state.filter_chips, limit: 50 }),
        api<{ username: string | null }>("/account"),
        api<ServiceDiagnostics>("/health/ready").then(
          (data) => ({ data, unavailable: false }),
          () => ({ data: null, unavailable: true }),
        ),
      ]);
      setServiceDiagnostics(health.data);
      setDiagnosticsUnavailable(health.unavailable);
      setSignedIn(!!account.username);
      const displayed = lastSearch?.cards;
      const byId = new Map(current.cards.map((card) => [card.id, card]));
      setCards(displayed ? displayed.flatMap((card) => byId.get(card.id) ?? []) : current.cards);
      setSuggestions(lastSearch?.suggestions?.length ? lastSearch.suggestions : current.suggestions ?? []);
      setSaved(decisions.cards); setWarnings(current.warnings); setKeyword(state.filter_chips.query);
    } catch (failure) { setError((failure as Error).message); }
    finally { setBooting(false); }
  }, []);

  const bootStarted = useRef(false);
  useEffect(() => { if (!bootStarted.current) { bootStarted.current = true; void restore(); } }, [restore]);
  const turnCount = conversation?.turns.length ?? 0;
  useEffect(() => {
    if (messages.current && (turnCount || pending)) messages.current.scrollTop = messages.current.scrollHeight;
  }, [chatOpen, pending, turnCount]);

  async function submit(item: Pending) {
    if (!conversation || inFlight.current) return;
    inFlight.current = true;
    setPending(item); setError(""); setNotice(""); setRetry(null); setTrace(null);
    try {
      const response = await api<Turn>(`/conversations/${conversation.id}/turns`, "POST", {
        client_request_id: item.id, expected_version: conversation.state_version, message: item.message, criteria: item.criteria,
      });
      setConversation((current) => current ? {
        ...current, state_version: response.state_version, filter_chips: response.filter_chips,
        turns: current.turns.some((t) => t.response.id === response.id) ? current.turns : [...current.turns, { message: item.message, response }],
      } : current);
      setWarnings(response.warnings);
      if (response.operation === "search_jobs") {
        setSuggestions(response.suggestions ?? []);
        setCards(response.cards); setView("matches"); setKeyword(response.filter_chips.query);
      } else if (response.operation === "get_job_details") {
        const selected = response.cards[0];
        if (selected) void showEvidence(selected);
        setCards((current) => current.flatMap((card) => card.id !== selected?.id ? [card] : selected.status === "open" ? [selected] : []));
      } else if (response.operation === "compare_jobs") {
        setCompare(response.cards); setFields(response.compared_fields); setDialog("compare");
      }
    } catch (failure) {
      if (failure instanceof ApiError && failure.retryable) setRetry(item);
      else if (failure instanceof ApiError && failure.status === 409) await restore();
      setError((failure as Error).message);
    } finally { inFlight.current = false; setPending(null); }
  }

  function send(value: string, criteria?: Criteria) {
    if (!value.trim() || !conversation || inFlight.current) return;
    setMessage("");
    void submit({ id: crypto.randomUUID(), message: value.trim(), criteria });
  }

  async function newSearch() {
    if (inFlight.current) return;
    localStorage.removeItem(sessionKey);
    setCompare([]); setNotice(""); setRetry(null); setView("matches");
    await restore();
  }

  async function feedback(card: Card, state: "saved" | "hidden" | "clear", selectedReason?: string) {
    setFeedbackPending(card.id); setError(""); setNotice("");
    try {
      await api(`/me/jobs/${encodeURIComponent(card.id)}/feedback`, "PUT", { state, reason: selectedReason || null });
      setSaved((current) => state === "clear" ? current.filter((item) => item.id !== card.id) :
        [...current.filter((item) => item.id !== card.id), { ...card, feedback: state }]);
      setCards((current) => state === "hidden" ? current.filter((item) => item.id !== card.id) :
        current.map((item) => item.id === card.id ? { ...item, feedback: state === "clear" ? null : state } : item));
      const name = card.career_stage && card.career_stage !== "internship" ? "Role" : "Internship";
      setNotice(state === "hidden" ? `${name} hidden from future searches.` : state === "saved" ? `${name} saved.` : "Decision cleared.");
    } catch (failure) { setError((failure as Error).message); }
    finally { setFeedbackPending(null); }
  }

  const fetchCard = async (card: Card) => {
    const current = await api<Card>(`/jobs/${encodeURIComponent(card.id)}`);
    return { ...current, revision_changed: current.revision !== card.revision };
  };
  async function showEvidence(card: Card) {
    try {
      setExplanation(undefined);
      const current = await fetchCard(card);
      setEvidence(current);
      if (conversation) {
        setExplanation(await api<EligibilityExplanation>(
          `/jobs/${encodeURIComponent(card.id)}/why-not?conversation_id=${encodeURIComponent(conversation.id)}`,
        ).catch(() => undefined));
      }
    }
    catch (failure) { setError((failure as Error).message); }
  }
  async function openCompare() {
    try { setCompare(await Promise.all(compare.map(fetchCard))); setFields(compareFields); setDialog("compare"); }
    catch (failure) { setError((failure as Error).message); }
  }
  async function forget() {
    setDialog(null);
    try {
      await api("/me", "DELETE");
      localStorage.removeItem(sessionKey); setConversation(null); setSaved([]); setCards([]); setCompare([]);
      await restore();
    } catch (failure) { setError((failure as Error).message); }
  }

  const criteria = conversation?.filter_chips ?? emptyCriteria;
  const active = criteriaChips(criteria);
  const display = view === "matches" ? cards : saved;
  const last = conversation?.turns.at(-1)?.response;
  const savedCount = saved.filter((item) => item.feedback === "saved").length;
  const hasSearch = conversation?.turns.some((turn) => turn.response.operation === "search_jobs");
  const earlierCards = conversation?.turns.filter(({ response }) => response.operation === "search_jobs")
    .slice(0, -1).reverse().find(({ response }) => response.cards.length > 0)?.response.cards ?? [];
  const rejectedEarlier = earlierCards.filter((card) => !cards.some((current) => current.id === card.id)
    && !saved.some((decision) => decision.id === card.id && decision.feedback === "hidden")).slice(0, 3);
  const disabled = booting || !!pending || !conversation;

  return <>
    <header className="topbar"><div className="top-inner">
      <a className="brand account-brand" href="/"><span className="brand-icon"><Compass size={23}/></span>Campus<span>Match</span></a>
      <div className="top-right">
        {mode && <span className="mode"><i/>{mode.data_mode === "fixture" ? "Fixture demo" : "Live listings"}</span>}
        <a className="top-action" href="/inbox/">Inbox</a>
        <a className="top-action" href="/account/">{signedIn ? "Account" : "Sign in"}</a>
        {!signedIn && <button className="top-action" onClick={() => setDialog("forget")} disabled={disabled}>Reset session</button>}
      </div>
    </div></header>
    <main className="shell">
      <div className="intro">
        <h1>{mode?.data_mode === "live" ? "Find your first tech role" : "Your internship search"}</h1>
        <p>Describe what you want. Check what the employer actually says.</p>
      </div>
      <section className="search-toolbar glass-surface" aria-label="Search controls">
        <div className="search-toolbar-row">
          <form className="keyword" onSubmit={(event) => { event.preventDefault(); if (!disabled) send(keyword ? `Keyword search: ${keyword}` : "Clear keywords", { ...criteria, query: keyword }); }}>
            <Search size={17}/><label className="sr-only" htmlFor="keyword">Direct keyword search</label>
            <input id="keyword" value={keyword} onChange={(event) => setKeyword(event.target.value)} maxLength={200} placeholder="Search by keyword"/>
            <button className="icon-button" disabled={disabled} aria-label="Run keyword search"><ArrowRight size={18}/></button>
          </form>
          <button className="secondary filter-button" onClick={() => setDialog("filters")} disabled={disabled}
          aria-haspopup="dialog"><SlidersHorizontal size={16}/> Filters</button>
        </div>
        {mode?.data_mode === "live" && <div className="chips career-scope" role="group" aria-label="Career stage">
          {([["all", "All early-career"], ["internship", "Internships"], ["graduate", "New graduates"], ["junior", "Up to 3 years"]] as const).map(([stage, label]) =>
            <button key={stage} className="secondary" type="button" aria-pressed={(criteria.career_stage ?? "internship") === stage}
              disabled={disabled} onClick={() => send(label, { ...criteria, career_stage: stage })}>{label}</button>)}
        </div>}
        {active.length > 0 && <div className="chips" aria-label="Active filters"><ListFilter size={15}/>{active.map((item) => <span key={String(item)}>{item}</span>)}</div>}
      </section>
      <div className="workspace">
        <section className="conversation panel" aria-label="Search conversation">
          <div className="panel-head">
            <div className="panel-title"><span className="assistant-icon"><Sparkles size={18}/></span><div><h2>Search assistant</h2><p>{mode?.agent_mode === "openai" ? "OpenAI tool calling" : "Scripted demo"}</p></div></div>
            <div className="chat-actions">
            <button className="icon-button new" onClick={newSearch} disabled={booting || !!pending} aria-label="New conversation" title="New conversation"><Plus size={20}/></button>
              <button className="icon-button chat-toggle" onClick={() => setChatOpen((open) => !open)}
                aria-expanded={chatOpen} aria-controls="search-assistant-content"
                aria-label={chatOpen ? "Collapse assistant" : "Expand assistant"}><ChevronDown size={19}/></button>
            </div>
          </div>
          <div className="chat-content" id="search-assistant-content" data-open={chatOpen} inert={!chatOpen}>
            <div className="messages" ref={messages} aria-live="polite">
              {!turnCount && !pending && <div className="welcome">
                <h3>What are you looking for?</h3>
                <p>Share a role, location or graduation year, then refine as you go.</p>
                {mode?.agent_mode !== "openai" && <div className="examples"><span>Try an example</span>{examples.map(([label, prompt]) => <button key={label} className="example" onClick={() => send(prompt)} disabled={disabled}>{label}<ArrowDownRight size={16}/></button>)}</div>}
              </div>}
              {conversation?.turns.map((turn) => <div className="message-pair" key={turn.response.id}>
                <p className="bubble user">{turn.message}</p>
                <div className="bubble assistant">{turn.response.text}
                  {turn.response.previous_result_reference && <small>Result {turn.response.previous_result_reference.position} · {turn.response.previous_result_reference.job_id}</small>}
                  {turn.response.operation === "get_job_details" && turn.response.cards[0] && <button className="text-button" onClick={() => showEvidence(turn.response.cards[0])}>View current evidence <ChevronRight size={14}/></button>}
                </div>
              </div>)}
              {pending && <div className="message-pair"><p className="bubble user">{pending.message}</p><p className="bubble assistant">Checking matches…</p></div>}
            </div>
            {mode?.data_mode === "fixture" && mode.agent_mode === "fixture" && mode.trace && last && <details className="trace" key={last.trace_id} onToggle={(event) => {
              if (event.currentTarget.open && !trace) api(`/conversations/${conversation?.id}/traces/${last.trace_id}`).then(setTrace).catch((failure) => setError(failure.message));
            }}><summary>Tool trace</summary>{trace ? <pre>{JSON.stringify(trace, null, 2)}</pre> : <p className="muted">Loading trace…</p>}</details>}
            <form className="composer" onSubmit={(event) => { event.preventDefault(); if (!disabled) send(message); }}>
              <label className="sr-only" htmlFor="message">Message the search assistant</label>
              <textarea id="message" value={message} onChange={(event) => setMessage(event.target.value)} rows={2} maxLength={2000} placeholder="Describe an internship or refine your search…" onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                  event.preventDefault(); if (!disabled) send(message);
                }
              }}/>
              <button className="send" type="submit" disabled={disabled || !message.trim()} aria-label="Send message"><ArrowUp size={20}/></button>
            </form>
          </div>
        </section>
        <section className="results panel" aria-label={mode?.data_mode === "live" ? "Job results" : "Internship results"} aria-busy={booting || !!pending}>
          <div className="tabs"><div role="group" aria-label="Results view">
            <button className={view === "matches" ? "current" : ""} aria-pressed={view === "matches"} onClick={() => setView("matches")}><Layers3 size={16}/> Matches</button>
            <button className={view === "saved" ? "current" : ""} aria-pressed={view === "saved"} onClick={() => setView("saved")}><Bookmark size={16}/> Saved{savedCount > 0 && <span className="tab-count">{savedCount}</span>}</button>
          </div></div>
          <div className="results-body">
            <div className="result-head"><div><h2>{view === "saved" ? "Your decisions" : mode?.data_mode === "live" ? (hasSearch ? "Matching roles" : "Browse early-career roles") : hasSearch ? "Matching internships" : "Browse internships"}</h2><p>{booting ? "Loading listings…" : view === "saved" ? `${savedCount} saved · ${saved.length - savedCount} hidden` : `${display.length} ${display.length === 1 ? "result" : "results"}`}</p></div>
              {compare.length >= 2 && <button className="secondary" onClick={openCompare}><GitCompareArrows size={16}/> Compare {compare.length}</button>}
            </div>
            {error && <div className="alert" role="alert">{error}
              {retry && <button className="text-button" onClick={() => submit(retry)}>Retry message</button>}
              {!conversation && !booting && <button className="text-button" onClick={restore}>Reconnect</button>}
            </div>}
            {notice && <p className="notice" role="status">{notice}</p>}
            {warnings.map((warning) => <p key={warning} className="notice feed-notice" role="status"><Info size={17} aria-hidden="true"/>{warning}</p>)}
            {!booting && !display.length && !error && <div className="empty"><Search size={26}/><h3>{view === "saved" ? "No saved or hidden roles" : mode?.data_mode === "live" ? "No roles match" : "No internships match"}</h3><p>{view === "saved" ? "Use the bookmark or hide action on a result." : "Change a filter or try a more general keyword."}</p></div>}
            {view === "matches" && cards.length < 3 && !booting && !error && suggestions.length > 0 &&
              <section className="relaxations" aria-label="Try one filter change">
                <h3>Try one filter change</h3>
                <div>{suggestions.map((suggestion) => <button className="secondary" key={suggestion.id}
                  disabled={disabled} onClick={() => send(suggestion.label, suggestion.criteria)}>
                  {suggestion.label} <small>{suggestion.eligible_count.toLocaleString("en-IN")} {suggestion.count_basis === "keyword"
                    ? suggestion.eligible_count === 1 ? "match" : "matches"
                    : "eligible before ranking"}</small>
                </button>)}</div>
              </section>}
            {view === "matches" && cards.length < 3 && !booting && !error && rejectedEarlier.length > 0 &&
              <details className="relaxations">
                <summary>Check an earlier result</summary>
                <div>{rejectedEarlier.map((card) => <button className="secondary" key={card.id}
                  disabled={disabled} onClick={() => showEvidence(card)}>{card.title}</button>)}</div>
              </details>}
            {mode?.data_mode === "live" && view === "matches" && <details className="relaxations">
              <summary>Hiring programmes in Japan</summary>
              <div>
                <a className="secondary" href="https://www.jipte.go.jp/en/ind-local/recruiting/" target="_blank" rel="noopener noreferrer">Japan–India recruiting portal</a>
                <a className="secondary" href="https://www.jetro.go.jp/en/hrportal/company.html" target="_blank" rel="noopener noreferrer">JETRO employer directory</a>
                <a className="secondary" href="https://careers.mercari.com/en/work-in-japan/" target="_blank" rel="noopener noreferrer">Mercari relocation support</a>
                <a className="secondary" href="https://careers.mercari.com/en/new-graduates/" target="_blank" rel="noopener noreferrer">Mercari student and graduate hiring</a>
                <a className="secondary" href="https://global.rakuten.com/corp/careers/graduates/recruit_engineer/" target="_blank" rel="noopener noreferrer">Rakuten graduate engineering</a>
              </div>
            </details>}
            {booting && <div className="job-list" aria-hidden="true">
              {[1, 2, 3].map((row) => <div className="job-card job-skeleton" key={row}><span/><span/><span/></div>)}
            </div>}
            <div className="job-list">{display.map((card, index) => <JobCard key={card.id} card={card} number={index + 1} busy={feedbackPending === card.id}
              onEvidence={() => showEvidence(card)} onSave={() => feedback(card, card.feedback === "saved" ? "clear" : "saved")}
              onHide={() => { if (card.feedback === "hidden") void feedback(card, "clear"); else { setHide(card); setReason(""); setDialog("hide"); } }}
              compared={compare.some((item) => item.id === card.id)}
              onCompare={() => setCompare((current) => current.some((item) => item.id === card.id) ? current.filter((item) => item.id !== card.id) : [...current.slice(-2), card])}
            />)}</div>
            {serviceDiagnostics && webBuildRevision !== "unknown" &&
              serviceDiagnostics.build_revision !== "unknown" &&
              webBuildRevision !== serviceDiagnostics.build_revision &&
              <p className="notice" role="status">
                This page build ({webBuildRevision}) differs from the API build ({serviceDiagnostics.build_revision}). Reload after deployment completes.
              </p>}
            <details className="relaxations service-diagnostics">
              <summary>Service diagnostics</summary>
              <p>Web build: {webBuildRevision}</p>
              {serviceDiagnostics ? <>
                <p>API build: {serviceDiagnostics.build_revision} · Normalizer: {serviceDiagnostics.normalizer_version} · Outdated current revisions: {serviceDiagnostics.outdated_revisions}</p>
                <p>Worker: {serviceDiagnostics.worker.status} · Build: {serviceDiagnostics.worker.build_revision ?? "unknown"} · Normalizer: {serviceDiagnostics.worker.normalizer_version ?? "unknown"} · Last heartbeat: {serviceDiagnostics.worker.last_heartbeat_at ?? "not reported"} ({serviceDiagnostics.worker.age_seconds ?? "unknown"} seconds ago)</p>
                {serviceDiagnostics.worker.build_revision &&
                  serviceDiagnostics.worker.build_revision !== serviceDiagnostics.build_revision &&
                  <p className="notice" role="status">The worker build differs from the API build.</p>}
                {serviceDiagnostics.worker.normalizer_version &&
                  serviceDiagnostics.worker.normalizer_version !== serviceDiagnostics.normalizer_version &&
                  <p className="notice" role="status">The worker normalizer differs from the API normalizer.</p>}
              </> : <p role="status">{diagnosticsUnavailable ? "API diagnostics are unavailable." : "Loading API diagnostics."}</p>}
            </details>
          </div>
        </section>
      </div>
    </main>
    {evidence && <Evidence card={evidence} explanation={explanation} close={() => setEvidence(null)}/>}
    {dialog === "filters" && <Filters live={mode?.data_mode === "live"} criteria={criteria} close={() => setDialog(null)}
      apply={(updated) => { setDialog(null); send("Apply search filters", updated); }}
      remember={async (updated) => {
        try { await api("/me/profile", "PUT", { consent: true, preferences: updated }); setDialog(null); setNotice("Preferences saved for new conversations."); }
        catch (failure) { setDialog(null); setError((failure as Error).message); }
      }}/>}
    {dialog === "compare" && <Compare cards={compare} fields={fields} close={() => setDialog(null)}/>}
    {dialog === "forget" && <Dialog title="Reset this session?" close={() => setDialog(null)}><p>This deletes your conversations, saved preferences and job decisions.</p><div className="dialog-actions"><button className="secondary" onClick={() => setDialog(null)}>Cancel</button><button className="primary" onClick={forget}>Delete session</button></div></Dialog>}
    {dialog === "hide" && hide && <Dialog title={hide.career_stage && hide.career_stage !== "internship" ? "Hide role" : "Hide internship"} close={() => setDialog(null)}>
      <p>{hide.title} · {hide.company}</p><label className="hide-reason">Reason (optional)<select value={reason} onChange={(event) => setReason(event.target.value)}><option value="">Choose a reason</option><option value="too_senior">Too senior</option><option value="location">Location</option><option value="pay">Pay</option><option value="other">Other</option></select></label>
      <div className="dialog-actions"><button className="secondary" onClick={() => setDialog(null)}>Cancel</button><button className="primary" onClick={() => { setDialog(null); void feedback(hide, "hidden", reason); }}>{hide.career_stage && hide.career_stage !== "internship" ? "Hide role" : "Hide internship"}</button></div>
    </Dialog>}
  </>;
}
