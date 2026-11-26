"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowUp, Bell, GitCompareArrows, Info, MessageSquare, Plus, Search, SlidersHorizontal, X } from "lucide-react";
import { AppShell } from "../app-shell";
import { Compare, Dialog, Evidence, Filters, JobCard } from "../components";
import { api, ApiError, type Card, type Conversation, type Criteria, type EligibilityExplanation, type Mode, type SearchSuggestion, type ServiceDiagnostics, type Turn, emptyCriteria, compareFields, criteriaChips, careerStages, placements } from "../types";

const examples = [
  ["Backend internships in Delhi NCR", "I graduate in 2028. Find backend internships in Delhi NCR. I know Go and SQL."],
  ["Paid remote roles", "Paid backend internships remote within India"],
  ["Roles that accept the 2028 batch", "I graduate in 2028. Only roles that explicitly accept my batch."],
];
const sessionKey = "campusmatch-conversation";
const webBuildRevision = process.env.NEXT_PUBLIC_BUILD_REVISION ?? "unknown";
type Pending = { id: string; message: string; criteria?: Criteria };
type SearchPage = { cards: Card[]; warnings: string[]; suggestions?: SearchSuggestion[]; next_cursor?: string | null };
type SearchMode = "filters" | "compare" | "hide" | "alerts" | null;
const pageSize = 20;
const searchableStages = [
  ["any", "All experience levels"],
  ["internship", "Internships"],
  ["graduate", "New graduates"],
  ["junior", "Junior roles"],
] as const;

function removeFilter(criteria: Criteria, label: string): Criteria {
  const updated = { ...criteria, locations: [...criteria.locations], preferred_skills: [...criteria.preferred_skills], required_skills: [...criteria.required_skills] };
  if (label === criteria.role) {
    updated.role = null;
    if (criteria.query === label) updated.query = "";
  }
  else if (label === criteria.query) updated.query = "";
  else if (criteria.graduation_year && label === `Class of ${criteria.graduation_year}`) {
    updated.graduation_year = null;
    updated.explicit_eligibility = false;
  } else if (criteria.career_stage && label === careerStages[criteria.career_stage]) updated.career_stage = "any";
  else if (label === "Confirmed paid" || label === "Unpaid") updated.pay_policy = "any";
  else if (label === "Explicit eligibility") updated.explicit_eligibility = false;
  else if (criteria.placement && label === placements[criteria.placement]) updated.placement = null;
  else if (criteria.minimum_pay && label === `${criteria.minimum_pay.currency} ${criteria.minimum_pay.amount.toLocaleString("en-IN")} / ${criteria.minimum_pay.period} minimum`) {
    updated.minimum_pay = null;
    if (updated.pay_policy === "min_amount") updated.pay_policy = "any";
  } else if (label.startsWith("Prefer ")) updated.preferred_skills = updated.preferred_skills.filter((skill) => label !== `Prefer ${skill}`);
  else if (label.startsWith("Require ")) updated.required_skills = updated.required_skills.filter((skill) => label !== `Require ${skill}`);
  else updated.locations = updated.locations.filter((item) =>
    item.mode === "office" ? item.city !== label :
      item.country === "IN" ? label !== "Remote within India" :
        item.country === "WORLD" ? label !== "Remote worldwide" : label !== `Remote · ${item.country}`,
  );
  return updated;
}

function filterTurn(message: string) {
  return message.startsWith("Apply search filters") || message.startsWith("Keyword search:") ||
    message === "Clear keywords" || message.startsWith("Remove filter:");
}

