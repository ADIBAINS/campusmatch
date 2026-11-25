"use client";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { ArrowUpRight, Bookmark, CalendarCheck, Check, CircleHelp, Eye, EyeOff, GitCompareArrows, MapPin, X } from "lucide-react";
import { api, type Card, type Criteria, type MinimumPay, careerStages, placements, fieldLabel, placeName, timestamp, verified } from "./types";

export function Dialog({ title, children, close, wide = false }: { title: string; children: ReactNode; close: () => void; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { ref.current?.showModal(); }, []);
  return <dialog ref={ref} className={wide ? "dialog wide" : "dialog"} aria-label={title} onCancel={(event) => { event.preventDefault(); close(); }}>
    <div className="dialog-head"><h2>{title}</h2><button className="icon-button" type="button" onClick={close} aria-label="Close dialog"><X size={19}/></button></div>
    {children}
  </dialog>;
}

export function JobCard({ card, number, onEvidence, onSave, onHide, onCompare, compared, busy }: {
  card: Card; number: number; onEvidence: () => void; onSave: () => void; onHide: () => void;
  onCompare: () => void; compared: boolean; busy: boolean;
}) {
  const initials = card.company.split(/\s+/).slice(0, 2).map((part) => part[0]?.toUpperCase()).join("");
  const quote = card.evidence.find((span) => span.field === "eligibility") ?? card.evidence.find((span) => span.field === "location") ??
    card.evidence.find((span) => ["relocation", "experience", "pay", "skills"].includes(span.field));
  const internship = card.career_stage === "internship" || (!card.career_stage && card.source_mode === "fixture");
  const kind = internship ? "Internship" : card.career_stage === "graduate" ? "New graduate" : card.career_stage === "junior" ? "Early career" : null;
  const relocation = card.evidence.find((span) => span.field === "relocation");
  const saved = card.feedback === "saved";
  const hidden = card.feedback === "hidden";
  const displayBoardValue = (value: unknown) => Array.isArray(value) ? value.join(", ") :
    value && typeof value === "object" ? JSON.stringify(value) : String(value);
  return <article className="job-card" aria-label={card.title}>
    <div className="job-top">
      <div className={`monogram mark-${(number - 1) % 4}`} aria-hidden>{initials}</div>
      <div className="job-heading"><p className="job-employer">{card.company}</p><h3>{card.title}</h3></div>
      <button className={`icon-button save ${saved ? "selected" : ""}`} title={saved ? "Remove bookmark" : internship ? "Save internship" : "Save role"}
        aria-label={saved ? "Remove bookmark" : internship ? "Save internship" : "Save role"} aria-pressed={saved} onClick={onSave}
        disabled={busy || hidden}><Bookmark size={19} fill={saved ? "currentColor" : "none"}/></button>
    </div>
    <div className="facts">
      {kind && <span className="fact job-kind">{kind}</span>}
      {relocation && <span className="fact" title={relocation.quote}>Visa or relocation support</span>}
      {card.source_mode === "fixture" && <span className="fact">Demo listing</span>}
      {card.board_fields.filter((field) => field.field === "workplace_type" || field.field === "location")
        .map((field) => <span className="fact" key={field.field}>{field.label}: {displayBoardValue(field.value)}</span>)}
      <span className="fact"><MapPin size={14}/>{card.locations.map(placeName).join(" · ") || "Location unspecified"}</span>
      <span className={`fact ${card.pay_status === "paid" ? "paid" : "uncertain"}`}>{card.pay}</span>
      {hidden && <span className="fact uncertain">Hidden</span>}
      {card.status !== "open" && <span className="fact uncertain">{card.status === "closed" ? "Closed" : "Verification overdue"}</span>}
      {card.status === "open" && card.verification_status && card.verification_status !== "verified" &&
        <span className="fact uncertain">{card.verification_status === "suspect" ? "Unverified · check listing" : "Unverified"}</span>}
    </div>
    <div className="eligibility">{card.unknowns.includes("eligibility") ? <CircleHelp size={15}/> : <CalendarCheck size={15}/>} {card.eligibility}</div>
    {quote && <blockquote className="job-evidence"><cite>Employer quote</cite><p>“{quote.quote}”</p></blockquote>}
    <div className="job-footer">
      {card.url && card.status !== "closed" && <a className="primary job-apply" href={card.url} target="_blank" rel="noopener noreferrer">
        {card.source_mode === "fixture" ? "Employer site" : "Apply"} <ArrowUpRight size={15}/>
      </a>}
      <button className="text-button" onClick={onEvidence}><Eye size={16}/> View evidence</button>
      <div className="job-actions">
        <button className={`icon-button ${compared ? "selected" : ""}`} aria-pressed={compared} onClick={onCompare} aria-label={compared ? "Remove from comparison" : "Add to comparison"} title="Compare"><GitCompareArrows size={17}/></button>
        <button className="icon-button" onClick={onHide} disabled={busy} aria-label={hidden ? (internship ? "Unhide internship" : "Unhide role") : (internship ? "Hide internship" : "Hide role")} title={hidden ? "Unhide" : "Hide"}><EyeOff size={17}/></button>
      </div>
      <span className="verification">Source checked {verified(card.last_verified)}</span>
    </div>
  </article>;
}

