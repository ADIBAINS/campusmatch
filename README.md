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

## Progress

- Last passing gate: P4 automated checks and live sync (2026-11-24, tested commit `31245ef`). Current phase: P4. The human verification review is recorded, with precision and recall undefined on this sample.
- `P4_LIVE_BOARD=enterpret GREENHOUSE_BOARDS=enterpret CAMPUSMATCH_PUBLIC_SOURCE_NETWORK=1 CAMPUSMATCH_PUBLIC_SOURCE_MAX_USD=0 UV_CACHE_DIR=/tmp/campusmatch-uv make gate-p4` exited 0. PostgreSQL ran 70 deterministic tests and the TypeScript check passed. The live Enterpret snapshot contained 14 postings and 2 open internships. The [live source report](.state/live-source-enterpret.json) is separate from recorded fixtures.
- `make build-static` and `make test-e2e` passed on the static API-served fixture demo with SQLite and the cached Chromium build. Three browser tests passed, including the verification chip and its reasons.
- With the local live PostgreSQL snapshot selected, `GREENHOUSE_BOARDS=enterpret LEVER_BOARDS= CAMPUSMATCH_PUBLIC_SOURCE_NETWORK=1 CAMPUSMATCH_PUBLIC_SOURCE_MAX_USD=0 make verify-links LINK_ARGS='--limit 5'` recorded five reachable public job links. `make verification-sample VERIFICATION_ARGS='--count 110'` exported 72 internships, 20 other early-career postings and 18 other live postings. No paid model calls were made.
- `UV_OFFLINE=1 UV_CACHE_DIR=/tmp/campusmatch-uv make verification-report VERIFICATION_ARGS='--sample .state/p4-review/verification-calibration.csv --judgments .state/p4-review/verification-human-validated.csv'` exited 0. Nine rows with changed employer URLs were excluded and two title encoding differences were restored from the original export. All 101 remaining human grades were `legitimate`. At threshold 50 the scorer flagged zero postings. The [calibration report](.state/p4-gate/verification.json) records 101 true negatives and undefined precision and recall.
- Pending: the P3 live provider smoke test requires a server-side key, model ID and positive spending ceiling. P2 development judgments remain pending.
- Needs human: review a follow-up sample containing unreliable postings to measure detection, or approve starting P5 with this limitation recorded.
- Next task: preserve the submitted calibration and wait for the next phase or follow-up sample decision.
