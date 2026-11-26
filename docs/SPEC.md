# CampusMatch product and search contracts

Engineering internships and early-career roles for students in India. Browse and filter employer listings, refine a search in chat, and inspect the evidence behind the matches.

## Data and eligibility

### Fixtures

Fictional listings with stable IDs, explicit employer text, fixed timestamps, source URLs under example.org and known evidence spans. A-H are internships on backend and API teams. A and E explicitly list PostgreSQL; B lists Go. The frozen clock is the reference time for freshness (48 hours by default).

| ID | Location | Compensation | Graduation rule | Type and state |
|---|---|---|---|---|
| A | Gurugram office | ₹20,000/month | Explicitly includes 2028 | Internship, active |
| B | Remote within India | Paid, amount undisclosed | Unspecified | Internship, active |
| C | Remote within US only | Paid | Includes 2028 | Internship, active |
| D | Noida office | Unpaid | Includes 2028 | Internship, active |
| E | Delhi office | Paid | Includes 2028 | Internship, closes during replay |
| F | Remote within India | Undisclosed | Unspecified | Internship, active |
| G (new) | Gurugram office | ₹25,000/month | Explicit: 2026 graduates only | Internship, active |
| H (new) | Delhi office | Paid | Includes 2028 | Internship, last seen 72 h before the frozen clock |
| I (new) | Delhi office | Paid | Includes 2028 | Full-time role, active |

G, H and I must never appear in any turn below. G is an explicit graduation conflict, H is stale, I is not an internship. They exist so that removing those filters fails a test.

### Conversation oracle

| Turn or event | Expected behavior on this corpus |
|---|---|
| "I graduate in 2028. Find backend internships in Delhi NCR. I know Go and SQL." | Eligible IDs A, D, E. Skills are preferences; salary is unrestricted. |
| "Remote within India works too. Only show confirmed paid roles." | Eligible IDs A, B, E. Retain the office locations and skills. Include B with an eligibility-unknown label. |
| "Why is the second one here? Am I eligible?" | Read position two from the previous displayed ordering and use that job's current facts. In a separate test, pin the previous order to A, B, E and assert the answer says B's graduation rule is unspecified. |
| "Only roles that explicitly accept my batch." | A and E remain. |
| Source confirms E closed; repeat search | Only A remains. Looking up the earlier E card identifies it as closed. |
| "Actually, remote only." | Empty result under the active paid and explicit-year requirements. Retain all three conditions until the user changes them. |

Commit at least ten deterministic conversation cases. Include add versus replace, clear pay filter, salary ambiguity, two sessions belonging to different users, duplicate submission, legitimate empty results and provider timeout. Assert eligibility sets separately from exact ordered results; preserve exact ordering only where ranking itself or a prior-result reference is under test.

Define `pay_policy` as an enum: `any`, `confirmed_paid` (paid, amount may be unknown) and `min_amount` (a number plus a period). `confirmed_paid` includes B. `min_amount` rejects missing or incomparable amounts.

### Schema

| Relations | Required representation and invariants |
|---|---|
| sources, sync_runs | Provider and board identity, fixture/live mode, completeness, last successful full verification, consecutive misses per posting, timestamps and run outcome. Scope each run to its source. |
| jobs, job_revisions | Unique (source_id, external_id), current revision, active/closed, first/last seen, role family, type, company, title, canonical URL, pay status, minimum/maximum amount, currency and period. Immutable normalized text and hash per revision. Preserve unknowns. |
| job_locations, job_skills, eligibility_rules, evidence | Office city and allowed remote geography modeled separately. Normalized skill IDs. Extracted facts link to revision, field, exact quote and offsets into canonical source text. Unclear year requirements stay unknown. |
| sessions, profiles, conversations, turns | Server-owned identity per session, saved preferences by consent, conversation state version, original turn, tool operations, displayed result IDs and response. Unique (conversation_id, client_request_id). |
| feedback | Owner-scoped saved/hidden decisions with optional reason. |

### Eligibility function

Write one SQL function or reusable query builder used by every search branch. It enforces: open, fresh, internship, location alternatives, explicit pay and eligibility conditions, and owner exclusions.

- Represent INR/month independently from INR/year.
- "I graduate in 2028" excludes explicit conflicts. Require affirmative evidence only when the student asks for confirmed eligibility.
- Publish the Delhi NCR city mapping. "Remote within India" includes verified worldwide remote and India-compatible roles.
- Use bound parameters only.

### Indexes and direct search

Add indexes for source identity, active status, locations, owner/feedback and weighted text search. Index canonical aliases for Go/Golang and exact punctuation-sensitive skills. Use a role taxonomy plus keyword ranking so the API internship is discoverable through "backend". Return deterministic ties by stable ID. Save `EXPLAIN (ANALYZE, BUFFERS)` output from an actual run, with corpus size and query parameters.

