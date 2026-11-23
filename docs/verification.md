# Implementation and verification record

For the current v2 phase gates and hosted CI, see [README Progress](../README.md#progress). The remainder preserves the earlier fixture-only environment and its outstanding checks at the time.

The repository started with the build spec. The Git metadata directory was empty and read-only in this workspace. The authored corpora and implementation are present as workspace files. Reports use a source hash when a Git commit is unavailable.

## Earlier fixture-only session

| Milestone | Verification |
|---|---|
| M0 | Python 3.12 dependencies and locked web dependencies installed from local caches. A clean SQLite file migrated. Two separate seed commands each reported six postings. Initial corpus tests verified counts, stable IDs, fictional URLs, fixed timestamps and exact evidence offsets. |
| M1 | The fixture SQL search and FastAPI tests passed for paid and unknown pay, incomparable rates, Delhi NCR, US-only remote exclusion, owner hides, staleness and closure. Saved a measured [SQLite query plan](../evals/reports/sqlite-query-plan.md). |
| M2 | Normal FastAPI routes passed fixture and recorded native-tool envelope checks for state, previous order, consent, duplicate replay, concurrent commits, owner isolation, leases, provider timeout and evidence validation. Next.js compiled and TypeScript passed. |
| M3 | Exact-vector mechanics tests passed with deterministic vectors. Closed and ineligible jobs never enter the result set. Current-revision joins, lexical fallback and soft preference direction passed. |
| M4 | Provider-shaped regressions passed for accepted, identical and edited snapshots, partial data, timeout, two misses, explicit closure, reopening, worker crashes, late completions and replay. |
| M5 | `make test-fixture` passed 53 tests and TypeScript. `make eval EVAL_ARGS='--database sqlite'` passed 20 conversation scenarios and evaluated 40 intents. `make demo EVAL_ARGS='--database sqlite'` replayed the seven fixture turns and the closure. Both Compose files parsed. |
| M6 | The exact NumPy baseline completed at 10k and 100k postings. Four synthetic feedback cases were measured. A deterministic cross-encoder ordering test exercised the 20-candidate cap. |

The [offline report](../evals/reports/offline.md) contains the p50 and p95 measured through in-process ASGI at concurrency 1 and the hardware and corpus sizes. Use 15 ms direct p95 and 100 ms scripted chat p95 as provisional regression targets for a repeat of that local fixture baseline. Establish network and production concurrency objectives on a representative host.

## Pending acceptance checks

| Check | Observed blocker | Reproduction |
|---|---|---|
| PostgreSQL migration, double seed, integration and actual PostgreSQL EXPLAIN | Docker socket permission denied and PostgreSQL connection unreachable. | On a host with Docker, run `make up`, `make migrate`, two separate `make seed` commands, `make test` and `make explain OUTPUT=.state/postgres-query-plan.md`. |
| Playwright browser replay after refresh | Cached Chromium stopped at startup when the sandbox denied a socket operation. The portable launcher also hit TCP listen restrictions. | Start the app on a normal host and run `make test-e2e`. CI runs the same tests on the HTTP entry point using the PostgreSQL fixture. |
| Live Greenhouse ingestion | The public board request for `razorpay` failed with DNS and connection errors. No live posting count or fact coverage was observed. | Allowlist a chosen board, run `make sync BOARD=your_board` and check the actual coverage file. |
| Native OpenAI provider smoke | `make eval-live` stopped before sending a request because the key was absent. Recorded tool responses exercised the adapter separately. | Supply an owner key and a budget, then run `make eval-live EVAL_ARGS='--turn-limit 4'`. |
| Real encoder and cross-encoder quality | The offline cache had no optional CPU Torch package, and model downloads were unreachable. | Run `make fetch-model` and `make fetch-cross-encoder` and follow the [experiment commands](experiments.md). |
| HNSW vs exact on 10k and 100k postings | The benchmark found PostgreSQL unreachable. Only the [NumPy exact baseline](../evals/reports/scale-numpy.md) is measured. | Run `make benchmark` with pgvector 0.8 or newer and the benchmark dependency installed. |
| Human relevance, grounding, and pilot | No completed human ratings or student participation were available. | Give reviewers the [blinded sheets](../evals/reports/review/) and recruit five students using the [pilot guide](pilot.md). |

This session did not claim the native deployment gate or publish a public instance. The fixture is the active data mode and keyword is the active ranker. Recorded provider cases, live attempts, synthetic evaluations and human sheets are separate artifacts.
