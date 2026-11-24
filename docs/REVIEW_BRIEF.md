# CampusMatch project specification for external review

Review CampusMatch as both a product for Indian engineering students and a portfolio project in search, structured tool calling and dependable backend systems. Identify the biggest product gaps, challenge the design choices and recommend a small set of improvements I can build and verify. The implementation has passed local automated acceptance. The student pilot and public release are still pending.

## Product and user

CampusMatch helps students find internships they can realistically consider. A student can describe a role in plain language, refine the search across turns, and inspect what an employer actually says about location, compensation and graduation eligibility before opening the listing. Engineering students in India are the initial audience, with a pilot planned at my own campus.

The principal user outcome is finding an internship they would open. Supporting outcomes are refining the search without losing earlier preferences, finding an employer quote that supports a decision and understanding why a posting is unsuitable. The product also supports keyword search, editable filters, employer links, comparisons, saved and hidden results, and an opt-in daily inbox. Applying happens on the employer’s site.

## Reference workflow

The offline demo is scripted and uses nine fictional, versioned postings. The letters below refer to fixture IDs, and each search example gives the expected eligible set.

1. “I graduate in 2028. Find backend internships in Delhi NCR. I know Go and SQL.” Search returns **A, D and E**. Skills are preferences and there is no minimum pay.
2. “Remote within India works too. Only show confirmed paid roles.” Search returns **A, B and E**. The new remote option is additive. B is confirmed paid, with amount and graduation rule unspecified.
3. “Why is the second one here? Am I eligible?” The assistant resolves position two against the previously displayed ordering and reads the posting’s current employer evidence.
4. “Only roles that explicitly accept my batch.” Search returns **A and E**. After E closes, a new search returns **A** and the old reference shows E as closed.
5. “Actually, remote only.” Search returns a valid empty set. Confirmed pay and explicit graduation eligibility stay active.

## Implementation

**Application and storage.** The web UI uses Next.js, React and TypeScript. A static export can be served by FastAPI. The Python 3.12 backend uses Pydantic, SQLAlchemy and Alembic with PostgreSQL 16 and pgvector. SQLite supports a portable fixture demo. Docker Compose runs the app, database and worker, and Caddy supports a single-host HTTPS release. The primary code is under `backend/campusmatch/{api,agent,search,ingest,db}`, `web/app`, and `evals`. [Architecture and API](architecture.md)

**Data ingestion.** Greenhouse and Lever boards are allowlisted, and a CSV importer supports curated postings. A job has a stable source identity and immutable revisions. The importer normalizes employer text before extracting facts and evidence offsets. Nightly sync checks complete snapshots. Explicit closure takes effect immediately. Disappearance closes a listing after two complete misses. Failed or partial imports contribute no miss. Reappearing jobs can reopen. The freshness cutoff is configurable and defaults to 48 hours. Content edits enqueue embedding work in the same transaction. Durable task leases, bounded retries, quarantine and manual replay protect the worker from stale or duplicated completions. [Source notes](SOURCES.md)

**Search and ranking.** Direct and chat search share a SQL eligibility layer. It filters by active, fresh internship status, location alternatives, graduation rules, pay, required skills and owner hides before ranking. A declared graduation year excludes explicit conflicts. Affirmative evidence is required when the user asks for confirmed eligibility. Minimum pay requires a comparable currency and period. India-remote includes explicitly worldwide roles and excludes ambiguous geography. The default serving ranker is weighted keyword search. Optional hybrid retrieval fuses the top 50 lexical candidates and top 50 exact cosine candidates with reciprocal rank fusion, then uses preferred-skill coverage. Vectors are tied to the current revision and a pinned 384-dimensional all-MiniLM-L6-v2 encoder. If the encoder is unavailable, search can fall back to keywords. Personalized mode adds diversity and can optionally use a confirmed hide reason. The reason flag defaults to off. [PostgreSQL query plan](query-plan.md)

**Conversation and evidence.** The client sends a stable request ID and expected conversation version. Validated patches add, set, replace or clear explicit preferences. The server retains omitted preferences and asks a focused question for ambiguous input. The agent supports `search_jobs`, `get_job_details`, `compare_jobs` and clarification. Owner-scoped references resolve against persisted result order. The server validates actions, bounds provider calls and uses current-revision evidence for factual claims. Employer text is untrusted data. The application permits one tool execution per turn and disables tool calls during evidence response generation. It uses exact quote, field, job and revision checks and deterministic templates for sensitive facts. Inference runs outside the commit transaction. A valid lease and version are required to commit. Identical retries replay a saved response. [Agent, patch and grounding notes](HUMAN_REVIEW.md)

**Trust and feedback.** Cards expose evidence, unknown fields and last source check. A rule-based verification score uses freshness, age, revision changes, missing pay, thin descriptions, duplicate indicators and recent link checks. It adds a warning with reasons. Ordinary eligibility rules handle exclusion. Save and hide are owner-scoped, and a single save does not change eligibility. Profiles are saved by consent. Opted-in inboxes get a daily set of ranked matches with templated reasons. No direct employer-application workflow exists. [Verification calibration](verification-calibration.md)

