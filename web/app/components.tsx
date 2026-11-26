"use client";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { ArrowLeft, ArrowUpRight, Bookmark, Check, EyeOff, GitCompareArrows, MapPin, X } from "lucide-react";
import { api, type Card, type Criteria, type MinimumPay, careerStages, placements, compareFields, fieldLabel, hiringLocation, careerStage, compensation, graduation, timestamp, emptyCriteria } from "./types";

function boardValue(value: unknown) {
  return Array.isArray(value) ? value.join(", ") :
    value && typeof value === "object" ? JSON.stringify(value) : String(value);
}

export function Dialog({ title, children, close, wide = false }: { title: string; children: ReactNode; close: () => void; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    dialog?.showModal();
    return () => { if (opener?.isConnected) opener.focus(); };
  }, []);
  return <dialog ref={ref} className={wide ? "dialog wide" : "dialog"} aria-label={title}
    onKeyDown={(event) => {
      if (event.key !== "Tab") return;
      const dialog = event.currentTarget;
      const items = [...dialog.querySelectorAll<HTMLElement>(
        'a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])',
      )].filter((item) => item.tabIndex >= 0 && item.getClientRects().length > 0);
      const first = items[0];
      const last = items.at(-1);
      if (!first || !last) return;
      if (event.shiftKey && (document.activeElement === first || document.activeElement === dialog)) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && (document.activeElement === last || document.activeElement === dialog)) {
        event.preventDefault();
        first.focus();
      }
    }}
    onCancel={(event) => { event.preventDefault(); close(); }}>
    <div className="dialog-head"><h2>{title}</h2><button className="icon-button" type="button" onClick={close} aria-label="Close dialog"><X size={19}/></button></div>
    {children}
  </dialog>;
}

export function JobCard({ card, criteria, number, onEvidence, onSave, onHide, onCompare, compared, busy, selected }: {
  card: Card; criteria: Criteria; number: number; onEvidence: () => void; onSave: () => void; onHide: () => void;
  selected: boolean; onCompare: () => void; compared: boolean; busy: boolean;
}) {
  const internship = card.career_stage === "internship" || (!card.career_stage && card.source_mode === "fixture");
  const saved = card.feedback === "saved";
  const decision = criteria.graduation_year
    ? card.evidence.find(({ field }) => field === "eligibility")?.quote ?? graduation(card)
    : criteria.pay_policy !== "any" || criteria.minimum_pay ? compensation(card) : careerStage(card);
  return <article className={`job-row${selected ? " is-selected" : ""}`} aria-label={card.title} data-index={number - 1} data-job-id={card.id}>
    <div className="job-row-copy">
      <h3><button className="job-title-button" type="button" onClick={onEvidence} aria-current={selected ? "true" : undefined}>{card.title}</button></h3>
      <p className="job-company">{card.company}</p>
      <p className="job-location"><MapPin size={14} aria-hidden="true"/>{hiringLocation(card)}</p>
      <p className="job-decision">{decision}</p>
      {card.status !== "open" || card.verification_status && card.verification_status !== "verified" ?
        <p className={`job-verification${card.status !== "open" ? " is-warning" : ""}`}>
          {card.status === "closed" ? "Closed" : card.status === "unverified" ? "Verification overdue" : card.verification_status === "suspect" ? "Check listing" : "Unverified"}
        </p> : null}
    </div>
    <div className="job-row-actions">
      <button className="icon-button" type="button" title={saved ? "Remove bookmark" : "Save"} aria-label={saved ? "Remove bookmark" : internship ? "Save internship" : "Save role"}
        aria-pressed={saved} onClick={onSave} disabled={busy}><Bookmark size={17} aria-hidden="true" fill={saved ? "currentColor" : "none"}/></button>
      <button className="icon-button" type="button" title={compared ? "Remove from comparison" : "Add to comparison"} onClick={onCompare}
        aria-pressed={compared} aria-label={compared ? "Remove from comparison" : "Add to comparison"}><GitCompareArrows size={17} aria-hidden="true"/></button>
      <button className="icon-button hide-row" type="button" title="Hide" onClick={onHide} disabled={busy}
        aria-label={internship ? "Hide internship" : "Hide role"}><EyeOff size={16} aria-hidden="true"/></button>
    </div>
  </article>;
}