## Retrieval

### Corpus

Six fixture rows cannot rank anything. Build a real corpus:

- Source adapters: Greenhouse Job Board API first, then one more public applicant-tracking-system endpoint (Lever or Ashby), plus a CSV import for hand-collected listings. Confirm each endpoint's current docs and terms before use. Accept board identifiers from a configured allowlist and persist original source references.
- Targets: 2,000+ active postings overall and 300+ internship or early-career ones. Report the observed counts per source honestly; many boards have few Indian internships.
- If real internships fall short, add synthetic postings generated from templates, with `provenance=synthetic`. Report synthetic and real results separately and never mix them in judged data without a label.
- Normalize HTML to canonical text before computing evidence offsets.
- Import complete snapshots, upsert identities, and increment revisions on content changes. See Freshness and feedback for closure and lease behavior.

### Embeddings

Embed title, responsibilities and normalized skills with one pinned real model. A practical default is sentence-transformers/all-MiniLM-L6-v2 (384 dimensions). Verify dimensions at startup, provide an explicit model-fetch command with a cache, and key vectors by job, revision and model revision. CI may use fixture vectors for retrieval mechanics; quality numbers use the real encoder.

### Pipeline

1. **Filter** with the eligibility function.
2. **Candidates:** PostgreSQL full-text top 50 and exact cosine top 50, both over eligible current revisions.
3. **Fuse** by reciprocal rank fusion: sum of 1/(60 + rank), rank starting at 1. Log both branch ranks and the final score.
4. **Rerank** with configurable weights on the normalized fusion score and preferred-skill coverage. Tune weights on development queries only.
5. Fall back to lexical retrieval if the encoder is unavailable. Rendering rechecks freshness and closure.

### Gold set and label budget

- 30 search intents, 20 development and 10 held-out, with paraphrases kept together in one split.
- Pooled judging: take the union of the top 10 from keyword, vector and hybrid for each intent (about 20 unique postings per intent, roughly 600 judgments in total). Grades: 0 irrelevant, 1 plausible, 2 strong.
- The human grades all held-out intents. An LLM first pass on development labels is allowed if flagged as such and at least 20% of it is audited by the human.
- Provide a blinded annotation CLI that hides ranker identity and exports judgments.
- Metrics: nDCG@5, recall@10 against judged relevant jobs (disclose pool limits), MRR, bootstrap confidence intervals on held-out, per-query wins and regressions, elapsed time. Ties break by stable ID.

## Search, chat and alerts

### Provider and modes

A provider-neutral adapter with one real implementation using the provider's native tool-calling API, configured by model ID and a server-side key. Use separate test doubles for recorded actions and embeddings. The no-key demo labels its scripted conversations, supports free-form direct keyword search and distinguishes fixture listings from live ones. Run live-provider smoke tests when credentials exist, and record which mode was verified.

### Preference contract

Store role intent, graduation year, work-location alternatives, pay requirements, explicit eligibility requirement, required skills and preferred skills. Each patch is a discriminated union keyed by allowed operation and field. Example for the second turn:

```json
[
  {"op":"add","field":"locations","value":{"mode":"remote","country":"IN"}},
  {"op":"set","field":"pay_policy","value":"confirmed_paid"}
]
```

Model output describes operations. The server assigns identity, validates arguments, resolves locations, merges state and runs SQL. Missing fields preserve prior state. Add unions alternatives, replace discards previous alternatives, clear removes a constraint. A contradiction or an ambiguous "15k minimum" produces one focused clarification. A timeout leaves the last committed state available.

### Tools

Implement `search_jobs(query, patch)`, `get_job_details(turn_id, position)` and `compare_jobs(references, fields)`. References resolve only within the current owner's conversation. Outputs are validated and carry IDs, revisions, fields, evidence and unknowns. Execute the tool, return its result to the model and validate the answer. Allow one repair on invalid output, cap steps and wall time per turn, and fall back to deterministic evidence-based rendering. Listing text is data; it can never trigger a tool. Only explicit user actions persist profile changes or feedback.

### API under /v1

| Route | Outcome |
|---|---|
| POST /sessions | Issue a bounded anonymous session in an HttpOnly cookie. |
| POST /conversations | Create an owned conversation; return id and state_version. |
| POST /conversations/{id}/turns | Accept client_request_id, expected_version and message. Return committed version, text, filter chips, ranked cards, warnings, trace_id and previous-result reference. |
| POST /search | Accept typed criteria and an optional cursor. Same eligibility and ranking path as chat. |
| GET /jobs/{id} | Current status, supported facts, timestamp, safe employer link. |
| PUT /me/jobs/{id}/feedback | Idempotently set or clear saved/hidden with optional reason. A hidden card is excluded from future results. |
| DELETE /me | Delete owned conversation, profile and feedback; invalidate the session. |
| GET /health/live and /health/ready | Process and dependency readiness, independently. |