**Interfaces and operations.** The main API includes `POST /v1/search`, signed HttpOnly sessions, conversations and turns, job detail, feedback, profile, digest, session deletion, and health/readiness routes. The pipeline has trace IDs, origin checks, rate limits and budgeted provider calls. Keyword search remains available during model outages if the database is healthy. The CI workflow checks deterministic behavior and compares held-out fixture ranking against the base commit. The local HTTPS rehearsal verified secure cookie attributes, cross-origin write rejection and database restore. [Runbook](RUNBOOK.md)

## Measured outcomes and open checks

- **Automated acceptance.** A clean checkout passed `make gate-p6` with 75 PostgreSQL tests, 3 Chromium tests, two identical fixture seeds, and zero fixture evaluation or replay failures. The scripted evaluation passed 151 assertions across 20 scenarios. Native OpenAI tool calling is implemented and tested with recorded or mocked responses. The credentialed smoke test remains pending. Hosted CI and public deployment are unverified. [Release verification](verification.md)
- **Live coverage.** The P2 snapshot contained 3,362 active live postings across 14 boards, with 92 internships or early-career roles against a target of 300. A separate set of 208 synthetic internships covered the numerical shortfall for experimentation. The later independent Enterpret sync returned 14 postings, including two open internships. These are measured snapshots.
- **Human-judged retrieval.** The live held-out comparison used 120 human grades across 10 intents. For keyword, vector and hybrid respectively, nDCG@5 was **0.277, 0.749 and 0.755**. Pooled recall@10 was **0.207, 0.760 and 0.871**. MRR was **0.533, 1.000 and 1.000**. Recall is relative to the judged pool. Development judgments and independent human grounding review remain pending. [Evaluation and provenance](../README.md#p3-chat-demo-and-daily-inbox)
- **Ranking experiments.** Reranking hybrid’s top 20 with the local cross-encoder scored 0.662 nDCG@5 and 0.676 pooled recall@10 on the fixed human pool, with higher observed latency. Fourteen cross-encoder top-ten entries fell outside that pool, so their relevance is unknown. The feedback experiment used authored synthetic judgments, showed mixed effects and missed the minimum quality improvement. Both experiments remain optional. [Experiment details](experiments.md)
- **Verification and scale.** All 101 valid human verification grades were legitimate. At threshold 50 the rule flagged none, leaving precision and recall undefined. The 10k and 100k pgvector benchmarks used synthetic vectors. Under the 100k, 1%-selective filter, low-effort HNSW underfilled all 20 queries. Exact filtered retrieval remains the implemented vector path. [Verification and benchmark evidence](verification.md)
- **Student pilot.** The kit is ready. No participant results are available. The plan is at least five students from my campus, measuring task completion, time to first useful result and failures attributed to coverage, retrieval, conversation state or bad evidence. [Pilot guide](pilot.md)

The release goal is a credible, runnable portfolio project with a path to a small campus pilot. Preserve the offline, no-key demo, owner isolation, employer evidence and the separation of fixture, synthetic, live and human data. The base implementation also defers résumé tailoring, learned rankers and online A/B testing.

## What I want from the reviewer

Start with the three biggest risks to a student finding a useful internship. Consider whether corpus coverage, retrieval defaults, chat interaction, evidence and trust, or a missing workflow should come first. Use the measured evidence above and identify assumptions that need a pilot, a live-provider experiment or source data to resolve.

Please return:

1. **Three highest-priority changes.** For each, describe the user problem, the smallest useful implementation, expected impact, effort and dependencies, and a test or metric that would show whether it worked.
2. **A feature roadmap.** Separate what belongs in the next release from what should wait. Include at least one improvement to the core search journey and one to how the pilot measures usefulness. Explain any existing feature you would simplify or remove.
3. **A technical critique.** Examine eligibility correctness, source coverage and freshness, evidence integrity, conversation concurrency, ranking quality versus latency, and operational readiness. Identify changes that would preserve the offline demo and existing regression guarantees.
4. **A short validation plan.** State what I can do with five classmates, what requires more data, and the conditions under which you would promote hybrid search or change the verification policy.

If you have the repo, cite the relevant modules and tests. If you only have this brief, mark findings that require inspection. Rank proposals by student impact and practical effort. Keep product changes separate from the measurements needed to validate them.

## Repository entry points

- `docs/SPEC.md` contains the original six-phase requirements. `README.md` and `docs/verification.md` document the shipped implementation and its measured status.
- `docs/DEMO.md` is the three-minute scripted demo. `docs/architecture.md` has API examples.
- `make gate-p6` runs local acceptance. `make demo` replays fixtures. `make eval` runs offline evaluation. `make eval-label` prepares a blinded live relevance pool. `make benchmark` runs the scale test. `make pilot-report` summarizes submitted student observations.