export function Evidence({ card, close, explanation, loading = false, saved = false, saveBusy = false, onSave }: {
  card: Card; close: () => void; explanation?: import("./types").EligibilityExplanation;
  loading?: boolean; saved?: boolean; saveBusy?: boolean; onSave?: () => void;
}) {
  const [current, setCurrent] = useState(card);
  const [revisionCheckFailed, setRevisionCheckFailed] = useState(false);
  const latest = useRef(card);
  useEffect(() => {
    const previous = latest.current;
    const sameJob = previous.id === card.id;
    if (sameJob && card.revision < previous.revision) return;
    const next = {
      ...card,
      revision_changed: card.revision_changed || (sameJob &&
        (previous.revision_changed || card.revision > previous.revision)),
    };
    latest.current = next;
    setCurrent(next);
  }, [card]);
  useEffect(() => {
    let active = true;
    let checking = false;
    async function checkRevision() {
      if (checking || document.visibilityState === "hidden") return;
      checking = true;
      try {
        const fetched = await api<Card>(`/jobs/${encodeURIComponent(latest.current.id)}`);
        if (!active || fetched.id !== latest.current.id) return;
        setRevisionCheckFailed(false);
        if (fetched.revision > latest.current.revision) {
          latest.current = { ...fetched, revision_changed: true };
          setCurrent(latest.current);
        }
      } catch {
        if (active) setRevisionCheckFailed(true);
      } finally {
        checking = false;
      }
    }
    const onVisibilityChange = () => {
      if (document.visibilityState === "visible") void checkRevision();
    };
    document.addEventListener("visibilitychange", onVisibilityChange);
    void checkRevision();
    const interval = window.setInterval(() => void checkRevision(), 60_000);
    return () => {
      active = false;
      document.removeEventListener("visibilitychange", onVisibilityChange);
      window.clearInterval(interval);
    };
  }, [current.id]);
  const facts = [
    { field: "location", label: "Hiring location", value: hiringLocation(current) },
    { field: "experience", label: "Career stage", value: careerStage(current), note: "CampusMatch classification" },
    { field: "eligibility", label: "Graduation year", value: current.unknowns.includes("eligibility") ? "Not specified" : current.eligibility },
    { field: "pay", label: "Compensation", value: compensation(current) },
  ];
  const supporting = current.evidence.filter(({ field }) => !facts.some((fact) => fact.field === field));
  return <section className="evidence-detail" aria-label="Employer evidence">
    <button className="text-button detail-back" type="button" onClick={close}><ArrowLeft size={17} aria-hidden="true"/> Back to results</button>
    <header className="detail-header">
      <div>
        <h2>{current.title}</h2>
        <p className="detail-company">{current.company}</p>
        <p className="detail-location"><MapPin size={16} aria-hidden="true"/>{hiringLocation(current)}</p>
      </div>
    </header>
    <div className="detail-actions">
      {current.url && <a className="primary" href={current.url} target="_blank" rel="noopener noreferrer">Apply on employer site <ArrowUpRight size={16} aria-hidden="true"/></a>}
      {onSave && <button className="secondary" type="button" aria-pressed={saved} disabled={saveBusy} onClick={onSave}>
        <Bookmark size={16} aria-hidden="true" fill={saved ? "currentColor" : "none"}/>{saved ? "Saved" : "Save"}
      </button>}
    </div>
    {current.revision_changed && <p className="notice" role="status">This posting changed after these results were generated. You are viewing the latest revision.</p>}
    {revisionCheckFailed && <p className="notice" role="status">CampusMatch could not check for posting updates.</p>}
    {loading && <p className="detail-loading" role="status">Loading source details…</p>}
    {current.status !== "open" && <p className="detail-status is-warning">{current.status === "closed" ? "This role is closed." : "Verification overdue."}</p>}
    <section className="confirmation" aria-labelledby="employer-confirmation">
      <h3 id="employer-confirmation">What the employer confirms</h3>
      <dl className="detail-facts">{facts.map(({ field, label, value, note }) => {
        const quote = current.evidence.find((span) => span.field === field)?.quote;
        return <div key={field}>
          <dt>{label}</dt>
          <dd><strong>{value}</strong>{note && <small>{note}</small>}
            {quote && <blockquote className="decision-quote">“{quote}”</blockquote>}
          </dd>
        </div>;
      })}</dl>
    </section>
    {current.description !== undefined && <section className="employer-description-section">
      <h3>Employer description</h3>
      <div className="employer-description">{current.description === null
        ? "Description unavailable for this stored revision."
        : current.description || "No description was included in this revision."}</div>
    </section>}
    {current.first_seen && current.last_checked && <section className="posting-dates">
      <h3>Posting dates</h3>
      <p>Created on employer&apos;s board: {current.created_on_board ? timestamp(current.created_on_board) : "No parsed creation timestamp available"}</p>
      <p>First seen by CampusMatch: {timestamp(current.first_seen)}</p>
      <p>Last checked: {timestamp(current.last_checked)}</p>
    </section>}
    {current.old_posting_warning && <p className="notice" role="note">{current.old_posting_warning.message}</p>}
    {!!supporting.length && <details className="employer-evidence">
      <summary>More employer excerpts</summary>
      {supporting.map((span) => <blockquote className="employer-quote" key={`${span.field}/${span.start}`}>
        <h4>{fieldLabel[span.field] ?? span.field}</h4>
        <p>“{span.quote}”</p>
      </blockquote>)}
    </details>}
    {!!current.stated_requirements?.length && <section className="stated-requirements">
      <h3>Requirements stated by employer</h3>
      {current.stated_requirements.map((requirement, index) => <p key={`${index}/${requirement.text}`}>
        “{requirement.text}” {requirement.message && <span className="muted">{requirement.message}</span>}
      </p>)}
    </section>}
    <section className="campusmatch-classification">
      <h3>CampusMatch classification</h3>
      <p>Role family: {current.classification.role} · Seniority: {current.classification.seniority} · Technical discipline: {current.classification.technical_discipline ?? "uncertain"}</p>
    </section>
    {current.unknowns.length > 0 && <section className="unspecified-fields">
      <h3>Not stated in the listing</h3>
      <p>{current.unknowns.map((item) => fieldLabel[item] ?? item.replaceAll("_", " ")).join(", ")}</p>
    </section>}
    {!!current.verification_reasons?.length && <section className="detail-reasons">
      <h3>Verification</h3>
      <p>{current.verification_status === "suspect" ? "Check these source details." : "Current verification notes."}</p>
      <ul>{current.verification_reasons.map((item) => <li key={item}>{item}</li>)}</ul>
    </section>}
    {explanation && <details className="filter-match" open={!explanation.eligible}>
      <summary>Match against your filters</summary>
      {explanation.eligible ? <p>This role meets the current eligibility filters.</p> :
        <ul>{explanation.reasons.map((reason) => <li key={reason.id}>
          <p>{reason.message}</p>
          {reason.evidence.map((span) => <blockquote className="employer-quote" key={span.start}>“<mark>{span.quote}</mark>”</blockquote>)}
        </li>)}</ul>}
    </details>}
    <details className="source-details">
      <summary>Source details</summary>
      <p>Revision {current.revision}</p>
      {current.url && <p><a href={current.url} target="_blank" rel="noopener noreferrer">View original listing</a></p>}
    {!!current.board_fields.length && <section className="employer-board-fields">
      <h3>Employer board fields</h3>
      {current.board_fields.map((field, index) => <p key={`${field.field}/${index}`}>
        <strong>{field.label}:</strong> {boardValue(field.value)}
        {field.message && <span className="muted"> {field.message}</span>}
      </p>)}
    </section>}

      {current.evidence.map((span) => <p key={`${span.field}-${span.start}`}>{fieldLabel[span.field] ?? span.field}: characters {span.start}–{span.end}</p>)}
    </details>
  </section>;
}