export function Evidence({ card, close, explanation }: {
  card: Card; close: () => void; explanation?: import("./types").EligibilityExplanation;
}) {
  const [current, setCurrent] = useState(card);
  const [revisionCheckFailed, setRevisionCheckFailed] = useState(false);
  useEffect(() => { setCurrent(card); }, [card]);
  useEffect(() => {
    let active = true;
    let checking = false;
    async function checkRevision() {
      if (checking || document.visibilityState === "hidden") return;
      checking = true;
      try {
        const latest = await api<Card>(`/jobs/${encodeURIComponent(current.id)}`);
        if (!active) return;
        setRevisionCheckFailed(false);
        if (latest.revision !== current.revision) {
          setCurrent({ ...latest, revision_changed: true });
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
  }, [current.id, current.revision]);
  return <Dialog title="Employer evidence" close={close}>
    {current.revision_changed && <p className="notice" role="status">This posting changed after these results were generated. You are viewing the latest revision.</p>}
    {revisionCheckFailed && <p className="notice" role="status">CampusMatch could not check for posting updates.</p>}
    <div className="detail-title"><h3>{current.title}</h3><p>{current.company} · Revision {current.revision} · {current.status === "open" ? "Open" : current.status === "closed" ? "Closed" : "Verification overdue"}</p></div>
    {!!current.board_fields.length && <section><h4>Employer board fields</h4>
      {current.board_fields.map((field, index) => <p key={`${field.field}/${index}`}><strong>{field.label}:</strong> {Array.isArray(field.value) ? field.value.join(", ") :
        field.value && typeof field.value === "object" ? JSON.stringify(field.value) : String(field.value)}
        {field.message && <span className="muted"> {field.message}</span>}</p>)}
    </section>}
    {current.description !== undefined && <section><h4>Employer description</h4>
      <div className="employer-description">{current.description === null
        ? "Description unavailable for this stored revision."
        : current.description || "No description was included in this revision."}</div>
    </section>}
    {current.first_seen && current.last_checked && <section><h4>Posting dates</h4>
      <p>Created on employer's board: {current.created_on_board ? timestamp(current.created_on_board) : "No parsed creation timestamp available"}</p>
      <p>First seen by CampusMatch: {timestamp(current.first_seen)}</p>
      <p>Last checked: {timestamp(current.last_checked)}</p>
    </section>}
    {current.old_posting_warning && <p className="notice" role="note">{current.old_posting_warning.message}</p>}
    {!!current.skills.length && <section><h4>Skills detected by CampusMatch</h4><p>{current.skills.join(", ")}</p></section>}
    {!!current.stated_requirements?.length && <section><h4>Requirements stated by employer</h4>
      {current.stated_requirements.map((requirement, index) => <p key={`${index}/${requirement.text}`}>
        “{requirement.text}” {requirement.message && <span className="muted">{requirement.message}</span>}
      </p>)}
    </section>}
    <section><h4>CampusMatch classification</h4>
      <p>Role family: {current.classification.role} · Seniority: {current.classification.seniority} · Technical discipline: {current.classification.technical_discipline ?? "uncertain"}</p>
    </section>
    {current.evidence.map((span) => <blockquote key={`${span.field}/${span.start}`}><strong>Employer quote · {fieldLabel[span.field]}</strong><p>“{span.quote}”</p><small>Source characters {span.start}–{span.end}</small></blockquote>)}
    {current.unknowns.length > 0 && <p className="muted">Unspecified in the listing · {current.unknowns.map((item) => item.replace("_", " ")).join(", ")}</p>}
    {!!current.verification_reasons?.length && <details>
      <summary>Listing verification</summary>
      <ul>{current.verification_reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>
    </details>}
    {explanation && <details open={!explanation.eligible}>
      <summary>Match against your current filters</summary>
      {explanation.eligible ? <p>This posting meets the current eligibility filters.</p> :
        <ul>{explanation.reasons.map((reason) => <li key={reason.id}>
          {reason.message}
          {reason.evidence.map((span) => <p key={span.start}>“{span.quote}”</p>)}
        </li>)}</ul>}
    </details>}
    <div className="detail-footer">
      {current.url && <a className="primary" href={current.url} target="_blank" rel="noopener noreferrer">
        {current.source_mode === "fixture" ? "Employer listing" : "Apply on employer site"} <ArrowUpRight size={16}/>
      </a>}
    </div>
  </Dialog>;
}

export function Compare({ cards, fields, close }: { cards: Card[]; fields: string[]; close: () => void }) {
  function value(card: Card, field: string) {
    if (field === "pay") return card.pay;
    if (field === "eligibility") return card.eligibility;
    if (field === "location") return card.locations.map(placeName).join(", ") || "Unspecified";
    return card.skills.join(", ") || "Unspecified";
  }
  return <Dialog title="Compare internships" close={close} wide>
    {cards.some((card) => card.revision_changed) && <p className="notice" role="status">One or more postings changed after these results were generated. The comparison uses the latest revisions.</p>}
    <div className="comparison">
      {cards.map((card) => <section key={card.id}><h3>{card.title}</h3><p className="muted">{card.company} · {card.status}</p>
        <dl>{fields.map((field) => <div key={field}><dt>{fieldLabel[field]}</dt><dd>{value(card, field)}
          {card.evidence.filter((span) => span.field === field).map((span) => <p className="muted" key={span.start}>“{span.quote}”</p>)}</dd></div>)}</dl>
      </section>)}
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
      <label>Keywords<input name="query" defaultValue={criteria.query} placeholder="API, Python, observability…" maxLength={200}/></label>
      <label>Role<select name="role" defaultValue={criteria.role ?? ""}>
        <option value="">Any engineering role</option>{["backend", "frontend", "data", "mobile", "security", "fullstack", "other"].map((role) => <option key={role}>{role}</option>)}
      </select></label>
      {live && <>
        <label>Career stage<select name="career_stage" defaultValue={criteria.career_stage ?? "internship"}>
          {Object.entries(careerStages).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select></label>
        <label>Work opportunity<select name="placement" defaultValue={criteria.placement ?? ""}>
          {Object.entries(placements).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          <option value="">Any location</option>
        </select></label>
      </>}
      <label>Office cities<input name="cities" defaultValue={criteria.locations.flatMap((item) => item.mode === "office" ? [item.city] : []).join(", ")} placeholder="Delhi NCR, Bengaluru…"/></label>
      <fieldset><legend>Remote locations</legend>
        {[["IN", "India"], ["US", "US"], ["WORLD", "Worldwide"]].map(([country, label]) => <label className="checkbox" key={country}><input type="checkbox" name="remote" value={country} defaultChecked={countries.includes(country)}/>{label}</label>)}
      </fieldset>
      <label>Graduation year<input name="year" type="number" min={2000} max={2100} defaultValue={criteria.graduation_year ?? ""} placeholder="2028"/></label>
      <label className="checkbox"><input name="explicit" type="checkbox" defaultChecked={criteria.explicit_eligibility}/> Require explicit employer acceptance</label>
      <label>Pay<select name="pay" defaultValue={criteria.pay_policy === "min_amount" ? "confirmed_paid" : criteria.pay_policy}><option value="any">Any pay status</option><option value="confirmed_paid">Confirmed paid</option><option value="unpaid">Unpaid</option></select></label>
      <fieldset className="pay-input"><legend>Minimum pay</legend>
        <input name="minimum" type="number" min={1} max={100000000} aria-label="Minimum amount" defaultValue={criteria.minimum_pay?.amount ?? ""} placeholder="Amount"/>
        <select name="currency" aria-label="Currency" defaultValue={criteria.minimum_pay?.currency ?? "INR"}>{["INR", "USD", "EUR", "GBP"].map((item) => <option key={item}>{item}</option>)}</select>
        <select name="period" aria-label="Pay period" defaultValue={criteria.minimum_pay?.period ?? "month"}>{["month", "year", "hour", "week"].map((item) => <option key={item}>{item}</option>)}</select>
      </fieldset>
      <label>Preferred skills<input name="preferred" defaultValue={criteria.preferred_skills.join(", ")} placeholder="Go, SQL…"/></label>
      <label>Required skills<input name="required" defaultValue={criteria.required_skills.join(", ")} placeholder="PostgreSQL…"/></label>
      <div className="dialog-actions">
        {!profileOnly && <button className="primary" type="submit" value="apply"><Check size={17}/> Apply filters</button>}
        <button className={profileOnly ? "primary" : "secondary"} type="submit" value="remember"><Bookmark size={16}/> Save preferences</button>
      </div>
    </form>
  </Dialog>;
}
