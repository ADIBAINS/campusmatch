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

## Build the P2 corpus and review pools

Run `make setup` first. Use `make gate-p2` with the pinned pgvector image cached in Docker for the offline PostgreSQL gate. The report and optional fixture review pool go to `.state/p2-gate`.

For a live comparison, configure an isolated PostgreSQL database in `DATABASE_URL`, set `DATA_MODE=live`, and set comma-separated `GREENHOUSE_BOARDS` and `LEVER_BOARDS`. Review the [source notes](docs/SOURCES.md) before fetching.

```bash
make migrate
CAMPUSMATCH_PUBLIC_SOURCE_NETWORK=1 CAMPUSMATCH_PUBLIC_SOURCE_MAX_USD=0 make corpus CORPUS_ARGS=--fetch
CAMPUSMATCH_PUBLIC_MODEL_NETWORK=1 CAMPUSMATCH_PUBLIC_MODEL_MAX_USD=0 HF_HUB_DISABLE_IMPLICIT_TOKEN=1 make models
make embed
make eval-label
```

`make corpus` reports the current counts and live target shortfalls. Use `CORPUS_ARGS='--csv curated.csv --collection campus'` for a curated import. The required CSV columns are `id,title,company,description,location,url`. Set `CORPUS_ARGS='--synthetic-count N'` to maintain a separately reported synthetic fixture source at the observed shortfall.

Annotate `.state/p2-review/relevance-pool.csv` using the [gold set instructions](evals/gold/README.md). Keep the corpus snapshot for the evaluation rerun.

## Progress

- Last passing v2 gate: P1 (2026-11-24, tested commit `294d8e2`). Current phase: P1, awaiting approval to start P2.
- Offline SQLite (2026-11-24): with a new temporary fixture database, `make migrate && make seed && make seed` exited 0 and both seeds printed `Fixture postings 9`. `UV_OFFLINE=1 UV_CACHE_DIR=/tmp/campusmatch-uv make test-fixture` passed 58 tests and TypeScript. An initial worker regression exposed an old observation being used as the enqueue time; the fixture loader now queues work at seed time.
- `UV_OFFLINE=1 UV_CACHE_DIR=/tmp/campusmatch-uv make eval EVAL_ARGS='--database sqlite --output /tmp/cm-p1-20261124-eval'` exited 0 with zero failures (scripted fixture agent, fixture vectors, synthetic ranking judgments).
- `CAMPUSMATCH_REGISTRY_SPENDING_CEILING_USD=0 docker pull pgvector/pgvector:0.8.1-pg16-bookworm` exited 0 after the public image download was approved.
- `UV_CACHE_DIR=/tmp/campusmatch-uv make gate-p1` exited 0. PostgreSQL migrated successfully, both fixture seeds produced 9 postings with identical table counts, and 20 tests passed. The measured PostgreSQL [query plan](docs/query-plan.md) is saved.
- Outstanding checks: 20 chat behavior cases are pending for P3. Hosted CI, browser and live checks were not run in this session. The imported implementation already includes tables and routes assigned to later phases in the spec.
- Needs human: review the P1 schema, eligibility SQL and query plan, then approve starting P2.
- Next task: reconcile the existing retrieval code with the P2 brief once approved.
