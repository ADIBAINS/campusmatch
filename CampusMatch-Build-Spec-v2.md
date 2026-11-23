# CampusMatch v2 | Build spec for a coding agent

Chat-first internship search for Indian engineering students: describe a search, correct a requirement, inspect the employer's evidence, save or hide a result. A reviewer can inspect a redacted tool trace, reproduce a ranking and rerun the evaluation.

This revises the v1 "Codex implementation brief". The wording is agent-neutral, so any coding agent can execute it.

## 0. What changed from v1, and why

I ran v1's six-turn oracle in code before changing anything. All expected sets reproduce (turn 1: A, D, E; turn 2: A, B, E; turn 4: A, E; turn 5: A; turn 6: empty), so the oracle is kept. The problems are elsewhere.

| # | Problem in v1 | Fix in v2 |
|---|---|---|
| 1 | Scope is well over the stated budget. Six weeks at 8-10 h/week is 48-60 h, but by my estimate M0-M5 plus a pilot plus scale benchmarks is 75-95 h. | Phase map with hour estimates (section 3). The first release is P1-P3. |
| 2 | Semantic search arrives in M3, after the "first release". The agent ships before retrieval exists. | Hybrid retrieval is P2, before the agent. |
| 3 | Next.js, TypeScript and Playwright suites for a Python, LLM and search project. Frontend work is the lowest-signal part. | One static page served by the API and one browser smoke test. |
| 4 | Six fixture rows cannot evaluate ranking, and a single Greenhouse board yields few internships. | A real corpus of 2,000+ postings from several public sources, with synthetic data labeled. |
| 5 | The oracle has a blind spot. No fixture has an explicit graduation conflict, a stale posting or a non-internship, so deleting those filters leaves every v1 expected set unchanged. I confirmed this by running the oracle with the graduation-conflict rule removed; the freshness and type filters are untested for the same reason. | Add rows G, H, I. They change none of the expected sets. |
| 6 | Digest delivery and ghost-job scoring are excluded, although proactive matching and filtering fake listings are core to this product category. | A minimal daily digest in P3 and a transparent, rule-based verification score in P4. |
| 7 | Cookie and CSRF hardening, rate limits and concurrency design all sit in the first release. | Idempotency and versioned commits stay in P3. Hardening moves to P5. |
| 8 | Provider lock-in to one LLM vendor. | A provider-neutral adapter with one real implementation. |
| 9 | The labelling workload (40 intents, 20 scenarios, four rankers) is never sized. | An explicit label budget and pooled judging (P2). |
| 10 | Nothing says which parts a human must write and be able to explain. | Section 2. |
| 11 | The pilot assumes one specific campus. | The pilot uses students from your own campus. |

Kept from v1 because it is good: the fixture-driven oracle, the patch-union preference contract, server-owned identity, turn idempotency, evidence-linked facts, provenance-separated reporting and the two-consecutive-miss closure rule.

## 1. Mission and execution rules

Implement CampusMatch in the repository the user selects. Deliver a working internship search engine with real tool calling, grounded answers and reproducible evaluations. A mocked transcript, a scaffold or a list of future tasks does not meet acceptance.

- Inspect the checkout first: existing instructions, dependencies, tests and uncommitted work. Preserve unrelated changes.
- Follow the phases in order and run each gate before starting the next.
- At a session boundary, record the last passing phase, commands run, outstanding failures and the next task in a short Progress section of the README. Resume from verified repository state.
- Ship P1-P3 as the first release. P4-P6 are public upgrades.
- Prioritize correct direct search, hybrid retrieval, real tool calling, grounded answers and reproducible evals over breadth.

## 2. Ownership: what the human writes and can explain

The target role screens for tables and queries, tool use with structured outputs, and learning tools from their docs. Interviewers will probe exactly these, so the human author writes and can explain, without notes:

1. The schema and the SQL eligibility function, including the saved `EXPLAIN (ANALYZE, BUFFERS)` plan.
2. The retrieval pipeline (RRF, rerank) and the metric code (nDCG, recall, bootstrap).
3. The agent loop: tool schemas, patch merge rules and the grounding validator.
4. The held-out relevance labels.

A coding agent may draft everything else (static page, Docker, CI, source adapters, test scaffolding), but the human reviews every diff in the four areas above.

## 3. Phase map

Hour figures are my rough estimates, assuming an AI coding assistant handles boilerplate. At 8-10 h per week, P1-P3 takes about 5-6 weeks and all six phases about 8-12 weeks. Finishing in six weeks needs roughly 12-16 h per week.

