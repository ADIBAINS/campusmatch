# CampusMatch

CampusMatch helps Indian engineering students find internships through chat, keyword search, and employer-backed eligibility filters.

## Overview

Describe a role and your constraints, refine the same search, and inspect the employer text behind pay, location, and graduation requirements. Search as a guest or sign in to access your searches and job library across browsers. Resend handles email registration, recovery, and email alerts when its server-side key and verified sender are configured; the default remains unavailable. The offline fake is used by tests only.

The [hosted site](https://campusmatch-mu.vercel.app) searches approved live employer feeds with keyword ranking and a scripted assistant. Local fixture mode uses nine fictional listings. Optional semantic ranking and OpenAI tool calling require separate configuration. The hosted Telegram bot currently uses a test allowlist.

## Contents

- [Tech stack](#tech-stack)
- [Prerequisites](#prerequisites)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [Usage](#usage)
- [Project structure](#project-structure)
- [Architecture](#architecture)
- [Testing](#testing)
- [Deployment](#deployment)
- [API documentation](#api-documentation)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [Known limitations](#known-limitations)
- [License and maintainers](#license-and-maintainers)
- [Progress](#progress)

## Tech stack

| Layer | Versions used by the repository |
| --- | --- |
| API and worker | Python 3.12, FastAPI 0.141.1, Uvicorn 0.52.4, Pydantic 2.13.5 |
| Persistence | SQLAlchemy 2.0.52, Alembic 1.19.1, psycopg 3.3.4, PostgreSQL 16 and pgvector 0.8.1 in local Compose. SQLite is available for fixtures. |
| Web | Next.js 16.4.6, React 19.2.8, TypeScript 5.9.3 |
| Tooling and infrastructure | uv 0.11.9 in CI and Docker, npm, Docker Compose, GitHub Actions, Caddy for single-host HTTPS |
| Tests | pytest 9.1.1, Ruff 0.17.6 in the lockfile, Playwright 1.61.0 |

## Prerequisites

- Git and access to the GitHub repository, plus Bash, GNU Make, and curl. The commands below use Linux or WSL.
- Python 3.12 through [uv](https://docs.astral.sh/uv/) and Node.js 22 or newer with npm. CI and the web Dockerfile use Node.js 24.13.0.
- Docker and Docker Compose for PostgreSQL, CI-equivalent integration tests, and release gates. The SQLite quickstart runs without Docker.
- Network access for the first dependency and image install. With dependencies installed, fixture mode needs neither external credentials nor an internet connection. Live Telegram and OpenAI modes need the corresponding credentials in [Configuration](#configuration).

## Getting started

<a id="start-the-fixture-demo"></a>

### Run locally with SQLite

Run these commands from a new checkout of `main`.

```bash
git clone https://github.com/ADIBAINS/campusmatch.git
cd campusmatch
make setup PORTABLE=1
make up PORTABLE=1
```

Open [the web app on port 3000](http://localhost:3000) or [Swagger UI on port 8000](http://localhost:8000/docs). `make setup` creates `.env` from the example when it is absent and installs locked dependencies. The portable launcher migrates and seeds `.state/fixture.db`, builds the web app, and starts both processes. Stop it with Ctrl+C.

### Run with PostgreSQL and Docker Compose

Use a fresh checkout or restore the PostgreSQL `DATABASE_URL` from [.env.example](.env.example) after using the SQLite setup. Stop any previous local server before starting Compose.

```bash
make setup
make up
make seed
curl -fsS --retry 8 --retry-connrefused http://localhost:3000/v1/health/ready
```

Compose starts PostgreSQL, runs migrations through the `migrate` service, and starts the API, worker, and web app. `make seed` loads the fixtures into that PostgreSQL database and can be run again. Open [the web app](http://localhost:3000). Run `make down` to stop the containers and retain the database volume.

## Configuration

Copy [.env.example](.env.example) through `make setup`. Backend processes load `.env` and respect variables supplied by the process environment. The Next.js build reads its own environment. Keep keys and database credentials in private server configuration.

| Variable | Purpose | Required? | Example or default |
| --- | --- | --- | --- |
| `DATABASE_URL` | Database used by host commands and the standalone API. | PostgreSQL or live mode | `.env.example` uses local PostgreSQL on port 5432. Without an env file the API defaults to SQLite. |
| `CONTAINER_DATABASE_URL` | Database URL injected into Compose services. | Custom Compose database | Defaults to the `db` service on port 5432. |
| `CAMPUSMATCH_BUILD_REVISION` | Commit revision reported by the API and worker and embedded in the web build. | Recommended for deployments | `unknown` locally; set to the same commit SHA for all services. |
| `POSTGRES_PASSWORD` | Database password for Compose. Update both connection URLs when changing it. | Hosted Compose | `campusmatch` for local Compose |
| `PUBLIC_ORIGIN` | Primary browser origin allowed to make writes. | Hosted or custom origin | `http://localhost:3000` |
| `PUBLIC_ORIGIN_ALIASES` | Comma-separated additional browser origins allowed to make writes. Use exact URLs without paths or trailing slashes. | Optional | Empty |
| `TRUSTED_PROXIES` | Proxy IP addresses or CIDR ranges permitted to supply the client address used by account throttles. | Behind a trusted reverse proxy | Empty |
| `SESSION_SECRET` | Signs browser session cookies. | Unique secret of at least 32 characters for HTTPS | Local fixture default in `.env.example` |
| `SECURE_COOKIE` | Add the Secure attribute to session cookies. | `true` for HTTPS | `false` locally |
| `NEXT_PUBLIC_SITE_URL` | Canonical URL embedded in static metadata, sitemap, and social previews. Set before the web build. | Hosted web deployment | `https://campusmatch-mu.vercel.app` |
| `RESEND_API_KEY`, `RESEND_FROM_EMAIL` | Server-only Resend credential and verified sender address. Set both on the API and worker services to enable account email and digest delivery; never expose the key to the browser or logs. | Email delivery | Empty; email delivery is unavailable |
| `DATA_MODE` | Select the `fixture` or `live` corpus. | No | `fixture` |
| `AGENT_MODE` | Select the scripted `fixture` or tool-calling `openai` agent. | No | `fixture` |
| `PROVIDER_API_KEY`, `OPENAI_API_KEY` | OpenAI key. The first takes precedence. | OpenAI mode | Empty |
| `MODEL_ID`, `OPENAI_MODEL` | OpenAI model. The first takes precedence. | To override the default | `gpt-4.1-mini-2025-04-14` |
| `SPEND_CEILING_USD` | Positive spending ceiling enforced per provider process. | OpenAI mode | Empty |
| `PROVIDER_INPUT_PER_MTOK`, `PROVIDER_OUTPUT_PER_MTOK` | Input and output rates per million tokens for the budget calculation. | Non-default provider model | Built-in rates for the default model |
| `AGENT_TIMEOUT`, `AGENT_MAX_OUTPUT_TOKENS` | Turn timeout in seconds and completion limit per call. | No | `12`, `400` |
| `LIVE_EVAL_MAX_CALLS` | Call limit for the live evaluation. | No | `10` |
| `GREENHOUSE_BOARDS`, `LEVER_BOARDS` | Comma-separated allowlists of employer board identifiers. | Live import for the selected provider | Empty |
| `CAMPUSMATCH_PUBLIC_SOURCE_NETWORK`, `CAMPUSMATCH_PUBLIC_SOURCE_MAX_USD` | Explicit opt-in for public board requests and link checks. | Networked source operations | Set to `1` and `0` together |
| `SOURCE_TIMEOUT`, `FRESHNESS_HOURS` | Source timeout in seconds and maximum posting age in hours for search. | No | `15`, `48` |
| `VERIFICATION_THRESHOLD` | Minimum score to label a posting verified. | No | `50` |
| `OLD_POSTING_WARNING_DAYS` | Age after which job detail shows a neutral posting-age notice. | No | `180` |
| `EMBEDDING_MODE`, `EMBEDDING_CACHE` | Enable the pinned local encoder and point it at the model cache. | Optional semantic search | `off`, `.state/models` |
| `RANKER` | `auto`, `keyword`, `vector`, `hybrid`, `personalized`, or `cross_encoder`. | No | `auto` |
| `FUSION_WEIGHT`, `REASON_RERANK` | Retrieval weight when preferred skills contribute to ranking, and opt-in reason-based reranking. | No | `0.85`, `false` |
| `DEMO_TRACE` | Allow redacted trace access in scripted fixture mode. | No | `true` locally |
| `INTERNAL_API_URL` | Upstream origin for the Next.js `/v1` rewrite. Set at build time. | Separate API host | `http://127.0.0.1:8000` locally, `http://api:8000` in Compose |
| `TELEGRAM_MODE` | `off`, `fake`, `polling`, or `webhook`. | No | `off` |
| `TELEGRAM_BOT_TOKEN` | Server-side Telegram Bot API credential. | Polling, webhook registration, and live worker | Empty |
| `TELEGRAM_WEBHOOK_SECRET` | Shared secret for Telegram’s webhook header. | Webhook mode and registration | Empty |
| `TELEGRAM_ALLOWED_USER_IDS`, `TELEGRAM_MAX_TURNS_PER_DAY` | Optional comma-separated private-chat allowlist and UTC daily turn cap per user. | No | Empty allowlist, `30` turns |
| `TELEGRAM_TEST_CHAT_ID` | Private chat that receives the optional live smoke-test message. | Live Telegram smoke | Empty |

`PORTABLE_DATABASE_URL` overrides the portable launcher's fixture database. `CAMPUSMATCH_STATIC_DIR` overrides the API-served static directory, which defaults to `web/out`. Test and deployment overrides are described below.

## Usage

Open `/signin/` to sign in with an existing username or verified email. `/signup/`, password recovery, email verification, and email alerts require both `RESEND_API_KEY` and `RESEND_FROM_EMAIL`; until configured, the API reports `email_available: false` and email-based account actions are unavailable. Legacy username accounts remain supported. Guest searches and saved decisions are carried over by the account registration flow when email delivery is enabled.

The shared workspace is available at `/search/`, `/saved/`, `/alerts/`, `/history/`, and `/settings/`. `/account/` and `/inbox/` are client redirects to the current account and Alerts pages. Settings includes account export and deletion; deletion continues to use `DELETE /v1/me`.

To connect Telegram, choose **Get link code** in your workspace. In the private CampusMatch chat, accept the bot’s consent prompt, send the generated `/link` command, and tap **Connect account**. Refresh the workspace to confirm the connection. Send `/saved` to see the shared library or `/remember` to use your current Telegram filters for future searches. [Telegram channel guide](docs/telegram.md)

<a id="p3-chat-demo-and-daily-inbox"></a>

1. Start a conversation with “I graduate in 2028. Find backend internships in Delhi NCR. I know Go and SQL.”
2. Refine with “Remote within India works too. Only show confirmed paid roles.”
3. Ask “Why is the second one here? Am I eligible?” and open **View evidence**. Use **Filters** or direct keyword search for typed criteria. Save preferences and enable the daily digest in **Alerts** to use the in-app digest.

The direct search endpoint also works without a session cookie. This command uses the local web proxy and returns the eligible fixture IDs `A`, `D`, and `E` for the requested constraints.

```bash
curl -fsS http://localhost:3000/v1/search \
  -H 'X-CampusMatch: 1' \
  -H 'Content-Type: application/json' \
  -d '{"criteria":{"query":"backend","graduation_year":2028,"locations":[{"mode":"office","city":"Delhi NCR"}]},"limit":5}'
```

Each card includes an ID, employer facts, evidence spans, and a source link. The response also includes `applied_filters`, `warnings`, `suggestions`, and `next_cursor`. See the [session and turn request examples](docs/architecture.md#api-requests) for creating a cookie-backed conversation.

Response excerpt with one field per card:

```json
{
  "cards": [{"id": "A"}, {"id": "D"}, {"id": "E"}],
  "next_cursor": null
}
```

[Configuration](#configuration) covers the OpenAI provider settings. [Testing](#testing) includes the recorded relevance comparison and fixture replay commands.

| Command | Use |
| --- | --- |
| `make demo EVAL_ARGS='--database sqlite'` | Replay the deterministic fixture conversation in an isolated database. |
| `make bot-sim` | Run an offline private chat on stdin/stdout. Enter `/start`, then `/tap TOKEN` with the printed Accept token. |
| `make digest` | Generate today's in-app matches for opted-in profiles in the configured database. |
| `make explain OUTPUT=.state/postgres-query-plan.md` | Record the eligibility query plan for the configured database. |
| `make corpus` | Report current source counts and coverage shortfalls in the configured database. |
| `make reparse` | Dry-run a stored-source reparse and print per-job before/after summaries. No network access. |

Run `make migrate` before `make reparse`; inspect the dry-run report before applying it with `make reparse REPARSE_ARGS=--apply`. Reparse uses only stored source fields and makes no network requests. Do not apply it to a production database without approval. For live employer feeds, use a separate migrated PostgreSQL database and a configured allowlist. `make sync BOARD=...` defaults to Greenhouse. Pass `PROVIDER=lever` for a Lever board. Follow the [source notes](docs/SOURCES.md) and [runbook](docs/RUNBOOK.md) before enabling source networking. `make fetch-model` installs optional dependencies and downloads the pinned encoder. `make embed` processes queued embeddings. For live Telegram polling or webhook setup, see the [Telegram guide](docs/telegram.md).

## Project structure

```text
.
├── backend/
│   ├── campusmatch/
│   │   ├── api/           # FastAPI routes, session ownership, versioned turns
│   │   ├── agent/         # Tool schemas, patch merge, grounding, provider adapters
│   │   ├── channels/      # Telegram ingress, transports, deduplication, rendering
│   │   ├── db/            # SQLAlchemy schema and engine setup
│   │   ├── ingest/        # Employer feeds, revision storage, leased task worker
│   │   ├── search/        # Eligibility SQL, ranking, evidence, and digests
│   │   ├── cli.py         # Migration, ingestion, and worker entry points
│   │   └── settings.py    # Backend runtime configuration
│   ├── migrations/       # Alembic schema revisions
│   └── tests/             # Backend, integration, and Telegram tests
├── web/                   # Next.js application and Playwright tests
├── evals/                 # Corpora, fixtures, evaluation runners, and reports
├── scripts/               # Fixture launchers, phase gates, and release rehearsal
├── deploy/                # Caddy configuration and Compose overlays
├── .github/workflows/     # CI verification
├── docs/                  # Specification, runbooks, and evaluation guidance
├── compose.yaml           # Database, migration, API, worker, and web services
└── Makefile               # Developer commands
```

## Architecture

### High-level design

The web app proxies `/v1` to FastAPI on the user's origin. Telegram sends HTTPS webhook requests with a shared secret, and FastAPI queues them for the worker. PostgreSQL stores listings, state, and both embedding and Telegram tasks. Fixture mode keeps listing and assistant operations local.

```mermaid
flowchart LR
    Browser["Browser"] --> Web["Next.js"]
    Web -->|"/v1 proxy"| API["FastAPI"]
    Telegram["Telegram Bot API"] -->|"HTTPS webhook"| API
    API -->|"Sessions, search, turns, incoming updates"| DB[("PostgreSQL 16 + pgvector")]
    Worker["CampusMatch worker"] -->|"Claims leased tasks"| DB
    Worker -->|"Sends replies"| Telegram
    Worker -->|"Fetches allowlisted boards in live mode"| ATS["Greenhouse and Lever"]
    API -.->|"Optional tool calls"| OpenAI["OpenAI API"]
    Worker -.->|"Optional document embeddings"| Encoder["Pinned local encoder"]
    API -.->|"Optional query embeddings"| Encoder
```

Local Compose runs the API, web app, worker, and database together. The hosted demo runs Next.js on Vercel and keeps the API, worker, and private PostgreSQL on Northflank. The worker shares the API image and runs a different command.

### Low-level design

| Module | Responsibility |
| --- | --- |
| `api.main`, `api.session`, `api.accounts` | Validate requests, create and verify sessions, and store or delete owner data. |
| `api.conversation.submit` | Reserve a request lease, execute a tool, recheck results, and commit a turn against a conversation version. |
| `agent.contracts`, `agent.service` | Validate tool inputs, merge explicit filter changes, resolve scoped result references, and render grounded facts. |
| `search.repository`, `search.service` | Build shared eligibility predicates, rank candidates, and read current evidence. |
| `ingest.store`, `ingest.worker` | Preserve source revisions and claim, retry, or quarantine durable tasks. |
| `channels.webhook`, `channels.bot` | Authenticate Telegram requests, map consenting chat identities to owners, and delegate turns to the conversation service. |

These are selected relationships from the [SQLAlchemy schema](backend/campusmatch/db/schema.py). Revision facts and embeddings use the composite `(job_id, revision)` key. A turn has a unique `(conversation_id, client_request_id)` pair. Telegram update IDs are unique and can each own one queue task.

```mermaid
erDiagram
    SOURCES ||--o{ SYNC_RUNS : records
    SOURCES ||--o{ JOBS : publishes
    JOBS ||--o{ JOB_REVISIONS : versions
    JOB_REVISIONS ||--o{ JOB_LOCATIONS : describes
    JOB_REVISIONS ||--o{ JOB_SKILLS : describes
    JOB_REVISIONS ||--o{ ELIGIBILITY_RULES : records
    JOB_REVISIONS ||--o{ EVIDENCE : grounds
    JOB_REVISIONS ||--o{ EMBEDDINGS : indexes
    JOB_REVISIONS |o--o{ TASKS : "embedding task"
    SESSIONS ||--o| PROFILES : "consented preferences"
    PROFILES ||--o{ DIGESTS : receives
    SESSIONS ||--o{ CONVERSATIONS : owns
    CONVERSATIONS ||--o{ TURNS : contains
    SESSIONS ||--o{ FEEDBACK : records
    JOBS ||--o{ FEEDBACK : receives
    SESSIONS ||--o| CHANNEL_IDENTITIES : identifies
    CHANNEL_IDENTITIES ||--o{ CHANNEL_CALLBACKS : owns
    CHANNEL_IDENTITIES ||--o{ CHANNEL_UPDATES : receives
    CHANNEL_UPDATES |o--o| TASKS : "Telegram task"
```

#### Browser session

Guest browsers receive an anonymous server-owned session. Registration promotes the guest’s data and issues a new browser credential. A signed `campusmatch` cookie is HttpOnly, SameSite=Lax, and valid for seven days. HTTPS hosting enables Secure cookies. Signed-in sessions resolve to one account owner and can be revoked independently. Passwords use salted scrypt. Changing a password revokes older browser credentials. The API checks writes against the configured origin. Command-line clients can send `X-CampusMatch: 1` when they omit `Origin`.

```mermaid
sequenceDiagram
    participant B as Browser
    participant W as Next.js
    participant A as API
    participant P as PostgreSQL
    B->>W: POST /v1/sessions
    W->>A: Forward request and origin
    A->>P: Reuse valid session or create owner
    A-->>B: 201 with cookie on new session
    B->>A: POST /v1/conversations via /v1 proxy
    A->>A: Verify cookie, origin and write limit
    A->>P: Create owned conversation at version 0
    A-->>B: 201 with ID and filter state
```

#### Conversation turn and retry

```mermaid
sequenceDiagram
    participant C as Client
    participant A as Conversation service
    participant P as PostgreSQL
    participant R as Agent and search
    C->>A: Message, client_request_id, expected_version
    A->>P: Read owned conversation and reserve lease
    alt Identical committed retry
        P-->>A: Stored response
        A-->>C: Replay response
    else New turn at matching version
        A->>R: Validate tool and apply eligible search or details
        R->>P: Read eligible jobs or current revision evidence
        R-->>A: Result and filter state
        A->>P: Recheck lease, version, and results, then commit
        A-->>C: Cards, warnings, filter state, and new version
    else Conflicting version, payload, or active lease
        A-->>C: 409
    end
```

#### Telegram webhook

```mermaid
sequenceDiagram
    participant T as Telegram
    participant A as FastAPI webhook
    participant P as PostgreSQL
    participant W as Worker
    T->>A: Update with webhook secret header
    A->>A: Check secret and private-chat rules
    A->>P: Insert unique update and task together
    A-->>T: 200 after queueing
    W->>P: Claim next task for chat
    W->>W: Check consent or owner-scoped callback
    W->>P: Run shared turn service and store reply
    W->>T: Send HTML-escaped reply
```

#### Data flow and business rules

- **Ingestion.** A complete employer snapshot upserts postings by source identity. Changed text creates a revision with evidence offsets and queues embedding work. Two consecutive misses in complete snapshots close a posting. Partial imports preserve existing jobs.
- **Eligibility.** SQL filters by corpus, source status, internship type, freshness, location, pay, skills, and graduation rules before ranking. Role or keyword search stays within the eligible set. Delhi NCR expands to supported nearby cities, and an India-remote search accepts explicitly worldwide-remote listings. Explicit graduation conflicts are excluded. A request for explicit eligibility requires affirmative evidence.
- **Ranking and evidence.** Keyword search uses PostgreSQL weighted full-text search. Optional exact cosine retrieval uses current-revision vectors. Hybrid combines branch ranks with reciprocal rank fusion and breaks ties by stable ID. The final response rechecks current revisions. When available, a thin-results response previews single-filter changes for the user to apply.
- **Ownership.** Saving preferences requires consent. Feedback belongs to the active owner, and hiding a job excludes it from that owner's searches. `DELETE /v1/me` deletes the owner's records and clears the browser cookie. Telegram starts with separate private-chat ownership and processes explicit consent before creating a profile.

#### Error handling and design decisions

| Behavior | Reason and trade-off |
| --- | --- |
| PostgreSQL is the deployment database and task queue | One transactional store coordinates revisions, turns, and task leases. SQLite keeps local setup simple and uses different text search and vector execution. |
| Lease plus version check | Inference runs outside the short write transaction. Concurrent updates can return 409, and an identical committed retry replays its response. |
| Eligibility before ranking | A good keyword or vector score cannot override requirements. Exact vector search favors reliable filtered recall at the cost of greater search work as the corpus grows. |
| Grounded fields and bounded provider calls | Provider tools emit typed changes and validated references. Employer text supplies evidence. Direct keyword search remains available during provider failure, and Telegram can fall back to it. |
| Durable Telegram delivery | The webhook acknowledges a stored update and the worker processes it later. Reserving a send before calling Telegram avoids duplicates, with a risk of a missing reply if delivery is ambiguous. |
| Explicit HTTP failures | Missing sessions return 401, cross-site writes or invalid webhook secrets return 403, and unowned resources return 404. A 409 signals a conflict, 429 a client/account rate limit, and 503 a dependency or migration failure. A successful empty search returns 200. |

See the [architecture notes](docs/architecture.md), [recorded PostgreSQL plan](docs/query-plan.md), and [engineering review guide](docs/HUMAN_REVIEW.md) for implementation details.

## Testing

After setup, start with the offline checks.

```bash
make lint
make test-fixture
make eval EVAL_ARGS='--database sqlite'
make demo EVAL_ARGS='--database sqlite'
```

With the Compose database running, use the PostgreSQL suite and browser smoke test.

```bash
make test
npm --prefix web exec -- playwright install chromium
make test-e2e
```

Set `TEST_DATABASE_URL` to use a different PostgreSQL test server. Tests and evaluations create isolated databases or schemas. Playwright defaults to `http://localhost:3000`. Use `PLAYWRIGHT_BASE_URL` for a different local origin or `CAMPUSMATCH_CHROMIUM` for an existing Chromium binary.

| Check | Scope |
| --- | --- |
| `make test-fixture` | pytest suite against SQLite and the web TypeScript check. |
| `make test` | Same suite round-tripped through PostgreSQL, including Telegram tests. |
| `make test-e2e` | Chat, filters, evidence, saved decisions, inbox, and recovery in Chromium against a running fixture app. |
| `make eval`, `make demo` | Deterministic fixture behavior and replay. Offline ranking also uses separately labeled synthetic judgments. Reports default to `.state/eval/`. |
| `make gate-p6` | Disposable PostgreSQL, idempotent seeds, lint, test, evaluation, demo, and browser checks. Optional live and human checks can report PENDING. |
| `make gate-telegram` | Deterministic backend, Telegram, and browser tests. A live test message is sent only when both Telegram smoke credentials are set. |
| `make coverage` | Listing and gold-intent coverage for the configured corpus. Line coverage has no configured runner or threshold. |

The release gates need the pinned pgvector image and the Python, npm, and Chromium dependencies in their local caches. To keep the Telegram gate offline even in a configured checkout, run `TELEGRAM_BOT_TOKEN= TELEGRAM_TEST_CHAT_ID= make gate-telegram`.

One recorded retrieval comparison used a frozen **live** corpus, a pinned local encoder, and 120 **human** relevance grades for 10 held-out intents. Recall is measured against the judged pool.

| Ranker | nDCG@5 | Pooled recall@10 | MRR |
| --- | ---: | ---: | ---: |
| Keyword | 0.277 | 0.207 | 0.533 |
| Vector | 0.749 | 0.760 | 1.000 |
| Hybrid | 0.755 | 0.871 | 1.000 |

See the [verification record](docs/verification.md), [ranking experiments](docs/experiments.md), and [judgment instructions](evals/gold/README.md) for provenance and repeatable evaluation commands.

## Deployment

| Environment | How it runs |
| --- | --- |
| Local development | SQLite portable launcher or Docker Compose with PostgreSQL and pgvector. |
| Hosted fixture demo | Vercel builds `web` with the Northflank API origin in `INTERNAL_API_URL`. Northflank runs the API and worker beside private PostgreSQL. |
| Single-host HTTPS | Compose and Caddy on a Linux host. The release includes schema migration, readiness, and backup or rollback steps. |

[GitHub Actions](.github/workflows/ci.yml) runs on pull requests and pushes to `main`. It starts PostgreSQL, runs the P1 gate, checks migrations and seed idempotence, runs lint and tests, compares deterministic ranking against the base commit, and replays the browser flow. It uploads evaluation and test artifacts.

For a hosted release, publish the intended revision, apply database migrations, verify API readiness, and deploy the web build with its upstream origin. Check a cookie-backed search through the public site before registering Telegram's webhook. Production requires HTTPS, `SECURE_COOKIE=true`, a unique session secret, and the exact public origin. See [free-tier deployment](docs/DEPLOY_FREE.md) and the [single-host release and rollback procedure](docs/RUNBOOK.md).

## API documentation

Open [Swagger UI](http://localhost:8000/docs) or the [OpenAPI JSON](http://localhost:8000/openapi.json) on the running local API. The Telegram webhook is registered only in webhook mode and is excluded from the schema.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/v1/health/live`, `/v1/health/ready` | Process liveness and database, migration, and pgvector readiness. |
| POST | `/v1/sessions` | Create or reuse a browser session. |
| POST | `/v1/conversations` | Start a conversation for the current owner. |
| GET | `/v1/conversations/{conversation_id}` | Restore current filters and committed turns. |
| POST | `/v1/conversations/{conversation_id}/turns` | Submit a versioned and idempotent chat turn. |
| GET | `/v1/conversations/{conversation_id}/traces/{trace_id}` | Read a redacted trace in scripted fixture mode. |
| POST | `/v1/search` | Search typed criteria with a limit and optional cursor. |
| GET | `/v1/jobs/{job_id}` | Read current job facts and employer evidence. |
| GET | `/v1/jobs/{job_id}/why-not?conversation_id=...` | Explain failed eligibility constraints for an owned conversation. |
| GET | `/v1/me/jobs` | List jobs with owner-scoped feedback. |
| PUT | `/v1/me/jobs/{job_id}/feedback` | Save, hide, or clear a decision. |
| PUT | `/v1/me/profile` | Save preferences with consent. |
| GET, PUT | `/v1/me/digest` | Read daily matches or change the in-app digest subscription. |
| PUT | `/v1/me/digest/email` | Opt into email alerts after a verified address and delivery provider are available. |
| POST | `/v1/account/register`, `/v1/account/login` | Register by email or sign in with an existing username or verified email. |
| POST | `/v1/account/email/verification`, `/v1/account/email/verify` | Request or consume a single-use email verification link. |
| POST | `/v1/account/password/forgot`, `/v1/account/password/reset` | Start or complete password recovery. |
| GET, DELETE | `/v1/account/sessions` | List active sessions or sign out other sessions. |
| GET | `/v1/me/export` | Download the current owner's account data as JSON. |
| DELETE | `/v1/me` | Delete the current owner's data and clear the cookie. |
| POST | `/v1/telegram/webhook` | Authenticate a Telegram update and enqueue it. |

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Readiness returns 503 | Check the database URL, connection, and pgvector. Run `make migrate` against the API's configured database. In Compose check `docker compose logs migrate`. |
| Port 3000, 8000, or 5432 is busy | Stop the process using the port or stop the other local CampusMatch stack. Both quickstarts use ports 3000 and 8000. |
| Search is empty after setup | Confirm `DATA_MODE=fixture`, run `make seed` for the database used by the API, and try the Delhi NCR example. The hosted dataset is fictional. |
| A write returns 403 | Set the exact browser origin in `PUBLIC_ORIGIN` or `PUBLIC_ORIGIN_ALIASES` and access the API through `/v1` on the web origin. For curl without `Origin`, send `X-CampusMatch: 1`. |
| A turn returns 409 | Read the current conversation version. Retry an interrupted identical submission with the same request ID. Use a new request ID for a changed payload and honor any `Retry-After` header. |
| Semantic search falls back to keywords | Check `EMBEDDING_MODE`, the local model cache, and pending embedding tasks. Prepare the encoder before running `make embed`. |
| Telegram stays silent | Confirm the API and worker share PostgreSQL and the webhook secret, check worker health and the allowlist, then open the bot's private chat, send `/start`, and tap Accept. See [Telegram troubleshooting and modes](docs/telegram.md). |

## Contributing

1. Read [AGENTS.md](AGENTS.md), the [spec](docs/SPEC.md), and the relevant [phase brief](docs/phases/).
2. Create a topic branch from `main` and make a focused change. Prefix phase commits with an imperative subject such as `P6: document the hosted release`.
3. Run `make lint`, the relevant tests, and the phase or channel gate for your change. Preserve existing test expectations and record the exact commands, outcomes, and data provenance.
4. Open a pull request into `main` with what changed and how to reproduce the check. Adil Bains handles merges. Keep credentials, local databases, and generated reports out of Git. Use typed request schemas and bound SQL parameters, and treat employer posting text as untrusted input.

## Known limitations

- The hosted site searches allowlisted live employer feeds with a scripted assistant; local fixture mode uses fictional postings. Live coverage for Delhi NCR and India-remote internships remains limited. [Sources and coverage workflow](docs/SOURCES.md)
- Email registration, verification, recovery, and email alerts use the Resend adapter but remain unavailable until server-side credentials and a verified sender are configured. The default runtime adapter intentionally sends no email; the fake provider is test-only. Existing username accounts and password changes remain available.
- The digest is available in-app under Alerts. Telegram access is currently limited to the hosted test allowlist. Users open employer links to apply.
- The five-student pilot, development relevance judgments, and independent grounding review remain pending. [Pilot and review materials](docs/pilot.md)

## License and maintainers

- License — [MIT](LICENSE).
- Maintainer — Adil Bains. [Email Adil](mailto:adilbains.work@gmail.com).

## Progress

- Live email enabled (2026-11-25): the human verified `campusmatch.adibains.me` in Resend. Public DNS shows `send.campusmatch.adibains.me` MX/TXT and `resend._domainkey.campusmatch.adibains.me` TXT. I set `RESEND_API_KEY` and `RESEND_FROM_EMAIL=CampusMatch <noreply@campusmatch.adibains.me>` on both Northflank services; the API redeployed at 17:15 UTC and `/v1/health/ready` now returns 200 with `email_available: true`. Resend accepted test sends to the owner address and to a non-owner address (HTTP 200, IDs returned). The production API container sent through `ResendEmailProvider` and printed `SENT_OK`, so egress and credentials work from Northflank. `POST /v1/account/register` returned 202 for a curl request and for a real Chromium signup at `/signup/`; the form showed the verification notice and each registration created one unverified account with a pending token. I deleted both test accounts and their tokens. Inbox arrival was not checked from this environment, and the send-only key cannot read message status. Production still runs `6fb53a6` at migration `0006`; the merged branch is not deployed. Needs human: confirm a real signup's verification email and link arrive. Next task: deploy `saas/stage-1-plan` only after a production backup and migrations `0007`-`0009`.
- Branch reconciliation (2026-11-25): merged `origin/main` (`6fb53a6`) into `saas/stage-1-plan`. The data-truth migrations now follow the email migration: `0007_source_truth`, `0008_source_created_at`, `0009_normalizer_health`; readiness requires `0009`. The redesign keeps the data-truth UI (employer board fields, employer description, posting dates, classification, revision-change detection, service diagnostics). `CAMPUSMATCH_CHROMIUM=/home/bains/.local/bin/chromium make gate-p6` exited 0: 131 PostgreSQL-backed tests, lint, TypeScript, static export, evaluation/demo, and 8 Chromium tests. Fixture browser tests clear `RESEND_API_KEY`/`RESEND_FROM_EMAIL` so no email network call is possible. Production remains on `6fb53a6` at revision `0006`; deploying this branch requires migrations `0007`–`0009`. Needs human: Resend domain verification and sender as recorded above. Next task: review and deploy the merged branch only after a production backup and migration plan.
- Live email repair (2026-11-25): production was at Alembic `0005`; I ran `python -m campusmatch.cli migrate` inside the Northflank `campusmatch-api` container. The database is now `0006` with `auth_accounts(account_id, username, email, email_verified_at, owner, password_hash)` and 0 accounts. The Northflank deployment of `6fb53a6` completed. `/v1/health/ready` returns 200 with `email_available: false`; `/v1/account/register` returns 503 instead of 422, and the live signup page disables email with an explanation. `origin/main` email tests passed 9/9 on SQLite with `FakeEmailProvider`; no Resend request was made. Live read-only state: 260 jobs, 1 profile, 11 sessions. Resend is not enabled: `adibains.me` has no Resend DKIM/SPF records, the key is send-only for owner `bains.studios15@gmail.com`, and the previous Gmail sender is invalid. Needs human: verify `adibains.me` in Resend, publish its DNS records at Namecheap, then set both `RESEND_API_KEY` and `RESEND_FROM_EMAIL=CampusMatch <noreply@adibains.me>` on both Northflank services; see `docs/RESEND_SETUP.md`. Next task: review the merged branch (`saas/stage-1-plan`) and plan a production backup before applying migrations `0007`–`0009`.
- Data truth fixes (2026-11-25): issues 1 and 2 are committed as `ecb30e7` and `6f97f69`; issue 8 is implemented in this `Fix:` deliverable. `CAMPUSMATCH_CHROMIUM=/usr/bin/chromium make gate-p6` exited 0 on this tree: 117 PostgreSQL-backed tests, web type-check, fixture/synthetic offline evaluation and demo (zero failures), static build, and six Chromium tests passed. `make lint`, `docker compose config --quiet`, `uv run --frozen pytest -q backend/tests/test_normalizer.py`, and `make reparse` against a temporary fixture database passed. A standalone `make test-e2e` without its fixture server failed with connection refused; `scripts/fixture-browser.sh` then passed all six browser tests. Data mode: fixture and synthetic; PostgreSQL gate used a disposable local pgvector 0.8.1/PostgreSQL 16 container. No live source request, model call, production migration, deployment, or live reparse was run. Gate PENDING inputs: live source settings, provider credentials/spending ceiling, student observations, human judgments, and grounding review. Needs human: approve any work beyond issues 1, 2, and 8, and set a shared build revision before deployment. Next task: stop before issues 3–7.
- Telegram revamp paused (2026-11-25): the revamp remains deferred while the shared data-truth fixes are completed. The separate audit made no Telegram changes, tests, gates, or network/API calls. Needs human: none for the approved data-truth scope. Next task: resume Telegram stage-1 audit after issue 8.
- SaaS redesign Stage 1 (2026-11-25): audit and four static mockups are recorded in [the plan](docs/saas-redesign-plan.md) and [mockups](docs/saas-mockups.html). Based on `origin/main` at `cb6f33b`; fixture examples only. No product code changed or tests edited; no network, provider, or model calls were made. `git switch -c saas/stage-1-plan origin/main` succeeded and the new branch was clean before these artifacts. An inline Playwright check using `/usr/bin/chromium` rendered and inspected the 1440×900 and 390×844 light/dark frames; all exact dimensions, text-theme colors, and internal overflow checks passed. `git diff --check` passed. No app tests or gates were run. Awaiting human approval before Stage 2. Needs human: approve the account-ID migration direction and provide an Elip reference if one should be studied. Email provider selection is pending before Stage 4. Next task: begin Stage 2 only after approval.
- Last passing gate: P6 (2026-11-25; `make gate-p6` exited 0 on the issue 8 worktree; human-only inputs remain pending).
- Separate data-truth track audit (2026-11-25): code-only review of issues 1–23; no tests, live API calls, source syncs, database migrations, or production rows were accessed. The proposal for issues 1, 2, and 8 was subsequently approved. Implementation status is recorded in the newer data-truth entry above.
- P6 gate invocation: `CAMPUSMATCH_CHROMIUM=/usr/bin/chromium make gate-p6` (2026-11-25, working tree; exit 0). Automated checks passed: 124 PostgreSQL-backed tests, lint, TypeScript, static export, seven Chromium tests, and fixture/synthetic evaluation plus replay with zero failures. Human-dependent checks printed `PENDING`; they are not passed.
- Current phase: SaaS redesign stages 1–5 implemented; product commit `85118dd` merged via #11 and the route assertion fix merged via #12. Resend is wired for the API and worker, including opt-in role digests. Deployment credentials remain unconfigured, so email is disabled.
- Commands run: `make lint` (pass); `source scripts/fixture-postgres.sh && make test` (124 passed plus TypeScript); `make build-static` (pass); `CAMPUSMATCH_CHROMIUM=/usr/bin/chromium make gate-p6` (exit 0); `git diff --check` (pass).
- Data/model mode: fixture data and scripted agent. Screenshots include explicitly synthetic long-title and mocked 401/429 states. Resend adapter tests use a mocked HTTPS connection; no provider, paid-model, or live-source network calls were made.
- Outstanding failures: none in the final local gate. The first GitHub CI run found that production static routing serves `/signin` without a trailing slash; the E2E assertion now accepts both forms, and follow-up CI passed. `PENDING`: configured live-source settings, native provider credentials and spending ceiling, five real student observations, human held-out report, and independent grounding review.
- Unverified: real-device behavior, a complete WCAG 2.2 AA audit, and actual browser zoom at 200%. Automated width checks cover 320–1440 CSS pixels and zoom-equivalent 720/512px viewports.
- Needs human / next task: add `RESEND_API_KEY` and verified `RESEND_FROM_EMAIL` to both Northflank API and worker secrets (not Vercel); check API readiness reports `email_available: true`; review Privacy and Terms before public release. The P6 gate also reports live-source settings, model credentials/spending ceiling, five student observations, held-out judgments, and independent grounding review as `PENDING`.

<details>
<summary>Historical progress records</summary>

- SaaS redesign Stage 1 (2026-11-25): audit and four static mockups are recorded in [the plan](docs/saas-redesign-plan.md) and [mockups](docs/saas-mockups.html). Based on `origin/main` at `cb6f33b`; fixture examples only. No product code changed or tests edited; no network, provider, or model calls were made. `git switch -c saas/stage-1-plan origin/main` succeeded and the new branch was clean before these artifacts. An inline Playwright check using `/usr/bin/chromium` rendered and inspected the 1440×900 and 390×844 light/dark frames; all exact dimensions, text-theme colors, and internal overflow checks passed. `git diff --check` passed. No app tests or gates were run. Awaiting human approval before Stage 2. Needs human: approve the account-ID migration direction and provide an Elip reference if one should be studied. Email provider selection is pending before Stage 4. Next task: begin Stage 2 only after approval.
- SaaS redesign Stage 2 (2026-11-25): blocked before implementation because the required Instrument Sans and Newsreader variable WOFF2 files and OFL licenses are absent from the repository and `web/node_modules`. No network request was made; no product files or tests changed in this stage. Data/model mode: none. Needs human: provide the exact font assets and licenses, or authorize a bounded public-asset fetch with the required network/spending configuration. Next task: implement the new token system and shared shell after the font dependency is available.
- Last passing gate: P6 (2026-11-25, commit `9289ebf`); not rerun for the SaaS planning stage.
- README rehearsal (2026-11-24): verified `make setup PORTABLE=1` and `make up PORTABLE=1` in a clean checkout with cached dependencies. Verified `make setup`, `make up`, and `make seed` with Compose. `make test-fixture` and `make test` each passed 101 backend tests, and `make test-e2e` passed four Chromium tests against each stack. SQLite evaluation and replay each reported zero failures.
- Hosted fixture deployment (2026-11-24, revision `a21b2a0`): Vercel Hobby and Northflank Developer Sandbox. PostgreSQL migration `0004`, pgvector 0.8.3, and idempotent seeding of nine fixtures were verified. Hosted web search, refinement, history, and secure cookies passed.
- Last recorded P6 automated gate passed on 2026-11-25 in commit `9289ebf`, using fixture data and scripted mode. Live-source sync, provider checks, student observations, held-out judgments and grounding review remain pending. The separate hosted Telegram search check is pending consent and a first search.
- Current phase: P6. The MIT license and web refresh are in place. Issues 1, 2, and 8 are implemented; work stops before issues 3–7. Five real student observations, held-out judgments, and grounding review remain pending. Next task: obtain human approval before continuing the data-truth track or deploying.
- CI baseline fix (2026-11-24): reproduced the `0004` migration failure with a shared PostgreSQL database. With separate databases, `make eval-baseline` and `make eval-ci` passed locally against the pre-merge revision using fixture and synthetic data.
- CI runtime (2026-11-24): after a hosted run timed out on the uv cache lock, the browser step now starts the API from the installed virtual environment and stops both test servers before cleanup. `actionlint` passed for the updated workflow.
- Account workspace and Telegram linking (2026-11-24): `make gate-telegram` passed 104 PostgreSQL-backed tests and five Chromium tests. Offline evaluation and replay reported zero failures. `PENDING: telegram token` for live delivery. The hosted rollout needs migration `0005` and a frontend redeploy.
- Account test credentials are generated at runtime. This resolves the static test password reported by GitGuardian in the original account commit.

### Live supply experiment

- Base revision `9046c06e1d2e1312075af7f69e87abd7e5e9aa67` from `main`. The baseline was prepared on `feature/live-supply-v3`. The [decision log](evals/live_supply/decision-log.md) records the [ten frozen searches](evals/live_supply/launch-searches.json), classifier protocol, and launch thresholds.
- Offline commands. `make test` passed 101 PostgreSQL-backed tests and the web checks. `make test-e2e` passed four tests using the installed Chromium executable. `make gate-p6` exited 0 with that executable and fixture data and agent mode. The initial clean run required the locally installed Ruff package, and the default Playwright browser build was missing. Logs are in `.state/live-supply-baseline/`.
- The [fixture benchmark](evals/live_supply/baseline.json) uses the recorded two-posting Greenhouse response and a disposable PostgreSQL database. Reproduce it with `bash -c 'source scripts/fixture-postgres.sh && PYTHONPATH=backend:. uv run --frozen python evals/live_supply/benchmark.py'`.
- The first approved Lever boards and review details are in the [source register](evals/live_supply/source-approvals.json). Broader coverage measurement, factual audits, and the P6 student observations and judgments remain pending.
- Live cutover (2026-11-25). The Northflank worker imported 56 Omni Design, 40 Hevo Data, and 25 Merkle Science postings from Lever. A public search through Vercel returned five live internships and zero fixture cards. The hosted API reported PostgreSQL and live data mode. The assistant stayed in fixture mode.
- Live supply expansion (2026-11-25). The Northflank worker imported 37 Drivetrain and 12 Fam postings. Public `POST /v1/search` with empty criteria and `limit=50` returned ten live internships and no next cursor. Bengaluru office or remote India filters returned five cards, four with engineering titles. The imported Drivetrain internships had no structured location in the response.
- Early-career expansion. Live web browse selects technical internships, graduate openings, and full-time roles requiring up to three years of experience. Use **Filters** to select India office, India remote, worldwide remote, or international visa and relocation support. Leave graduation year blank to browse across batches.
- Live-source rehearsal on disposable PostgreSQL imported all eight approved Lever boards. The expanded search returned 18 technical roles, including 12 India-office and six India-remote roles. It returned zero verified worldwide-remote or relocation matches. The Japan programme links are separate from the listing count. Production deployment and the 100-role target remain pending.
- Early-career verification. `make lint` passed. `make test` passed 106 tests with disposable PostgreSQL and TypeScript. `make test-fixture` passed 106 tests with SQLite and TypeScript. `bash scripts/fixture-browser.sh .state/early-career-browser` built the static frontend and ran `make test-e2e` with five passing Chromium tests. The browser run used fixture data and agent mode.
- Next task. Release the expanded search from the review branch and measure live coverage again. Human factual audits and pilot observations remain pending.

### Web redesign

- Web redesign Stage 2 (2026-11-25) introduced shared theme tokens and translucent surfaces. `make test` passed 104 PostgreSQL fixture tests and TypeScript checking. `make test-e2e` passed five Chromium tests. Stage 3 covers the search and chat layout.
- Web redesign Stages 3–5 added the sticky search toolbar, refreshed cards and workspace, short transitions, and fallback safeguards. Browser stress cases and device measurements were deferred at the user's request.
- Web redesign verification (2026-11-25): `make test-fixture` passed 104 backend tests and TypeScript checking, and `make lint`, `npm --prefix web run check`, and `npm --prefix web run build` passed. `npm --prefix web run test:e2e` passed all five Chromium tests with the installed Chromium executable against a disposable SQLite fixture database. PostgreSQL-backed `make test`, browser stress cases, and device measurements were not rerun.
- Web UI refresh (2026-11-25): `make gate-p6` first exited 2 because Playwright's pinned Chromium executable was absent. `CAMPUSMATCH_CHROMIUM=/usr/bin/chromium make gate-p6` passed on the final UI: 104 PostgreSQL tests, lint, TypeScript, static production build, five Chromium tests, and fixture/synthetic offline evaluation plus fixture replay (both zero failures). `git diff --check` passed; `git commit -m "P6: polish the CampusMatch web workbench"` created `9289ebf`. Live-source sync, provider checks, five student observations, held-out judgments and grounding review remain `PENDING`; UI verification used fixture data and scripted mode.

</details>
