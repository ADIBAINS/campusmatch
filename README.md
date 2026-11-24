# CampusMatch

CampusMatch is a chat-first internship search for Indian engineering students. Search by role or keyword, refine the same conversation, and open the employer text behind a result’s location, pay or graduation rule. Saved and hidden decisions belong to the current browser session.

## Architecture

```mermaid
flowchart LR
    UI["Chat, filters and inbox"] --> API["FastAPI"]
    API --> Agent["Scripted or native tool-calling agent"]
    API --> Search["Eligibility SQL, keyword and exact vector retrieval"]
    Search --> DB[("PostgreSQL 16 + pgvector")]
    ATS["Greenhouse, Lever and curated CSV"] --> Ingest["Importer and leased embedding worker"]
    Ingest --> DB
    DB --> Eval["Offline evaluation and human review"]
```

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
| Three-minute interview walkthrough | [Demo script](docs/DEMO.md) |
| Architecture, filter rules and API requests | [Architecture and API](docs/architecture.md) |
| One-host deployment, restore and rollback | [Runbook](docs/RUNBOOK.md) |
| Hosted fixture demo on free plans | [Northflank and Vercel deployment](docs/DEPLOY_FREE.md) |
| Recorded environment and pending checks | [Verification record](docs/verification.md) |
| Human annotation and five-student pilot | [Pilot guide](docs/pilot.md) · [Student tasks](docs/pilot/student-tasks.md) · [Observation template](docs/pilot/observations.csv) |
| Scale and reranking experiments | [Experiment record](docs/experiments.md) · [PostgreSQL benchmark](evals/reports/p5/scale-pgvector.md) |

The [measured PostgreSQL query plan](docs/query-plan.md) uses 9 fixture postings. The plan records the bound role, pay, graduation and location criteria plus actual buffer and timing output.

`make eval` and `make demo` write JSON and Markdown reports to `.state/eval/`. The `--output` option sets a different directory.

## Try the API

```bash
curl -fsS http://localhost:8000/v1/health/ready
curl -fsS http://localhost:8000/v1/search \
  -H 'X-CampusMatch: 1' -H 'Content-Type: application/json' \
  -d '{"criteria":{"query":"backend","graduation_year":2028,"locations":[{"mode":"office","city":"Delhi NCR"}]},"limit":5}'
```

