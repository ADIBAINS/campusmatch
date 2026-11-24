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
| One-host deployment, restore and rollback | [Runbook](docs/RUNBOOK.md) |
| Offline behavior and synthetic ranking | [Markdown](evals/reports/offline.md) · [JSON](evals/reports/offline.json) |
| Recorded environment and pending checks | [Verification record](docs/verification.md) |
| Human annotation and five-student pilot | [Review and pilot guide](docs/pilot.md) · [Blinded sheets](evals/reports/review/) |
| Scale and reranking experiments | [Experiment record](docs/experiments.md) · [Synthetic benchmark](evals/reports/scale-numpy.md) |

## Runtime settings

Put settings in `.env` or the application environment. Keep keys and session secrets on the server.

- `DATABASE_URL` is the host connection. `CONTAINER_DATABASE_URL` is the Compose connection. Run migrations before serving traffic. PostgreSQL 16 and pgvector are the production storage.
- `SESSION_SECRET` signs seven-day session cookies. Use a unique secret of at least 32 characters with `SECURE_COOKIE=true` and set `PUBLIC_ORIGIN` to the exact HTTPS origin when hosted.
- `DATA_MODE=fixture` uses frozen demo jobs. `DATA_MODE=live` uses only live sources. `GREENHOUSE_BOARDS` lists comma-separated allowlisted board tokens. `SOURCE_TIMEOUT` bounds each import attempt and `FRESHNESS_HOURS` defaults to 48.
- `AGENT_MODE=fixture` uses the scripted demo grammar. `AGENT_MODE=openai` uses native tool calls with `PROVIDER_API_KEY`, `MODEL_ID` and `SPEND_CEILING_USD`. `AGENT_TIMEOUT` defaults to 12 seconds and `AGENT_MAX_OUTPUT_TOKENS` to 400 per call. `DEMO_TRACE` enables the scripted fixture disclosure.
- `LIVE_EVAL_MAX_CALLS` caps the opt-in live evaluation alongside `SPEND_CEILING_USD`. Set `PROVIDER_INPUT_PER_MTOK` and `PROVIDER_OUTPUT_PER_MTOK` when changing models.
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

## Progress

- Last passing gate: P5 (2026-11-24, tested commit `cb4962b`). Current phase: P5, local release checks complete.
- `UV_CACHE_DIR=/tmp/campusmatch-uv make gate-p5` exited 0. Ruff, TypeScript, 73 PostgreSQL tests, five focused failure checks, the base-branch nDCG@5 comparison and a 1,000-row pgvector smoke benchmark passed.
- `CAMPUSMATCH_PUBLIC_BUILD_NETWORK=1 CAMPUSMATCH_PUBLIC_BUILD_MAX_USD=0 bash scripts/rehearse-release.sh` exited 0. Loopback HTTPS served the fixture release with a Secure and HttpOnly cookie, rejected a cross-origin write and restored nine postings and 27 evidence spans from backup.
- `OPENBLAS_NUM_THREADS=1 make benchmark BENCHMARK_ARGS='--engine pgvector --sizes 10000 100000 --queries 20 --output .state/p5-benchmark'` exited 0 using disposable PostgreSQL. The [synthetic scale report](evals/reports/p5/scale-pgvector.md) separates exact and HNSW results.
- The pinned local cross-encoder ran against the 120 P2 human judgments. The feedback experiment ran separately on authored synthetic judgments. The approved criteria kept keyword as the default and the reason flag off. Results and commands are in [the experiments report](docs/experiments.md).
- Pending: hosted GitHub Actions was not run in this local session. The P3 live-provider smoke still requires a server-side key, model ID and positive spending ceiling. P4 calibration has 101 human labels and zero unreliable examples, so precision and recall remain undefined.
- Needs human: approve P6 and provide at least five real pilot participants.
- Next task: prepare the P6 pilot materials and participant workflow once approved.