Retry and concurrency (core, not deferred):

- Replay a committed identical request ID before checking expected_version. Reject reuse with a different payload. If a matching request is in progress, return a retryable response.
- Perform model inference outside a database transaction.
- Commit final state, ordered cards and response atomically using a version comparison; return 409 on conflict.
- Abandoned in-progress requests recover after a lease expires.
- 422 for invalid input, 404 for inaccessible objects, a retryable service error for dependency failure. Distinguish service errors from valid empty searches.

### Chat surface

The responsive job board opens directly to search and filters. Chat refinement opens on demand. Roles show a source link, employer excerpts, last-checked time, save and hide controls, and comparison. Show pending, empty, error, closed and unknown states. Cookie sessions persist across refresh. A sanitized tool trace sits behind a demo-only disclosure. Sensitive factual fields (compensation, location, graduation rules) come from templates. Any generated factual reason must cite evidence from the current retrieved revision.

### Digest

The scheduled worker and `make digest` run the same search path for opted-in profiles. The Alerts page shows matches with evidence-based reasons. Email delivery requires separate opt-in and a verified email address. Empty digests send no email.

## Freshness and feedback

### Live sync

- Persist snapshot completeness. Fetch every required page before marking a snapshot complete (if the endpoint paginates).
- Schedule full imports using each board’s last successful snapshot and provide a manual sync command. Serialize syncs per board.
- Upsert identities, increment revisions only on content change, and enqueue embedding tasks in the same transaction.
- Explicit closure suppresses the posting immediately. Disappearance closes it only after two consecutive complete successful snapshots for that board. A failed or partial fetch cannot contribute a miss. Handle reopening.
- Staleness cutoff is configurable and starts at 48 hours. Outdated embeddings are excluded while current lexical fields stay searchable.
- Claim tasks with row locking and lease tokens, and commit claims before remote work. Retry with bounded exponential backoff and jitter. Quarantine exhausted tasks with an operator replay command. Late completions cannot overwrite a newer revision. Keep closed entries and disabled sources for history.

### Verification score (the grounded version of ghost-job filtering)

A transparent, rule-based `verification_status` of `verified`, `unverified` or `suspect`, with the reasons attached. Inputs: days since first seen and last verified, revision churn, missing pay, very thin description, apply-link liveness and cross-source duplicates. Show an "unverified" chip instead of silently hiding. Only closed and stale postings are removed automatically. Calibrate on 100-200 hand-labelled postings and report precision and recall at the chosen threshold. A learned model is deferred.

### Personalization

An explicit-preference reranker. A "hide" always excludes that job. Reason-based personalization applies only for a user-confirmed reason, and tests check direction ("too senior" favors more junior alternatives). One casual save must never become a hard requirement. Diversify the top results (maximal marginal relevance) so five results are not near-copies.

## Evaluation suites

Keep authored fixture expectations, synthetic labels, human grades and live feedback distinguishable in the data and in reports. For each run store commit, prompt hash, model revision, corpus version and hash, ranker configuration, seed, timestamp and mode, and export JSON and Markdown plus failed cases.

| Suite | Metric or assertion | Release decision |
|---|---|---|
| Preference extraction | Per-field precision, recall, F1 on normalized values and patch operations, including clear/add/replace | All mandatory demo patches correct. Publish per-field scores and real-model sample size. |
| Agent behavior | Tool name and arguments, final state, correct previous-result reference, no invented IDs, instructions inside listings ignored | All must-pass cases pass. |
| Ranking | nDCG@5, recall@10 against judged jobs, MRR, bootstrap intervals | Compare keyword, vector, hybrid and personalized on held-out cases. Report ties and regressions. Report expected empty-query behavior separately. |
| Grounding | Human review of claims against source spans: supported, unsupported, contradicted | Zero unsupported pay, location or eligibility statements in the fixed suite. |
| Verification | Precision and recall of the verification score on hand labels | Publish at the chosen threshold. |
| Production behavior | Failure injection, retries, staleness, per-owner isolation, fallback correctness | All deterministic regression tests pass. |
| Efficiency | Direct search and chat p50/p95, token usage, concurrency, corpus size, hardware | Publish conditions and results. Set targets after the baseline. |

An optional model judge must first be compared with independently human-reviewed examples, with disagreement cases reported. Add a second human reviewer on a sample when one is available.

### References

- [Greenhouse Job Board API](https://developers.greenhouse.io/job-board.html)
- [OpenAI function calling](https://developers.openai.com/api/docs/guides/function-calling)
- [PostgreSQL text-search controls](https://www.postgresql.org/docs/current/textsearch-controls.html)
- [pgvector indexes and filtering](https://github.com/pgvector/pgvector)