export function Compare({ cards, fields, close }: { cards: Card[]; fields: string[]; close: () => void }) {
  function value(card: Card, field: string) {
    if (field === "pay") return compensation(card);
    if (field === "eligibility") return graduation(card);
    if (field === "location") return hiringLocation(card);
    if (field === "career_stage") return careerStage(card);
    return card.skills.join(", ") || "Skills not stated";
  }
  return <Dialog title="Compare roles" close={close} wide>
    <div className="comparison-scroll" tabIndex={0} role="region" aria-label="Role comparison table">
      <table className="comparison-table">
        <thead><tr><th scope="col">Field</th>{cards.map((card) => <th key={card.id} scope="col">
          <strong>{card.title}</strong><span>{card.company}</span>
        </th>)}</tr></thead>
        <tbody>{[...new Set([...compareFields, ...fields])].map((field) => <tr key={field}><th scope="row">{field === "career_stage" ? "Career stage" : field === "location" ? "Hiring geography" : fieldLabel[field] ?? field}</th>{cards.map((card) => <td key={card.id}>
          <p>{value(card, field)}</p>
          {card.evidence.filter((span) => span.field === field).map((span) => <blockquote key={span.start}>“<mark>{span.quote}</mark>”</blockquote>)}
        </td>)}</tr>)}</tbody>
      </table>
    </div>
  </Dialog>;
}