| Phase | Covers (v1) | Estimate | Gate |
|---|---|---|---|
| P1 Data foundation and direct search | M0 + M1 | 12-16 h | Fixture and eligibility tests pass on real Postgres. |
| P2 Corpus and hybrid retrieval | M3 + part of M4 | 15-20 h | Comparison report shows keyword, vector, hybrid on held-out judgments. |
| P3 Agent, chat surface, digest | M2 | 15-20 h | Browser smoke test and agent must-pass cases pass. **Apply after this gate.** |
| P4 Changing-index correctness, feedback, verification | M4 + part of M3 | 12-15 h | Import, closure and reranker direction tests pass. |
| P5 Reliability, CI evals, deploy, scale experiments | M5 + M6 | 12-15 h | Failure injection, CI eval gate and benchmark report. |
| P6 Pilot and write-up | M5 pilot | 8-10 h | README complete, with pilot results labeled by provenance. |

## 4. Stack and layout

Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL 16 with pgvector, pytest, Docker Compose, GitHub Actions. Preserve equivalent tooling in an existing repo. Pin dependency, container and model revisions. The worker reuses the API image and claims durable Postgres tasks with leases. The UI is a single static page served by the API, with no frontend framework required.

```
backend/campusmatch/{api,agent,search,ingest,db}
web/            # static chat page
evals/          # corpora, judgments, runners, reports
Makefile
```

Freeze the clock in tests. Keep fixture rows and live sources separate, and label provenance (`fixture`, `live`, `synthetic`) in the data.

## P1 | Data foundation and direct search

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

Create each table in the phase that first uses it. P1 needs everything except embeddings, tasks, digests and eval_runs.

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

### Gate P1

From a fresh checkout the database starts, migrations build the schema, fixtures seed twice with identical counts, and fixture integrity tests pass. P1 exposes only `POST /v1/search` (typed criteria) and the health routes. Integration tests on real PostgreSQL drive each turn's cumulative typed criteria through that route and reproduce every eligibility set above, including unknown pay, remote-US, the stale row, the explicit conflict, the full-time role, a hidden result (set by inserting a feedback row) and closure. The chat phrasing itself is tested in P3. Add ablation tests that switch off the graduation-conflict, freshness and type filters one at a time and assert that G, H and I then leak. Report pending behavior tests separately from passing ones.

## P2 | Corpus and hybrid retrieval

### Corpus

Six fixture rows cannot rank anything. Build a real corpus:

- Source adapters: Greenhouse Job Board API first, then one more public applicant-tracking-system endpoint (Lever or Ashby), plus a CSV import for hand-collected listings. Confirm each endpoint's current docs and terms before use. Accept board identifiers from a configured allowlist and persist original source references.
- Targets: 2,000+ active postings overall and 300+ internship or early-career ones. Report the observed counts per source honestly; many boards have few Indian internships.
- If real internships fall short, add synthetic postings generated from templates, with `provenance=synthetic`. Report synthetic and real results separately and never mix them in judged data without a label.
- Normalize HTML to canonical text before computing evidence offsets.
- P2 uses a simple full import: upsert identities, increment revisions only on content change. Snapshot completeness, closure and leases come in P4.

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

### Gate P2

Tests prove that high similarity cannot admit a closed, out-of-region, stale or otherwise ineligible job. `make eval` produces a comparison report for keyword, vector and hybrid with the exact configuration, even if hybrid does not win.

## P3 | Agent, chat surface and digest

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

`POST /search` and the health routes already exist from P1. Add the rest here.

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

One responsive static page: chat, editable filter chips, cards with employer link, short evidence and last-verified time, save/hide, a comparison view and keyboard navigation. Show pending, empty, error, closed and unknown states. Cookie sessions persist across refresh. A sanitized tool trace sits behind a demo-only disclosure. Sensitive factual fields (compensation, location, graduation rules) come from templates. Any generated factual reason must cite evidence from the current retrieved revision.

### Digest

A `make digest` command and a `digests` table. For each opted-in profile, run the same search path and select the top 3-5 matches, with reasons rendered from evidence templates. Show them on an inbox page. Send nothing when there are no matches. Delivery over email or a chat app is an optional extension. A scheduled digest job arrives in P4.

### Gate P3 (apply after this)

One Playwright smoke test goes from chat to evidence and a follow-up after refresh. Integration tests cover retry, two concurrent turns, owner isolation, unsupported factual claims and model outage. All agent must-pass cases pass. The README has the first eval table and a demo link or screen recording.

## P4 | Changing-index correctness, feedback and verification

### Live sync

- Persist snapshot completeness. Fetch every required page before marking a snapshot complete (if the endpoint paginates).
- Schedule nightly full imports and provide a manual sync command. Serialize syncs per board.
- Upsert identities, increment revisions only on content change, and enqueue embedding tasks in the same transaction.
- Explicit closure suppresses the posting immediately. Disappearance closes it only after two consecutive complete successful snapshots for that board. A failed or partial fetch cannot contribute a miss. Handle reopening.
- Staleness cutoff is configurable and starts at 48 hours. Outdated embeddings are excluded while current lexical fields stay searchable.
- Claim tasks with row locking and lease tokens, and commit claims before remote work. Retry with bounded exponential backoff and jitter. Quarantine exhausted tasks with an operator replay command. Late completions cannot overwrite a newer revision. Keep closed entries and disabled sources for history.

