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

Run `make gate-p3` with the pinned pgvector image and Playwright Chromium already installed. The gate records an offline regression report and the browser walkthrough in `.state/p3-gate`. For the optional live smoke test, set `PROVIDER_API_KEY`, `MODEL_ID` and a positive `SPEND_CEILING_USD` in the server environment. For a non-default model, supply `PROVIDER_INPUT_PER_MTOK` and `PROVIDER_OUTPUT_PER_MTOK`. Each API process enforces its own spending ceiling.

## Progress

- Last passing gate: P2 automated checks (2026-11-24, tested commit `f20d7d7`). P1 passed on PostgreSQL at `294d8e2`. Current phase: P3.
- `UV_CACHE_DIR=/tmp/campusmatch-uv make gate-p2` exited 0 on PostgreSQL with 7 tests passed and zero fixture comparison failures. `UV_OFFLINE=1 UV_CACHE_DIR=/tmp/campusmatch-uv make test-fixture` passed 62 tests and TypeScript before the final export hardening, which was checked by the P2 gate.
- With the local P2 PostgreSQL connection loaded from `.state/p2-postgres.env`, `CAMPUSMATCH_PUBLIC_SOURCE_NETWORK=1 CAMPUSMATCH_PUBLIC_SOURCE_MAX_USD=0 make corpus CORPUS_ARGS=--fetch` built a live corpus of 3,362 active postings across 14 allowlisted boards. There were 92 live internships or early-career roles, 208 short of the live target. `make corpus CORPUS_ARGS='--synthetic-count 208'` added 208 separately reported synthetic internships.
- `CAMPUSMATCH_PUBLIC_MODEL_NETWORK=1 CAMPUSMATCH_PUBLIC_MODEL_MAX_USD=0 HF_HUB_DISABLE_IMPLICIT_TOKEN=1 UV_CACHE_DIR=/tmp/campusmatch-uv make models` loaded the pinned 384-dimensional encoder. `make embed` processed 61 tasks on the first import and 11 after the expansion. `make eval-label` completed a live keyword/vector/hybrid comparison with the local encoder and exported 120 held-out and 155 development candidate rows. The [live report](.state/p2-review/p2.md) and [blinded pool](.state/p2-review/relevance-pool.csv) are local.
- `make eval EVAL_ARGS='--p2 --corpus live --encoder local --as-of 2026-11-24T07:06:56.262657+00:00 --judgments .state/p2-review/relevance-human.csv --output .state/p2-human'` exited 0 on the frozen PostgreSQL corpus. All 120 human grades matched the pool for the 10 held-out intents, with no ranker fallbacks. The [report](.state/p2-human/p2.md) records keyword, vector and hybrid nDCG@5 of 0.277, 0.749 and 0.755, and pooled recall@10 of 0.207, 0.760 and 0.871.
- Outstanding checks: development judgments remain pending for the 10 development intents with candidates. Hosted CI and browser checks were not run in this P2 session.
- Needs human: provider key, model ID and spending ceiling for the optional live smoke test.
- Next task: run the P3 deterministic and browser gate.