function split(value: FormDataEntryValue | null) {
  return String(value ?? "").split(",").map((part) => part.trim()).filter(Boolean);
}

export function Filters({ criteria, apply, remember, close, profileOnly = false, live = false }: {
  criteria: Criteria; apply: (criteria: Criteria) => void; remember: (criteria: Criteria) => void; close: () => void; profileOnly?: boolean; live?: boolean;
}) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const button = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
    const locations: Criteria["locations"] = split(data.get("cities")).map((city) => ({ mode: "office", city }));
    for (const country of data.getAll("remote")) locations.push({ mode: "remote", country: String(country) });
    for (const country of split(data.get("remote-countries"))) locations.push({ mode: "remote", country: country.toUpperCase() });
    const amount = Number(data.get("minimum"));
    const result: Criteria = {
      ...criteria,
      query: String(data.get("query") ?? ""), role: String(data.get("role") || "") || null,
      locations, graduation_year: Number(data.get("year")) || null, explicit_eligibility: data.has("explicit"),
      pay_policy: amount && data.get("pay") !== "unpaid" ? "min_amount" : data.get("pay") as Criteria["pay_policy"],
      minimum_pay: amount ? { amount, currency: data.get("currency") as MinimumPay["currency"], period: data.get("period") as MinimumPay["period"] } : null,
      preferred_skills: split(data.get("preferred")), required_skills: split(data.get("required")),
    };
    if (live) {
      result.career_stage = data.get("career_stage") as Criteria["career_stage"];
      result.placement = String(data.get("placement") || "") as Criteria["placement"] || null;
    }
    (profileOnly || button?.value === "remember" ? remember : apply)(result);
  }
  const countries = criteria.locations.flatMap((item) => item.mode === "remote" ? [item.country] : []);
  return <Dialog title="Edit search filters" close={close}>
    <form className="filter-form" onSubmit={submit}>
      <div className="filter-groups">
        <fieldset className="filter-group"><legend>Role</legend>
          <label>Keywords<input name="query" defaultValue={criteria.query} placeholder="API, Python, observability…" maxLength={200}/></label>
          <label>Role family<select name="role" defaultValue={criteria.role ?? ""}>
            <option value="">Any role</option>{["backend", "frontend", "data", "mobile", "security", "fullstack", "other"].map((role) => <option key={role}>{role}</option>)}
          </select></label>
          {live && <label>Career stage<select name="career_stage" defaultValue={criteria.career_stage ?? "internship"}>
            {Object.entries(careerStages).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select></label>}
        </fieldset>
        <fieldset className="filter-group"><legend>Location</legend>
          <label>Office cities<input name="cities" defaultValue={criteria.locations.flatMap((item) => item.mode === "office" ? [item.city] : []).join(", ")} placeholder="Delhi NCR, Bengaluru…"/></label>
          <fieldset><legend>Remote work</legend>
            {[["IN", "India"], ["US", "US"], ["WORLD", "Worldwide"]].map(([country, label]) =>
              <label className="checkbox" key={country}><input type="checkbox" name="remote" value={country} defaultChecked={countries.includes(country)}/>{label}</label>)}
          </fieldset>
          {live && <label>Other remote countries<input name="remote-countries"
            defaultValue={countries.filter((code) => !["IN", "US", "WORLD"].includes(code)).join(", ")}
            placeholder="CA, GB, DE" pattern="[A-Za-z]{2}( *, *[A-Za-z]{2})*"/></label>}
          {live && <label>Work arrangement<select name="placement" defaultValue={criteria.placement ?? ""}>
            <option value="">Any work arrangement</option>
            {Object.entries(placements).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select></label>}
        </fieldset>
        <fieldset className="filter-group"><legend>Eligibility</legend>
          <label>Graduation year<input name="year" type="number" min={2000} max={2100} inputMode="numeric" defaultValue={criteria.graduation_year ?? ""} placeholder={live ? undefined : "2028"}/></label>
          <label className="checkbox"><input name="explicit" type="checkbox" defaultChecked={criteria.explicit_eligibility}/> Require explicit employer acceptance</label>
        </fieldset>
        <fieldset className="filter-group"><legend>Pay</legend>
          <label>Pay status<select name="pay" defaultValue={criteria.pay_policy === "min_amount" ? "confirmed_paid" : criteria.pay_policy}>
            <option value="any">Any pay status</option><option value="confirmed_paid">Confirmed paid</option><option value="unpaid">Unpaid</option>
          </select></label>
          <div className="pay-input">
            <label>Minimum pay<input name="minimum" type="number" min={1} max={100000000} inputMode="decimal" defaultValue={criteria.minimum_pay?.amount ?? ""} placeholder="Amount"/></label>
            <label>Currency<select name="currency" defaultValue={criteria.minimum_pay?.currency ?? "INR"}>{["INR", "USD", "EUR", "GBP"].map((item) => <option key={item}>{item}</option>)}</select></label>
            <label>Period<select name="period" defaultValue={criteria.minimum_pay?.period ?? "month"}>{["month", "year", "hour", "week"].map((item) => <option key={item}>{item}</option>)}</select></label>
          </div>
        </fieldset>
        <fieldset className="filter-group"><legend>Skills</legend>
          <label>Preferred skills<input name="preferred" defaultValue={criteria.preferred_skills.join(", ")} placeholder="Go, SQL…"/></label>
          <label>Required skills<input name="required" defaultValue={criteria.required_skills.join(", ")} placeholder="PostgreSQL…"/></label>
        </fieldset>
      </div>
      <div className="filter-footer">
        {!profileOnly && <button className="text-button" type="button" onClick={() => apply(live ? { ...emptyCriteria, career_stage: "any" } : emptyCriteria)}>Clear all</button>}
        {!profileOnly && <button className="primary" type="submit" value="apply"><Check size={16}/> Apply</button>}
        <button className={profileOnly ? "primary" : "secondary"} type="submit" value="remember"><Bookmark size={16}/> Save preferences</button>
      </div>
    </form>
  </Dialog>;
}