See the [session, chat and feedback requests](docs/architecture.md#api-requests) for versioned conversations and prior-result references.

## Runtime settings

Put settings in `.env` or the application environment. Keep keys and session secrets on the server.

- `DATABASE_URL` is the host connection. `CONTAINER_DATABASE_URL` is the Compose connection. Run migrations before serving traffic. PostgreSQL 16 and pgvector are the production storage.
- `SESSION_SECRET` signs seven-day session cookies. Use a unique secret of at least 32 characters with `SECURE_COOKIE=true` and set `PUBLIC_ORIGIN` to the exact HTTPS origin when hosted.
- `DATA_MODE=fixture` uses frozen demo jobs. `DATA_MODE=live` uses only live sources. `GREENHOUSE_BOARDS` lists comma-separated allowlisted board tokens. `SOURCE_TIMEOUT` bounds each import attempt and `FRESHNESS_HOURS` defaults to 48.
- `AGENT_MODE=fixture` uses the scripted demo grammar. `AGENT_MODE=openai` uses native tool calls with `PROVIDER_API_KEY`, `MODEL_ID` and `SPEND_CEILING_USD`. `AGENT_TIMEOUT` defaults to 12 seconds and `AGENT_MAX_OUTPUT_TOKENS` to 400 per call. `DEMO_TRACE` enables the scripted fixture disclosure.
- `LIVE_EVAL_MAX_CALLS` caps the opt-in live evaluation alongside `SPEND_CEILING_USD`. Set `PROVIDER_INPUT_PER_MTOK` and `PROVIDER_OUTPUT_PER_MTOK` when changing models.
- `EMBEDDING_MODE=local` reads the pinned all-MiniLM-L6-v2 revision from `EMBEDDING_CACHE`. `make fetch-model` installs optional CPU dependencies and downloads the model. `make embed` drains embedding tasks. The default `RANKER=auto` selects hybrid retrieval in live mode with local embeddings enabled and keyword search for fixture mode and exact known skill lookups. Set `RANKER=keyword` to use lexical retrieval throughout. `FUSION_WEIGHT=0.85` and `REASON_RERANK=false` are the tested settings.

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

## P3 chat demo and daily inbox

With dependencies installed and a local PostgreSQL database, build and serve the static chat page from the API.

```bash
make migrate
make seed
make build-static
PUBLIC_ORIGIN=http://localhost:8000 PYTHONPATH=backend:. uv run --frozen uvicorn campusmatch.api.main:create_app --factory --host 127.0.0.1 --port 8000
```

[Open the local demo](http://localhost:8000/). The fixture assistant is scripted and direct keyword search also works. To receive a digest, save preferences in **Filters**, open **Inbox**, and turn on the daily digest. Run `make digest` against the same database to generate today’s matches.

The P2 live retrieval evaluation used 120 **human** grades across 10 held-out intents and the pinned local encoder. Recall@10 is measured against the judged pool.

| Ranker | nDCG@5 | Recall@10 | MRR |
| --- | ---: | ---: | ---: |
| Keyword | 0.277 | 0.207 | 0.533 |
| Vector | 0.749 | 0.760 | 1.000 |
| Hybrid | 0.755 | 0.871 | 1.000 |

The **fixture** chat evaluation uses authored conversation expectations and a scripted provider. The CI comparison uses fixture vectors and **synthetic** ranking judgments. The PostgreSQL scale benchmark also uses synthetic vectors. These reports measure different workloads.

Run `make gate-p3` with the pinned pgvector image and Playwright Chromium already installed. Set `CAMPUSMATCH_CHROMIUM` to use an existing Chromium executable. The gate records an offline regression report in `.state/p3-gate` and exercises the local demo in Chromium. For the optional live smoke test, set `PROVIDER_API_KEY`, `MODEL_ID` and a positive `SPEND_CEILING_USD` in the server environment. For a non-default model, supply `PROVIDER_INPUT_PER_MTOK` and `PROVIDER_OUTPUT_PER_MTOK`. Each API process enforces its own spending ceiling.

## P4 live sync and verification

Run `make migrate` before starting the worker. In live mode it checks both board allowlists and runs one complete import per board per UTC day. It also generates a daily digest for opted-in profiles. The sync needs `CAMPUSMATCH_PUBLIC_SOURCE_NETWORK=1` and `CAMPUSMATCH_PUBLIC_SOURCE_MAX_USD=0`. Manual imports use the same snapshot rules.

```bash
DATA_MODE=live GREENHOUSE_BOARDS=enterpret CAMPUSMATCH_PUBLIC_SOURCE_NETWORK=1 CAMPUSMATCH_PUBLIC_SOURCE_MAX_USD=0 make sync BOARD=enterpret
DATA_MODE=live GREENHOUSE_BOARDS=enterpret CAMPUSMATCH_PUBLIC_SOURCE_NETWORK=1 CAMPUSMATCH_PUBLIC_SOURCE_MAX_USD=0 make verify-links LINK_ARGS='--limit 5'
make gate-p4
```

Pass `PROVIDER=lever` with a board in `LEVER_BOARDS` for a manual Lever sync. For the optional live gate check, set `P4_LIVE_BOARD` and the applicable allowlist and networking settings. Use `P4_LIVE_PROVIDER=lever` for Lever.

The verification chip explains signal checks for the current revision. Search eligibility stays independent of this score. Set `RANKER=personalized` to diversify the top five results and `REASON_RERANK=true` to use an explicitly selected “too senior” reason in soft ranking.

Run `DATA_MODE=live make verification-sample` on the live database to prepare the [calibration review](docs/verification-calibration.md).

## P5 release checks

Run `make setup`, then `make gate-p5` with the pinned pgvector image cached. The local gate evaluates the saved pre-P5 main commit by default. Set `CI_EVAL_BASE_REF` to measure a different base commit. The PR workflow measures the actual base SHA and fails if any mandatory case fails or if held-out nDCG@5 drops more than `CI_NDCG_MARGIN` (default 0.02). The gate uses fixture vectors and authored synthetic judgments.

Use the [runbook](docs/RUNBOOK.md) for the local HTTPS rehearsal or a single-host release. See [observed scale and reranking results](docs/experiments.md) for the configuration and reports.

## Final acceptance and pilot

Run `make gate-p6` with the pinned pgvector image, cached Python and npm dependencies, and Playwright Chromium available. The gate creates a disposable PostgreSQL database, runs setup, compares two seeds, exercises failure cases in the full suite, replays the scripted demo, and tests the API-served browser build. Set `P6_LIVE_BOARD` and the public-source settings for an independent live check. Use `P6_HUMAN_REPORT` to verify a prior complete live held-out report.

Run at least five campus sessions using the [moderator guide](docs/pilot.md). After recording observations in `.state/pilot/observations.csv`, run `make pilot-report`. The report separates corpus and agent modes.

## Telegram chat

Run `make bot-sim` after `make setup` to try the private-chat flow with fixture data and no network. Type `/start`, then use `/tap TOKEN` with the Accept button’s token. `make bot-poll` starts the local Telegram poller. `make bot-webhook URL=...` registers an HTTPS webhook for the API and worker. [Setup and commands](docs/telegram.md)

`make gate-telegram` covers the Telegram adapter and the existing deterministic backend, evaluation, and browser suites. It uses the cached pgvector image, dependencies, and Chromium. The Telegram delivery smoke runs when both `TELEGRAM_BOT_TOKEN` and `TELEGRAM_TEST_CHAT_ID` are configured.

## Engineering decisions to discuss

- **SQL and indexing.** Current-revision joins, shared eligibility predicates and the recorded PostgreSQL plan show how filters and indexes interact.
- **Retrieval and evaluation.** Reciprocal rank fusion, current-revision vectors, pooled judgments and the regression gate make quality measurable.
- **Agent tool calling.** Typed patches, owner-scoped references, versioned commits and evidence validation constrain the assistant’s behavior.
- **Reliability and delivery.** Snapshot completeness, task leases, dependency fallbacks, HTTPS and the restore rehearsal cover failure handling and operations.

## Observed failures and improvements

- Run `DATA_MODE=live make coverage` against the live PostgreSQL database to count current internships, India-eligible and Delhi NCR listings, unknown pay and graduation fields, and eligible versus keyword-matching listings per gold intent. To reproduce a saved snapshot, pass a timezone-aware `--as-of` through `COVERAGE_ARGS`.
- Searches with fewer than three results can preview one filter change at a time. The filters change only on click. A conversation-scoped `GET /v1/jobs/{id}/why-not?conversation_id=...` explains which eligibility rules an earlier result fails. It includes the current employer evidence when available.

- The cross-encoder moved an HR role above a human-judged operations match. The next experiment should judge new top-ten candidates and test evidence-based ranking before promotion. [Ranking experiments](docs/experiments.md)
- HNSW with a 1% filter underfilled all 20 queries at 100,000 synthetic vectors with `ef_search=40`. Exact filtered search stays enabled. A future index experiment should test selective subsets at acceptable recall. [Scale results](evals/reports/p5/scale-pgvector.md)
- The verification review had zero unreliable postings among 101 valid human grades. A follow-up set needs confirmed unreliable postings before measuring detection. [Calibration guide](docs/verification-calibration.md)

## Progress

- Free hosting rehearsal (2026-11-24): `make migrate` and `make seed` worked with a standard `postgresql://` connection URL. `npm --prefix web run build` and `make test-e2e` passed all four Chromium tests through the Next.js proxy to a separate FastAPI process. The run used the fixture corpus and scripted agent. [Rehearsal log](.state/free-hosting-check.log)
- Hosted fixture demo (2026-11-24, deployed revision `a21b2a0`): `vercel deploy --prod` reached READY on Hobby. Northflank Developer Sandbox runs the API, Telegram worker and private PostgreSQL 16. Migration `0004`, pgvector 0.8.3 and nine fixture postings were verified after two seeds. The [production site](https://campusmatch-mu.vercel.app) passed the secure-cookie search, refinement, history and test-owner deletion checks.
- Telegram accepted the hosted HTTPS webhook. An unsigned request returned 403. The worker processed two updates from the allowlisted test chat. PENDING: confirm consent and one hosted Telegram search. [Free hosting setup](docs/DEPLOY_FREE.md)
- Telegram gate (2026-11-24): `UV_CACHE_DIR=/tmp/campusmatch-uv CAMPUSMATCH_CHROMIUM=/home/bains/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell make gate-telegram` exited 0. It passed 101 PostgreSQL tests, including 13 Telegram tests, and four Chromium tests. The fixture evaluation and demo had zero failures. [Full Telegram gate log](.state/gate-telegram.log)
- `UV_CACHE_DIR=/tmp/campusmatch-uv UV_OFFLINE=1 uv run --frozen pytest backend/tests/test_telegram.py -q` passed 13 SQLite tests. `make bot-sim` completed the fixture consent and first search over stdin and stdout. PENDING: telegram token. Set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_TEST_CHAT_ID` for the optional delivery smoke. [Telegram setup](docs/telegram.md)
- Last passing gate: P6 automated acceptance (2026-11-24, repository cleanup). Current phase: P6, with the student pilot pending.
- `UV_CACHE_DIR=/tmp/campusmatch-uv CAMPUSMATCH_CHROMIUM=/home/bains/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell P6_HUMAN_REPORT=.state/review-improvements/ranking/p2.json P6_LIVE_BOARD= PROVIDER_API_KEY= OPENAI_API_KEY= SPEND_CEILING_USD= make gate-p6` exited 0. Ruff, TypeScript, 88 PostgreSQL tests and four Chromium tests passed. The fixture evaluation and demo reported zero failures. Live sync, the live model and human reviews remain pending as listed below. [Cleanup acceptance log](.state/cleanup-gate-p6.log)
- `make gate-p6` exited 0 in a clean detached worktree with `P6_LIVE_BOARD=enterpret`, the approved source settings, the cached Chromium build and `P6_HUMAN_REPORT` pointing to the frozen P2 human report. Setup ran offline, both seeds left identical table counts with nine fixture postings, 75 PostgreSQL tests and three browser tests passed, and `make eval` and `make demo` reported zero failures. [Acceptance log](.state/p6-gate/acceptance.log)
- The separate Compose `make up`, `make migrate`, `make seed`, `make seed` rehearsal reached PostgreSQL fixture readiness on remapped loopback ports. The static [local demo](http://localhost:8001/) serves the fixture corpus with a scripted agent and an isolated SQLite file.
- `make eval EVAL_ARGS='--encoder local --ranker keyword --ranker vector --ranker hybrid --output .state/p6-local-encoder'` exited 0 with the pinned local encoder and authored synthetic judgments. The P6 public sync returned 14 Enterpret postings and two open internships. The previously completed human-held-out report covered all 10 live intents with 120 human grades. [Verification record](docs/verification.md)
- Pending: real student observations, development and human grounding judgments, native live-provider credentials and spending ceiling, hosted CI and public deployment. No paid model calls were made.
- Needs human: run the four tasks with at least five students and return the completed [observation CSV](docs/pilot/observations.csv).
- Next task: run `make pilot-report` on the observations and use the failures to prioritize product improvements.
- Review implementation at `0622aec`: `UV_CACHE_DIR=/tmp/campusmatch-uv CAMPUSMATCH_CHROMIUM=/home/bains/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell P6_HUMAN_REPORT=.state/review-improvements/ranking/p2.json make gate-p6` exited 0. It passed 88 PostgreSQL and four Chromium tests, including one-click recovery and evidence for a prior exclusion. [Review acceptance log](.state/review-improvements/gate.log)
- With the frozen live PostgreSQL snapshot configured, `make coverage COVERAGE_ARGS='--as-of 2026-11-24T07:06:56.262657+00:00 --output .state/review-improvements/coverage.json'` found 14 India-eligible internships among 72 eligible internships worldwide, zero Delhi NCR offices and zero India-remote listings. All 14 lacked known pay status and graduation rules. Twenty of 30 gold intents had at least three eligible postings, and four had three keyword matches, with India applied where an intent had no location filter. [Coverage counts](.state/review-improvements/coverage.json)
- `make eval EVAL_ARGS='--p2 --corpus live --encoder local --as-of 2026-11-24T07:06:56.262657+00:00 --judgments .state/p2-review/relevance-human.csv --output .state/review-improvements/ranking'` completed with 10/10 hybrid wins versus keyword and a paired 95% nDCG@5 gain interval of +0.343 to +0.633. The warm local API benchmark measured 717 ms hybrid versus 175 ms keyword p95, with 10 serial requests per mode. Cold app creation took 10.9 seconds with the local encoder. Deployment-host latency is pending. [Ranker report](.state/review-improvements/ranking/p2.md) and [local API timings](.state/review-improvements/auto-latency.json)
- Next review follow-up: grow verified Delhi NCR and India-remote supply and use the expanded pilot sheet to measure recovery and useful results. The [updated fixture demo](http://localhost:8002/) demonstrates the search changes.
- Repository cleanup: `make gate-p1` exited 0 in an archive of the staged tree with 20 PostgreSQL tests passing. `make eval EVAL_ARGS='--database sqlite'` and `make demo EVAL_ARGS='--database sqlite'` each reported zero failures. `PYTHONPATH=backend:. uv run --frozen python -m evals.feedback_experiment --database sqlite` and `OPENBLAS_NUM_THREADS=1 make benchmark BENCHMARK_ARGS='--engine numpy --sizes 1000 --queries 3'` wrote synthetic reports under `.state`. [P1 gate log](.state/cleanup-gate-p1.log)
- `PYTHONPATH=backend:. uv run --frozen python -m evals.ci_gate .state/ci-main/offline.json .state/p6-gate/offline/offline.json --margin 0.02` exited 0. Held-out nDCG@5 matched the recorded synthetic CI baseline for keyword, vector and hybrid.