### Verification score (the grounded version of ghost-job filtering)

A transparent, rule-based `verification_status` of `verified`, `unverified` or `suspect`, with the reasons attached. Inputs: days since first seen and last verified, revision churn, missing pay, very thin description, apply-link liveness and cross-source duplicates. Show an "unverified" chip instead of silently hiding. Only closed and stale postings are removed automatically. Calibrate on 100-200 hand-labelled postings and report precision and recall at the chosen threshold. A learned model is deferred.

### Personalization

An explicit-preference reranker. A "hide" always excludes that job. Reason-based personalization applies only for a user-confirmed reason, and tests check direction ("too senior" favors more junior alternatives). One casual save must never become a hard requirement. Diversify the top results (maximal marginal relevance) so five results are not near-copies.

### Gate P4

Recorded provider fixtures cover successful import, identical import, edit, two missed snapshots, partial read, timeout, worker crash, late completion and reopening. Reranker direction tests pass. A verification calibration report is saved. Run a live sync if a network and board are available, and report the board and actual job count separately from fixture results.

## P5 | Reliability, CI evals, deploy and scale experiments

- **Operations:** Dockerfiles, Compose, environment example, migrations as a release step, CI, redacted structured logs keyed by trace ID, per-session rate limits, CSRF protection and secure cookies on hosted HTTPS, dependency health checks, and a runbook for restore, failed imports, model timeouts and rollback. One-host deployment config; a local rehearsal suffices if no hosting account is chosen.
- **CI eval gate:** offline deterministic tests on every pull request. Fail if any agent must-pass case fails or if held-out nDCG@5 drops more than a configured margin from main. Real-model evals are an explicit opt-in command with a budget limit.
- **Failure injection:** make each external dependency unavailable in turn and verify the release still answers through direct search or reports its limitation.
- **Scale benchmark:** 10k and 100k clearly labeled synthetic postings. Compare exact pgvector retrieval to HNSW at several search settings and filter selectivities. Record index size, build time, recall@10 against exact results and p95 latency. If a selective filter returns too few jobs, compare more scan effort against exact search over the smaller eligible set.
- **Experiments, each with promotion criteria:** a cross-encoder over the top 20 hybrid candidates (choose the default by held-out quality and latency, and publish at least one failure analysis even if nothing improves); feedback-based reranking behind a flag.
- **Deferred:** learned rankers, online A/B tests (until enough real feedback exists) and résumé tailoring.

## P6 | Pilot and write-up

Pilot with five or more students from your own campus: find an internship worth opening, change a preference, inspect the evidence and explain one rejection. Record task completion, time to first useful result, and whether each failure came from source coverage, retrieval, conversation state or bad evidence. The coding agent delivers the pilot materials; real participants and human relevance labels require real people. Portfolio claims use observed results only.

README contents: architecture diagram, API examples, one real query plan, evaluation commands, the measured comparison table, a three-minute demo script, deployment and rollback instructions, failure cases with what you would change, and a short section mapping each component to the skills the target role lists.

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

## Developer interface

| Command | Outcome |
|---|---|
| make setup / up / migrate / seed | Bootstrap config, start services, apply migrations, idempotently load the demo corpus. Document order and prerequisites. |
| make test / make test-e2e | Python checks, Postgres integration tests, browser smoke test. Nonzero on failure. |
| make eval / make eval-live | Offline reports. Separately, budgeted real-model evals when configured. |
| make eval-label | Blinded annotation CLI. |
| make sync BOARD=... / make replay JOB=... | Run configured ingestion. Requeue a failed task with a recorded reason. |
| make digest | Generate digests for opted-in profiles. |
| make demo / make benchmark | Replay the frozen demo in an isolated fixture namespace. Run reproducible synthetic scale tests. |

Document DATABASE_URL, session secret, fixture or live data mode, agent mode, provider key and model ID, embedding revision and cache, board allowlist, timeouts, spending ceiling and freshness window. Keep secrets server-side. Fixture mode must work after normal dependency installation with no paid service, and a missing external dependency yields a clear setup message.

## Final acceptance and delivery

From a clean database run the documented onboarding commands, migrations, double seed, the full deterministic suite and the browser smoke test. Run the real encoder, source and model checks independently where the environment allows. The final report lists what shipped, exact commands and outcomes, active dataset and model modes, unverified external checks, and the next concrete item requiring human input. Expose the local URL, or a verified live URL.

### References

- [Greenhouse Job Board API](https://developers.greenhouse.io/job-board.html)
- [OpenAI function calling](https://developers.openai.com/api/docs/guides/function-calling)
- [PostgreSQL text-search controls](https://www.postgresql.org/docs/current/textsearch-controls.html)
- [pgvector indexes and filtering](https://github.com/pgvector/pgvector)
