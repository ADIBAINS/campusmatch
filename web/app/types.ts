export type Place = { mode: "office"; city: string } | { mode: "remote"; country: string };
export type MinimumPay = { amount: number; currency: "INR" | "USD" | "EUR" | "GBP"; period: "month" | "year" | "hour" | "week" };
export const careerStages = { internship: "Internships", graduate: "New graduates", junior: "Full-time · up to 3 years", all: "All early-career roles", any: "All experience levels" } as const;
export const placements = {
  remote: "Remote jobs",
  hybrid: "Hybrid jobs",
  onsite: "On-site jobs",
  accessible: "India, worldwide remote and relocation",
  india_onsite: "On-site in India",
  india_remote: "Remote in India",
  worldwide: "Remote worldwide",
  relocation: "Visa or relocation support",
} as const;
export type Criteria = {
  career_stage?: keyof typeof careerStages;
  placement?: keyof typeof placements | null;
  query: string; role: string | null; graduation_year: number | null; locations: Place[];
  pay_policy: "any" | "confirmed_paid" | "min_amount" | "unpaid"; minimum_pay: MinimumPay | null;
  explicit_eligibility: boolean; required_skills: string[]; preferred_skills: string[];
};
export const emptyCriteria: Criteria = {
  query: "", role: null, graduation_year: null, locations: [], pay_policy: "any",
  minimum_pay: null, explicit_eligibility: false, required_skills: [], preferred_skills: [],
};
export type Card = {
  id: string; revision: number; title: string; company: string; status: "open" | "closed" | "unverified";
  revision_changed?: boolean;
  source_mode: "fixture" | "live"; career_stage?: "internship" | "graduate" | "junior" | "advanced" | "unknown"; pay: string; pay_status: string;
  classification: { role: string; seniority: string; technical_discipline: string | null };
  locations: { mode: "office" | "remote"; place: string }[];
  board_fields: {
    source_kind: "employer_board_field"; field: string; label: string; value: unknown;
    message?: string | null;
  }[];
  description?: string | null;
  created_on_board?: string | null;
  first_seen?: string;
  last_checked?: string;
  old_posting_warning?: { age_days: number; threshold_days: number; message: string } | null;
  stated_requirements?: { text: string; interpreted: boolean; message: string | null }[];
  eligibility: string; skills: string[]; unknowns: string[]; last_verified: string; url: string | null;
  feedback: "saved" | "hidden" | null; evidence: { source_kind: "employer_quote"; field: string; quote: string; start: number; end: number }[];
  verification_status?: "verified" | "unverified" | "suspect";
  verification_reasons?: string[];
};
export type Turn = {
  id: string; state_version: number; text: string; filter_chips: Criteria;
  cards: Card[]; warnings: string[]; trace_id: string;
  previous_result_reference: { turn_id: string; position: number; job_id: string } | null;
  operation: "search_jobs" | "get_job_details" | "compare_jobs" | "clarify"; compared_fields: string[];
  suggestions?: SearchSuggestion[];
};
export type SearchSuggestion = {
  id: string; label: string; eligible_count: number; count_basis: "keyword" | "eligibility"; criteria: Criteria;
};
export type EligibilityExplanation = {
  eligible: boolean;
  reasons: { id: string; message: string; evidence: Card["evidence"] }[];
};
export type Conversation = { id: string; state_version: number; filter_chips: Criteria; turns: { message: string; response: Turn }[] };
export type Mode = { data_mode: "fixture" | "live"; agent_mode: "fixture" | "openai"; trace: boolean };
export type ServiceDiagnostics = {
  build_revision: string;
  normalizer_version: string;
  outdated_revisions: number;
  worker: {
    status: "healthy" | "stale" | "unknown";
    started_at: string | null;
    last_heartbeat_at: string | null;
    age_seconds: number | null;
    build_revision: string | null;
    normalizer_version: string | null;
  };
};
export const fieldLabel: Record<string, string> = { location: "Location", pay: "Compensation", eligibility: "Graduation", skills: "Skills", discipline: "Technical discipline", experience: "Experience", relocation: "Visa and relocation" };
export const compareFields = ["location", "career_stage", "eligibility", "pay", "skills"];

const regionNames = new Intl.DisplayNames(["en"], { type: "region" });

