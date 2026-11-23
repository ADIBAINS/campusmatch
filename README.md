# CampusMatch

CampusMatch is a chat-first internship search for Indian engineering students. Search by role or keyword, refine the same conversation, and open the employer text behind a result’s location, pay or graduation rule. Saved and hidden decisions belong to the current browser session.

## Start the fixture demo

Install Docker with Compose v2, Node 22 or newer and [uv](https://docs.astral.sh/uv/). Python is pinned to 3.12. The fixture uses nine fictional listings and a labeled scripted assistant. It needs no API keys.

```bash
make setup
make up
make migrate
make seed
make seed
```

Open [http://localhost:3000](http://localhost:3000). API docs are at [http://localhost:8000/docs](http://localhost:8000/docs). After migration, [the readiness endpoint](http://localhost:3000/v1/health/ready) should return `ready`. Start with **Backend internships in Delhi NCR** in the chat. The keyword field and **Filters** work independently of the model.

For a laptop without Docker, the SQLite fixture path runs the same API and UI.

```bash
make setup PORTABLE=1
make up PORTABLE=1
```

The portable launcher migrates and seeds its local file in `.state`. It runs in the foreground and stops with Ctrl+C. To return to the PostgreSQL workflow, set `DATABASE_URL` in `.env` to its PostgreSQL value in [.env.example](.env.example).

## Verify and operate

```bash
make test                         # PostgreSQL integration suite and TypeScript
cd web && npx playwright install chromium && cd ..
make test-e2e                     # Against the running seeded demo
make eval                         # Isolated evaluation in the configured database
make demo                         # Isolated, frozen interview replay with E closing
make explain OUTPUT=.state/postgres-query-plan.md
```

Use `make test-fixture`, `make eval EVAL_ARGS='--database sqlite'` and `make demo EVAL_ARGS='--database sqlite'` for credential-free tests without a database service. SQLite exercises invariants and API behavior. Its text search and vectors differ from PostgreSQL. Use `PLAYWRIGHT_BASE_URL` for a different browser endpoint or `TEST_DATABASE_URL` for a different PostgreSQL test server. Tests and evaluations create and drop isolated schemas when using PostgreSQL.

| Deliverable | Location |
|---|---|
| Three-minute interview walkthrough | [Demo script](docs/interview-demo.md) |
| Architecture, filter rules and API requests | [Architecture and API](docs/architecture.md) |
| One-host deployment, restore and rollback | [Runbook](docs/runbook.md) |
| Offline behavior and synthetic ranking | [Markdown](evals/reports/offline.md) · [JSON](evals/reports/offline.json) |
| Recorded environment and pending checks | [Verification record](docs/verification.md) |
| Human annotation and five-student pilot | [Review and pilot guide](docs/pilot.md) · [Blinded sheets](evals/reports/review/) |
| Scale and reranking experiments | [Experiment record](docs/experiments.md) · [Synthetic benchmark](evals/reports/scale-numpy.md) |

## Runtime settings

Put settings in `.env` or the application environment. Keep keys and session secrets on the server.

- `DATABASE_URL` is the host connection. `CONTAINER_DATABASE_URL` is the Compose connection. Run migrations before serving traffic. PostgreSQL 16 and pgvector are the production storage.
- `SESSION_SECRET` signs seven-day session cookies. Use a unique secret of at least 32 characters with `SECURE_COOKIE=true` and set `PUBLIC_ORIGIN` to the exact HTTPS origin when hosted.
- `DATA_MODE=fixture` uses frozen demo jobs. `DATA_MODE=live` uses only live sources. `GREENHOUSE_BOARDS` lists comma-separated allowlisted board tokens. `SOURCE_TIMEOUT` bounds each import attempt and `FRESHNESS_HOURS` defaults to 48.
- `AGENT_MODE=fixture` uses the scripted demo grammar. `AGENT_MODE=openai` uses native tool calls with `OPENAI_API_KEY` and a pinned `OPENAI_MODEL`. `AGENT_TIMEOUT` defaults to 12 seconds and `AGENT_MAX_OUTPUT_TOKENS` to 400 per call. `DEMO_TRACE` enables the fixture-only disclosure.
- `LIVE_EVAL_MAX_CALLS` and `LIVE_EVAL_MAX_USD` cap the opt-in live evaluation. Set `LIVE_EVAL_INPUT_PER_MTOK` and `LIVE_EVAL_OUTPUT_PER_MTOK` when changing models. Use the owner's provider project and spend controls for hosted live chat.
- `EMBEDDING_MODE=local` reads the pinned all-MiniLM-L6-v2 revision from `EMBEDDING_CACHE`. `make fetch-model` installs optional CPU dependencies and downloads the model. `make embed` drains embedding tasks. Use `RANKER=keyword` for the shipped default. `FUSION_WEIGHT=0.85` and `REASON_RERANK=false` are the tested experiment settings.

```bash
make sync BOARD=your_allowlisted_board
make replay JOB=gh:your_allowlisted_board:123 REASON='encoder cache restored'
make eval-live EVAL_ARGS='--turn-limit 4'
make eval EVAL_ARGS='--encoder local --output .state/real-encoder'
```

The sync command writes an aggregate board coverage report to `.state`. Recorded provider cases and fixture data do not contribute to live counts. Live-model evaluation sends public fixture turns to OpenAI after the operator supplies credentials. Human reviews remain distinct from authored and synthetic labels.


## Measured retrieval and demo

Start the seeded app and open the [local demo](http://localhost:3000). Follow the [three-minute walkthrough](docs/interview-demo.md). The comparison below uses PostgreSQL, 9 fixture listings plus 15 synthetic listings, the pinned local MiniLM encoder, and the existing authored synthetic grades. The separate blinded gold split has 10 held-out intents awaiting human judgments.

| Ranker | Held-out nDCG@5 | Recall@10 | MRR |
|---|---:|---:|---:|
| Keyword | 0.706 | 0.716 | 0.727 |
| Vector | 0.972 | 1.000 | 0.977 |
| Hybrid | 0.973 | 1.000 | 0.977 |
| Human judgments | PENDING | PENDING | PENDING |

Details and confidence intervals are in the [real-encoder report](evals/reports/p2-real-encoder.md). Generate the [blinded pool](evals/gold/README.md) with `make eval-label`. Set source allowlists before `make corpus`. [Source configuration](docs/SOURCES.md)

For the daily digest, send an explicit `digest_enabled: true` with a consented profile to `PUT /v1/me/profile`. Run `make digest` and visit the [session inbox](http://localhost:3000/v1/me/inbox). Digest generation uses the saved criteria and skips empty matches. Pass false to opt out.

## Architecture and API

```mermaid
flowchart LR
  Browser[Next.js chat and direct search] --> API[FastAPI sessions and typed tools]
  API --> Search[Eligibility SQL and ranking]
  Search --> DB[(PostgreSQL and pgvector)]
  Worker[Source imports, embeddings and daily digests] --> DB
  Eval[Isolated evaluation runner] --> Search
```

Run a direct search against the local demo. The response includes the current job IDs, revisions, unknown fields and employer evidence.

```bash
curl -s http://localhost:3000/v1/search -H 'Content-Type: application/json' \
  -H 'X-CampusMatch: 1' -d '{"criteria":{"query":"backend","graduation_year":2028,"locations":[{"mode":"office","city":"Delhi NCR"}]}}'
```

The [PostgreSQL query plan](docs/query-plan.md) includes the exact fixture criteria, corpus size, buffer counts and execution time. For session creation, turns and feedback, see the [API examples](docs/architecture.md). For a public host, use the [deployment, restore and rollback runbook](docs/runbook.md).

| Component | Skill demonstrated | Concrete evidence |
|---|---|---|
| Eligibility and revisions | SQL modeling and query analysis | [Plan and predicates](docs/query-plan.md) |
| Agent | Validated tool calls, state transitions and evidence-backed claims | [Tests and review questions](docs/HUMAN_REVIEW.md) |
| Retrieval | Lexical and vector ranking, graded relevance and uncertainty | [Experiments](docs/experiments.md) |
| Imports and reliability | Idempotency, leases, recovery and dependency failure handling | [Runbook](docs/runbook.md) |

The cross-encoder moved a strong result down on the Go paraphrase even as average synthetic scores increased. More independent grades and a serving-host latency budget are needed before promotion. Live coverage is also a constraint: an empty board allowlist produced zero live postings. Confirm boards before interpreting a student pilot. [Per-query results](evals/reports/v2/offline.json) · [Pilot task sheet](docs/pilot-tasks.md)

## Running the phase gates

For the offline gates, run `make setup`, start PostgreSQL, and run `make migrate` first. Set DATABASE_URL and TEST_DATABASE_URL to the disposable PostgreSQL service. Install Chromium with `cd web && npx playwright install chromium` or set CAMPUSMATCH_CHROMIUM to an installed binary. The browser gate builds the existing Next.js app and starts dedicated web and API processes on ports 3000 and 8000. GATE_WEB_PORT and GATE_API_PORT override those defaults. Live chat additionally requires a positive SPEND_CEILING_USD per process, with provider-level controls across restarts or replicas.


```bash
make gate-p1                      # disposable PostgreSQL migration and double seed
make gate-p2                      # retrieval, preserved regression set and blinded pool
make gate-p3                      # deterministic agent and Chromium replay
make gate-p4                      # recorded sync, leases, verification and personalization
uv pip install -r backend/requirements-benchmark.txt
make gate-p5                      # baseline from origin/main and exact/HNSW smoke
make gate-p6                      # fresh PostgreSQL acceptance and pilot status
```

P1 and P6 require the pinned image in the local Docker image cache. Fetch it with `docker pull pgvector/pgvector:0.8.1-pg16-bookworm`. BASE_REF overrides origin/main for P5. Pass PILOT_CSV to use private observations and JUDGMENTS for the blinded v2 CSV.

## Progress

- Last passing gate P6 on November 24, 2026 (local acceptance implementation 597ff0f). P1 passed on [hosted run 45259404224](https://github.com/ADIBAINS/campusmatch/actions/runs/45259404224) at 294d8e2. The later full suite failed four tests; PostgreSQL schema isolation was fixed in 05456ed.
- P2 (73caa40) passed 60 tests and both evaluations. P3 (7513f78) passed 61 tests and both browser replays. P4 (699d6b8) passed 63 tests. P5 passed the 63-test suite, baseline comparison, nine failure checks and the pgvector benchmark smoke. Full scale and model measurements are in the [experiment record](docs/experiments.md).
- P6 acceptance: `make gate-p6` started disposable PostgreSQL, installed dependencies, migrated, seeded nine postings twice, passed 63 tests and TypeScript, ran offline evaluation and the demo with zero failures, and passed both Chromium tests. Fixture/scripted chat and fixture/synthetic ranking data. Zero paid model calls.
- Next human task: confirm the allowed boards and grade the blinded held-out pool. The pilot kit is ready for observations.
- PENDING board allowlist, held-out human relevance and grounding judgments, verification calibration labels, live-provider credentials and budget, public hosting, and five campus pilot observations.