export default function SearchPage() {
  const [signedIn, setSignedIn] = useState(false);
  const [mode, setMode] = useState<Mode | null>(null);
  const [serviceDiagnostics, setServiceDiagnostics] = useState<ServiceDiagnostics | null>(null);
  const [diagnosticsUnavailable, setDiagnosticsUnavailable] = useState(false);
  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [cards, setCards] = useState<Card[]>([]);
  const [saved, setSaved] = useState<Card[]>([]);
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState<Pending | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [warnings, setWarnings] = useState<string[]>([]);
  const [booting, setBooting] = useState(true);
  const [retry, setRetry] = useState<Pending | null>(null);
  const [dialog, setDialog] = useState<SearchMode>(null);
  const [evidence, setEvidence] = useState<Card | null>(null);
  const [explanation, setExplanation] = useState<EligibilityExplanation>();
  const [detailLoading, setDetailLoading] = useState(false);
  const [compact, setCompact] = useState(false);
  const [detailError, setDetailError] = useState("");
  const [detailAttempt, setDetailAttempt] = useState(0);
  const detailRef = useRef<HTMLElement>(null);
  const detailOpener = useRef<HTMLElement | null>(null);
  const detailScroll = useRef<number | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [suggestions, setSuggestions] = useState<SearchSuggestion[]>([]);
  const [hide, setHide] = useState<Card | null>(null);
  const [reason, setReason] = useState("");
  const [compare, setCompare] = useState<Card[]>([]);
  const [fields, setFields] = useState(compareFields);
  const [trace, setTrace] = useState<unknown>(null);
  const [keyword, setKeyword] = useState("");
  const [feedbackPending, setFeedbackPending] = useState<string | null>(null);
  const [visibleCount, setVisibleCount] = useState(pageSize);
  const [refining, setRefining] = useState(false);
  const [savingAlert, setSavingAlert] = useState(false);
  const keywordRef = useRef<HTMLInputElement>(null);
  const refineRef = useRef<HTMLTextAreaElement>(null);
  const resultsRef = useRef<HTMLElement>(null);
  const [lastHidden, setLastHidden] = useState<Card | null>(null);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const inFlight = useRef(false);
  const cardsRef = useRef<Card[]>([]);
  useEffect(() => { cardsRef.current = cards; }, [cards]);

  const restore = useCallback(async () => {
    setBooting(true);
    setError("");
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
        state = { ...await api<Omit<Conversation, "turns">>("/conversations", "POST"), turns: [] };
      }
      localStorage.setItem(sessionKey, state.id);
      setConversation(state);
      const lastSearch = [...state.turns].reverse().find((turn) => turn.response.operation === "search_jobs");
      const browse = info.data_mode === "live" && (!lastSearch || filterTurn(lastSearch.message));
      setRefining(state.turns.some((turn) => !filterTurn(turn.message)));
      const [decisions, current, account, health] = await Promise.all([
        api<{ cards: Card[] }>("/me/jobs"),
        api<SearchPage>(browse ? "/search?browse=true" : "/search", "POST", { criteria: state.filter_chips, limit: browse ? pageSize : 50 }),
        api<{ account_id?: string | null; username: string | null }>("/account"),
        api<ServiceDiagnostics>("/health/ready").then(
          (data) => ({ data, unavailable: false }),
          () => ({ data: null, unavailable: true }),
        ),
      ]);
      setServiceDiagnostics(health.data);
      setDiagnosticsUnavailable(health.unavailable);
      setSignedIn(!!(account.account_id || account.username));
      // Revalidate prior results against the current corpus while keeping their chat order.
      const byId = new Map(current.cards.map((card) => [card.id, card]));
      setCards(lastSearch && !browse ? lastSearch.response.cards.flatMap((card) => byId.get(card.id) ?? []) : current.cards);
      setNextCursor(browse ? current.next_cursor ?? null : null);
      setSuggestions(!browse && lastSearch?.response.suggestions?.length ? lastSearch.response.suggestions : current.suggestions ?? []);
      setSaved(decisions.cards);
      setWarnings(current.warnings);
      setKeyword(state.filter_chips.query);
      setVisibleCount(pageSize);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not load search.");
    } finally { setBooting(false); }
  }, []);

  const bootStarted = useRef(false);
  useEffect(() => { if (!bootStarted.current) { bootStarted.current = true; void restore(); } }, [restore]);
  useEffect(() => {
    const readSelection = () => {
      setSelectedId(new URL(window.location.href).searchParams.get("job"));
      setEvidence(null);
      setExplanation(undefined);
    };
    readSelection();
    window.addEventListener("popstate", readSelection);
    return () => window.removeEventListener("popstate", readSelection);
  }, []);

  useEffect(() => {
    const media = window.matchMedia("(max-width: 55.999rem)");
    const update = () => setCompact(media.matches);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);
  useEffect(() => {
    if (selectedId && compact) detailRef.current?.focus({ preventScroll: true });
    if (!selectedId) {
      const scrollTop = detailScroll.current;
      detailOpener.current?.focus({ preventScroll: true });
      detailOpener.current = null;
      detailScroll.current = null;
      if (scrollTop !== null) {
        const restoreScroll = () => {
          if (resultsRef.current) resultsRef.current.scrollTop = scrollTop;
        };
        restoreScroll();
        const frame = requestAnimationFrame(restoreScroll);
        return () => cancelAnimationFrame(frame);
      }
    }
  }, [selectedId, compact]);

  const criteria = conversation?.filter_chips ?? emptyCriteria;
  const active = criteriaChips(criteria);
  const stage = criteria.career_stage ?? "internship";
  const globalRemote = criteria.placement === "remote";
  const worldwideOnly = globalRemote && criteria.locations.length === 1 &&
    criteria.locations[0].mode === "remote" && criteria.locations[0].country === "WORLD";
  const remoteOnly = (!criteria.placement || globalRemote) && criteria.locations.length === 1 &&
    criteria.locations[0].mode === "remote" && criteria.locations[0].country === "IN";
  const browseDefaults: Criteria = mode?.data_mode === "live"
    ? { ...emptyCriteria, career_stage: "any" }
    : emptyCriteria;
  const disabled = booting || !!pending || loadingMore || !conversation;
  const visibleCards = cards.filter((card) => card.feedback !== "hidden");
  const display = visibleCards.slice(0, visibleCount);
  const selectedCard = evidence?.id === selectedId ? evidence : cards.find((card) => card.id === selectedId) ?? null;
  const selectedSaved = saved.some((card) => card.id === selectedId && card.feedback === "saved");

  useEffect(() => {
    if (!selectedId) return;
    let activeRequest = true;
    setDetailLoading(true);
    setDetailError("");
    api<Card>(`/jobs/${encodeURIComponent(selectedId)}`).then(async (card) => {
      if (!activeRequest) return;
      const listed = cardsRef.current.find((item) => item.id === selectedId);
      setEvidence({ ...card, revision_changed: listed ? card.revision !== listed.revision : false });
      if (conversation) {
        const match = await api<EligibilityExplanation>(
          `/jobs/${encodeURIComponent(selectedId)}/why-not?conversation_id=${encodeURIComponent(conversation.id)}`,
        ).catch((failure) => {
          if (failure instanceof ApiError && failure.status === 404) return undefined;
          throw failure;
        });
        if (activeRequest) setExplanation(match);
      }
    }).catch((failure) => {
      if (activeRequest) setDetailError(failure instanceof Error ? failure.message : "Could not load role details.");
    }).finally(() => { if (activeRequest) setDetailLoading(false); });
    return () => { activeRequest = false; };
  }, [selectedId, conversation, detailAttempt]);

  function selectCard(card: Card) {
    if (!selectedId) {
      detailScroll.current = resultsRef.current?.scrollTop ?? null;
      const resultButton = resultsRef.current?.querySelector<HTMLElement>(`[data-job-id="${CSS.escape(card.id)}"] .job-title-button`);
      detailOpener.current = resultButton ?? (document.activeElement instanceof HTMLElement ? document.activeElement : null);
    }
    const url = new URL(window.location.href);
    if (url.searchParams.get("job") !== card.id) {
      url.searchParams.set("job", card.id);
      if (selectedId) window.history.replaceState(window.history.state, "", url);
      else window.history.pushState({ ...window.history.state, campusmatchJob: true }, "", url);
    }
    setSelectedId(card.id);
  }

  function closeDetail() {
    if (window.history.state?.campusmatchJob) { window.history.back(); return; }
    const url = new URL(window.location.href);
    url.searchParams.delete("job");
    window.history.replaceState(window.history.state, "", url);
    setSelectedId(null);
    setEvidence(null);
    setExplanation(undefined);
  }

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const editing = target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement || target instanceof HTMLSelectElement || target?.isContentEditable;
      if (event.key === "Escape" && selectedId && !dialog) {
        event.preventDefault();
        closeDetail();
        return;
      }
      if (editing || (event.key !== "ArrowDown" && event.key !== "ArrowUp") || !selectedId || dialog) return;
      const index = display.findIndex((card) => card.id === selectedId);
      const next = display[index + (event.key === "ArrowDown" ? 1 : -1)];
      if (next) { event.preventDefault(); selectCard(next); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selectedId, dialog, display]);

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
        turns: current.turns.some((turn) => turn.response.id === response.id) ? current.turns : [...current.turns, { message: item.message, response }],
      } : current);
      setWarnings(response.warnings);
      if (response.operation === "search_jobs") {
        setNextCursor(null);
        setSuggestions(response.suggestions ?? []);
        setCards(response.cards);
        setKeyword(response.filter_chips.query);
        setVisibleCount(pageSize);
        if (mode?.data_mode === "live" && filterTurn(item.message)) {
          const page = await api<SearchPage>("/search?browse=true", "POST", {
            criteria: response.filter_chips, limit: pageSize,
          });
          setCards(page.cards);
          setWarnings(page.warnings);
          setSuggestions(page.suggestions ?? []);
          setNextCursor(page.next_cursor ?? null);
        }
        resultsRef.current?.scrollTo({ top: 0 });
      } else if (response.operation === "get_job_details") {
        const selected = response.cards[0];
        if (selected) selectCard(selected);
      } else if (response.operation === "compare_jobs") {
        setCompare(response.cards); setFields(response.compared_fields); setDialog("compare");
      }
    } catch (failure) {
      if (failure instanceof ApiError && failure.retryable) setRetry(item);
      else if (failure instanceof ApiError && failure.status === 409) await restore();
      setError(failure instanceof Error ? failure.message : "The request failed.");
    } finally { inFlight.current = false; setPending(null); }
  }

  function send(value: string, updated?: Criteria) {
    if (!value.trim() || !conversation || inFlight.current) return;
    setMessage("");
    void submit({ id: crypto.randomUUID(), message: value.trim(), criteria: updated });
  }

  async function loadMore() {
    if (visibleCards.length > visibleCount) {
      setVisibleCount((count) => count + pageSize);
      return;
    }
    if (!nextCursor || inFlight.current) return;
    inFlight.current = true;
    setLoadingMore(true);
    setError("");
    try {
      const page = await api<SearchPage>("/search?browse=true", "POST", {
        criteria, cursor: nextCursor, limit: pageSize,
      });
      setCards((current) => {
        const seen = new Set(current.map(({ id }) => id));
        return [...current, ...page.cards.filter(({ id }) => !seen.has(id))];
      });
      setNextCursor(page.next_cursor ?? null);
      setVisibleCount((count) => count + pageSize);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not load more jobs.");
    } finally {
      inFlight.current = false;
      setLoadingMore(false);
    }
  }

  async function newSearch() {
    if (inFlight.current) return;
    localStorage.removeItem(sessionKey);
    setCompare([]); setNotice(""); setRetry(null); setMessage(""); setSelectedId(null); setEvidence(null); setExplanation(undefined);
    const url = new URL(window.location.href);
    url.searchParams.delete("job");
    window.history.replaceState(window.history.state, "", url);
    await restore();
  }

  async function feedback(card: Card, state: "saved" | "hidden" | "clear", selectedReason?: string) {
    setFeedbackPending(card.id); setError(""); setNotice("");
    try {
      await api(`/me/jobs/${encodeURIComponent(card.id)}/feedback`, "PUT", { state, reason: selectedReason || null });
      setSaved((current) => state === "clear" ? current.filter((item) => item.id !== card.id) :
        [...current.filter((item) => item.id !== card.id), { ...card, feedback: state }]);
      setCards((current) =>
        current.map((item) => item.id === card.id ? { ...item, feedback: state === "clear" ? null : state } : item));
      const name = card.career_stage && card.career_stage !== "internship" ? "Role" : "Internship";
      setNotice(state === "hidden" ? `${name} hidden from future searches.` : state === "saved" ? `${name} saved.` : "Decision cleared.");
      if (state === "hidden" && card.id === selectedId) closeDetail();
      setLastHidden(state === "hidden" ? card : null);
    } catch (failure) { setError(failure instanceof Error ? failure.message : "Could not update this role."); }
    finally { setFeedbackPending(null); }
  }

  async function saveAlertCriteria() {
    setSavingAlert(true);
    setError("");
    try {
      await api("/me/profile", "PUT", { consent: true, preferences: criteria });
      window.location.assign("/alerts/");
    } catch (failure) {
      setDialog(null);
      setError(failure instanceof Error ? failure.message : "Could not save alert preferences.");
    } finally { setSavingAlert(false); }
  }

  async function openCompare() {
    try {
      const current = await Promise.all(compare.map((card) => api<Card>(`/jobs/${encodeURIComponent(card.id)}`)));
      setCompare(current); setFields(compareFields); setDialog("compare");
    } catch (failure) { setError(failure instanceof Error ? failure.message : "Could not load roles to compare."); }
  }

  const turnCount = conversation?.turns.length ?? 0;
  const last = conversation?.turns.at(-1)?.response;
  const hasSearch = conversation?.turns.some((turn) => turn.response.operation === "search_jobs");
  const earlierCards = conversation?.turns.filter(({ response }) => response.operation === "search_jobs")
    .slice(0, -1).reverse().find(({ response }) => response.cards.length > 0)?.response.cards ?? [];
  const rejectedEarlier = earlierCards.filter((card) => !cards.some((current) => current.id === card.id)
    && !saved.some((decision) => decision.id === card.id && decision.feedback === "hidden")).slice(0, 3);

  return <AppShell workspace active="search" signedIn={mode ? signedIn : undefined} modalOpen={compact && !!selectedId}>
    <main id="main-content" className={`search-workspace${selectedId ? " has-selection" : ""}${refining ? " has-refine" : ""}`}>
      <header className="board-head" inert={compact && !!selectedId}>
        <div className="board-intro">
          <div>
            <h1>{globalRemote ? "Find your next remote job" : "Find your next tech job"}</h1>
          </div>
          <button className="secondary board-alerts" type="button" disabled={disabled} onClick={() => setDialog("alerts")}>
            <Bell size={16}/> Get alerts
          </button>
        </div>
        <div className="search-pane-head">
          <form className="keyword-search" onSubmit={(event) => {
            event.preventDefault();
            const query = keyword.trim();
            if (!disabled) send(query ? `Keyword search: ${query}` : "Clear keywords", { ...criteria, query });
          }}>
            <label className="sr-only" htmlFor="keyword">Direct keyword search</label>
            <Search size={18} aria-hidden="true"/>
            <input id="keyword" ref={keywordRef} value={keyword} onChange={(event) => setKeyword(event.target.value)} name="query" autoComplete="off" enterKeyHint="search" maxLength={200} placeholder="Role, company, or skill…"/>
            <button type="submit" className="primary" disabled={disabled} aria-label="Run keyword search">Search</button>
          </form>
          <button className="secondary filter-button" type="button" onClick={() => setDialog("filters")} disabled={disabled} aria-label="Filters" aria-haspopup="dialog">
            <SlidersHorizontal size={17}/> Filters
          </button>
          <button className="icon-button" type="button" onClick={() => void newSearch()} disabled={disabled} aria-label="New search" title="New search">
            <Plus size={19}/>
          </button>
        </div>
        <div className="board-shortcuts">
          <label className="stage-select"><span className="sr-only">Career stage</span>
            <select value={stage} disabled={disabled}
              onChange={(event) => send("Apply search filters", { ...criteria, career_stage: event.target.value as Criteria["career_stage"] })}>
              {searchableStages.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              <option value="all">Early career</option>
            </select>
          </label>
          <label className="geography-select"><span className="sr-only">Hiring geography</span>
            <select disabled={disabled}
              value={worldwideOnly ? "world" : remoteOnly ? "india" : globalRemote && !criteria.locations.length ? "remote" : criteria.locations.length || criteria.placement ? "custom" : ""}
              onChange={(event) => {
                const choice = event.target.value;
                if (choice === "custom") { setDialog("filters"); return; }
                send("Apply search filters", {
                  ...criteria,
                  career_stage: choice === "remote" || choice === "world" ? "any" : stage,
                  placement: choice === "remote" || choice === "world" ? "remote" : null,
                  locations: choice === "india" || choice === "world" ? [{ mode: "remote", country: choice === "world" ? "WORLD" : "IN" }] : [],
                });
              }}>
              <option value="">Any location</option>
              <option value="remote">Global remote jobs</option>
              <option value="world">Worldwide only</option>
              <option value="india">Remote from India</option>
              <option value="custom">{criteria.locations.length || criteria.placement ? "Custom geography" : "Other locations…"}</option>
            </select>
          </label>
        </div>
        {active.length > 0 && <div className="active-filters" aria-label="Active filters">
          {active.map((item, index) => <button key={`${item}-${index}`} type="button" onClick={() => send(`Remove filter: ${item}`, removeFilter(criteria, String(item)))}
            disabled={disabled} aria-label={`Remove ${item} filter`}>{item}<X size={13}/></button>)}
          <button type="button" className="clear-filters" onClick={() => send("Apply search filters", browseDefaults)} disabled={disabled}>Clear all</button>
        </div>}
      </header>
      <section ref={resultsRef} className="results-pane" inert={compact && !!selectedId} aria-label="Search results" aria-busy={booting || !!pending}>
        <div className="result-list-head">
          <div>
            <h2 aria-live="polite">{booting ? "Loading roles…" : `${display.length.toLocaleString("en-IN")} ${display.length === 1 ? "role" : "roles"}`}</h2>
          </div>
          <div className="result-tools">
            {!!compare.length && <button type="button" className="secondary compare-selection" onClick={() => void openCompare()} disabled={compare.length < 2}>
              <GitCompareArrows size={16} aria-hidden="true"/> Compare {compare.length}
            </button>}
            <button className="text-button refine-toggle" type="button" aria-expanded={refining} aria-controls="refine-search"
              disabled={booting} onClick={() => {
                setRefining(!refining);
                if (!refining) requestAnimationFrame(() => refineRef.current?.focus());
              }}><MessageSquare size={15} aria-hidden="true"/> Refine this search</button>
          </div>
        </div>
        {error && <div className="inline-error" role="alert">{error}
          {retry && <button className="text-button" type="button" onClick={() => void submit(retry)}>Retry request</button>}
          {!conversation && !booting && <button className="text-button" type="button" onClick={() => void restore()}>Reconnect</button>}
          {conversation && !retry && <button className="text-button" type="button" onClick={() => void restore()}>Retry</button>}
        </div>}
        {notice && <p className="toast-message" role="status">{notice}
          {lastHidden && <button className="text-button" type="button" onClick={() => { void feedback(lastHidden, "clear"); setLastHidden(null); }}>Undo</button>}
        </p>}
        {warnings.map((warning) => <p key={warning} className="source-warning" role="status"><Info size={16}/>{warning}</p>)}
        {!booting && !display.length && !error && <div className="empty-results">
          <Search size={22}/><h2>{hasSearch ? "No roles match" : "No roles available"}</h2>
          <button type="button" className="text-button" onClick={() => keywordRef.current?.focus()}>Try a broader keyword</button>
        </div>}
        {booting && <div className="role-skeletons" aria-hidden="true">{[1, 2, 3, 4].map((row) => <div key={row}><i/><i/><i/></div>)}</div>}
        {suggestions.length > 0 && !booting && <section className="suggestion-list" aria-label="Try one filter change">
          <h2>Try one filter change</h2>
          {suggestions.map((suggestion) => <button key={suggestion.id} className="suggestion-row" type="button"
            disabled={disabled} onClick={() => send(`Apply search filters: ${suggestion.label}`, suggestion.criteria)}>
            <span>{suggestion.label}</span><small>{suggestion.eligible_count.toLocaleString("en-IN")} {suggestion.count_basis === "keyword" ? "matches" : "eligible before ranking"}</small>
          </button>)}
        </section>}
        {rejectedEarlier.length > 0 && !booting && <details className="earlier-results">
          <summary>Check an earlier result</summary>
          {rejectedEarlier.map((card) => <button key={card.id} type="button" onClick={() => selectCard(card)}>{card.title}</button>)}
        </details>}
        <div className="role-list">
          {display.map((card, index) => <JobCard key={card.id} card={card} criteria={criteria} number={index + 1} busy={feedbackPending === card.id}
            selected={selectedId === card.id} onEvidence={() => selectCard(card)}
            onSave={() => void feedback(card, card.feedback === "saved" ? "clear" : "saved")}
            onHide={() => { if (card.feedback === "hidden") void feedback(card, "clear"); else { setHide(card); setReason(""); setDialog("hide"); } }}
            compared={compare.some((item) => item.id === card.id)}
            onCompare={() => setCompare((current) => current.some((item) => item.id === card.id) ? current.filter((item) => item.id !== card.id) : [...current.slice(-2), card])}
          />)}
        </div>
        {(visibleCards.length > visibleCount || nextCursor) && <button className="load-more" type="button" disabled={disabled}
          onClick={() => void loadMore()}>{loadingMore ? "Loading…" : "Load more"}</button>}
        <footer className="board-footer">
          {!signedIn && <p className="guest-retention">Guest data is kept for 7 days. <a href="/signup/">Create an account to keep it.</a></p>}
          <nav aria-label="Information">
            {mode?.data_mode === "live" && <a href="/programmes/">Hiring programmes</a>}
            <a href="/privacy/">Privacy</a><a href="/terms/">Terms</a>
          </nav>
        </footer>
        {mode?.data_mode === "fixture" && mode.agent_mode === "fixture" && mode.trace && last && <details className="tool-trace" key={last.trace_id} onToggle={(event) => {
          if (event.currentTarget.open && !trace) api(`/conversations/${conversation?.id}/traces/${last.trace_id}`).then(setTrace)
            .catch((failure) => setError(failure instanceof Error ? failure.message : "Could not load tool trace."));
        }}><summary>Tool trace</summary>{trace ? <pre>{JSON.stringify(trace, null, 2)}</pre> : <p role="status">Loading trace…</p>}</details>}
      </section>
      <section className="refine-pane" inert={compact && !!selectedId} id="refine-search" aria-label="Refine search" hidden={!refining}>
        <div className="refine-pane-head"><div><h2>Refine in a sentence</h2>
          {mode?.agent_mode === "fixture" && <p>Scripted requests follow the examples below.</p>}
          {mode?.agent_mode === "openai" && <p>Request text is sent to the configured model provider.</p>}</div>
        </div>
        {turnCount > 0 && <p className="latest-response" role="status">{conversation?.turns.at(-1)?.response.text}</p>}
        <details className="refine-history" open={turnCount === 0}>
          <summary>{turnCount ? `Search history (${turnCount})` : "What this search understands"}</summary>
          {turnCount > 0 ? <ol>{conversation?.turns.map((turn) => <li className={filterTurn(turn.message) ? "filter-turn" : ""} key={turn.response.id}>
            <p>{filterTurn(turn.message) ? turn.message.replace(/^Apply search filters$/, "Filters updated").replace(/^Keyword search: /, "Keyword search: ").replace(/^Remove filter: /, "Removed filter: ") : turn.message}</p>
            <p>{turn.response.text}</p>
            {turn.response.previous_result_reference && <small>Result {turn.response.previous_result_reference.position}: {turn.response.previous_result_reference.job_id}</small>}
            {turn.response.operation === "get_job_details" && turn.response.cards[0] &&
              <button className="text-button" type="button" onClick={() => selectCard(turn.response.cards[0])}>Check the earlier result</button>}
          </li>)}</ol> : mode?.agent_mode === "fixture" ? <ul className="fixture-examples">{examples.map(([label, prompt]) =>
            <li key={label}><button type="button" disabled={disabled} onClick={() => send(prompt)}>{label}</button></li>)}</ul> : <p>Describe a role, location, graduation year, pay or skill.</p>}
          {serviceDiagnostics && webBuildRevision !== "unknown" &&
            serviceDiagnostics.build_revision !== "unknown" &&
            webBuildRevision !== serviceDiagnostics.build_revision &&
            <p className="notice" role="status">
              This page build ({webBuildRevision}) differs from the API build ({serviceDiagnostics.build_revision}). Reload after deployment completes.
            </p>}
          <details className="service-diagnostics">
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
        </details>
        {pending && <p className="refine-pending" role="status">Checking your request…</p>}
        <form className="refine-composer" onSubmit={(event) => { event.preventDefault(); if (!disabled) send(message); }}>
          <label className="sr-only" htmlFor="refine-message">Refine your role search</label>
          <textarea id="refine-message" ref={refineRef} value={message} onChange={(event) => setMessage(event.target.value)} name="refinement" rows={2} maxLength={2000}
            placeholder="Describe what to change…" onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); if (!disabled) send(message); }
            }}/>
          <button type="submit" className="primary" disabled={disabled || !message.trim()}><ArrowUp size={17}/> Send</button>
        </form>
      </section>
      <section ref={detailRef} tabIndex={-1} className={`detail-pane${selectedId ? " is-open" : ""}`} aria-label="Role details">
        {detailError && <p className="inline-error" role="alert">{detailError} <button type="button" className="text-button" onClick={() => setDetailAttempt((value) => value + 1)}>Retry details</button></p>}
        {selectedCard ? <Evidence key={selectedCard.id} card={selectedCard} explanation={explanation} close={closeDetail} loading={detailLoading}
          saved={selectedSaved} saveBusy={feedbackPending === selectedCard.id} onSave={() => void feedback(selectedCard, selectedSaved ? "clear" : "saved")}/> :
          selectedId && <div className="detail-placeholder">
            <h2>{detailLoading || booting ? "Loading role" : "Role unavailable"}</h2>
            <button type="button" className="secondary" onClick={closeDetail}>Back to results</button>
          </div>}
      </section>
    </main>
    {dialog === "filters" && <Filters live={mode?.data_mode === "live" || globalRemote} criteria={criteria} close={() => setDialog(null)}
      apply={(updated) => { setDialog(null); send("Apply search filters", updated); }}
      remember={async (updated) => {
        try { await api("/me/profile", "PUT", { consent: true, preferences: updated }); setDialog(null); setNotice("Preferences saved for new searches."); }
        catch (failure) { setDialog(null); setError(failure instanceof Error ? failure.message : "Could not save preferences."); }
      }}/>}
    {dialog === "alerts" && <Dialog title="Get alerts for this search" close={() => { if (!savingAlert) setDialog(null); }}>
      <p>Save these filters as your preferences for future searches and daily alerts.</p>
      <div className="dialog-actions">
        <button className="secondary" type="button" disabled={savingAlert} onClick={() => setDialog(null)}>Cancel</button>
        <button className="primary" type="button" disabled={savingAlert} onClick={() => void saveAlertCriteria()}>
          {savingAlert ? "Saving…" : "Save and open alerts"}
        </button>
      </div>
    </Dialog>}
    {dialog === "compare" && <Compare cards={compare} fields={fields} close={() => setDialog(null)}/>}
    {dialog === "hide" && hide && <Dialog title={hide.career_stage && hide.career_stage !== "internship" ? "Hide role" : "Hide internship"} close={() => setDialog(null)}>
      <p>{hide.title} — {hide.company}</p>
      <label className="hide-reason">Reason (optional)<select value={reason} onChange={(event) => setReason(event.target.value)}>
        <option value="">Choose a reason</option><option value="too_senior">Too senior</option><option value="location">Location</option><option value="pay">Pay</option><option value="other">Other</option>
      </select></label>
      <div className="dialog-actions"><button className="secondary" type="button" onClick={() => setDialog(null)}>Cancel</button>
        <button className="primary" type="button" onClick={() => { setDialog(null); void feedback(hide, "hidden", reason); }}>
          {hide.career_stage && hide.career_stage !== "internship" ? "Hide role" : "Hide internship"}
        </button></div>
    </Dialog>}
  </AppShell>;
}