export function hiringLocation(card: Card) {
  const workplace = String(card.board_fields.find(({ field }) => field === "workplace_type")?.value ?? "").toLowerCase();
  const raw = card.board_fields.find(({ field }) => field === "location")?.value;
  const offices = card.locations.filter(({ mode }) => mode === "office").map(({ place }) => place);
  const remote = card.locations.filter(({ mode }) => mode === "remote").map(({ place }) =>
    place === "WORLD" ? "Worldwide" : /^[A-Z]{2}$/.test(place) ? regionNames.of(place) ?? place : place);
  const location = typeof raw === "string" ? raw.trim() : "";
  if (workplace === "hybrid" || ["onsite", "on-site"].includes(workplace)) {
    const arrangement = workplace === "hybrid" ? "Hybrid" : "On-site";
    return `${arrangement} · ${location || offices.join(", ") || "location not stated"}`;
  }
  if (remote.length) {
    const label = `Remote · ${remote.join(", ")}`;
    return offices.length ? `${label}; office · ${offices.join(", ")}` : label;
  }
  if (workplace === "remote" || /^remote(?:$|\s*[-,:·(])/i.test(location) || /^work from home$/i.test(location)) {
    if (/^remote\s*[-,:·]\s*\S/i.test(location)) return `Remote · ${location.replace(/^remote\s*[-,:·]\s*/i, "")}`;
    return "Remote · hiring region unspecified";
  }
  return location || (offices.length ? `Office · ${offices.join(", ")}` : "Location not stated");
}

export function careerStage(card: Card) {
  return ({
    internship: "Internship", graduate: "New graduate", junior: "Junior",
    advanced: "Experienced", unknown: "Career stage unclear",
  } as const)[card.career_stage ?? "unknown"];
}

export function compensation(card: Card) {
  return card.unknowns.includes("pay") ? "Pay not stated" : card.pay;
}

export function graduation(card: Card) {
  return card.unknowns.includes("eligibility") ? "Eligibility not stated" : card.eligibility;
}


export class ApiError extends Error {
  constructor(message: string, public status: number, public retryable = false) { super(message); }
}

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/v1${path}`, {
      method, headers: { "X-CampusMatch": "1", ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
      body: body === undefined ? undefined : JSON.stringify(body), cache: "no-store",
    });
  } catch {
    throw new ApiError("CampusMatch is unreachable. Check that the API is running.", 503, true);
  }
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = typeof data?.detail === "string" ? data.detail : data?.detail?.[0]?.msg;
    throw new ApiError(detail ?? "Something went wrong. Try again.", response.status,
      response.status === 503 || response.headers.has("Retry-After"));
  }
  return data as T;
}

export function placeName(place: {mode: string; place: string}) {
  if (place.mode === "office") return `${place.place} office`;
  return place.place === "WORLD" ? "Remote · worldwide" : `Remote · ${place.place === "IN" ? "India" : place.place === "US" ? "US only" : place.place}`;
}
export function verified(value: string) {
  return new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }).format(new Date(value));
}

export function timestamp(value: string) {
  return `${new Intl.DateTimeFormat("en-IN", {
    dateStyle: "medium", timeStyle: "short", timeZone: "UTC",
  }).format(new Date(value))} UTC`;
}

export function criteriaChips(criteria: Criteria) {
  return [
    criteria.career_stage && criteria.career_stage !== "internship" && criteria.career_stage !== "any" ? careerStages[criteria.career_stage] : null,
    criteria.placement ? placements[criteria.placement] : null,
    criteria.role, criteria.query !== criteria.role ? criteria.query : null,
    ...criteria.locations.map((p) => p.mode === "office" ? p.city : p.country === "IN" ? "Remote within India" : p.country === "WORLD" ? "Remote worldwide" : `Remote · ${p.country}`),
    criteria.graduation_year && `Class of ${criteria.graduation_year}`,
    criteria.pay_policy === "confirmed_paid" ? "Confirmed paid" : criteria.pay_policy === "unpaid" ? "Unpaid" : "",
    criteria.explicit_eligibility && "Explicit eligibility",
    criteria.minimum_pay && `${criteria.minimum_pay.currency} ${criteria.minimum_pay.amount.toLocaleString("en-IN")} / ${criteria.minimum_pay.period} minimum`,
    ...criteria.preferred_skills.map((skill) => `Prefer ${skill}`), ...criteria.required_skills.map((skill) => `Require ${skill}`),
  ].filter(Boolean);
}
