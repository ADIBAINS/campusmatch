# CampusMatch

Tech job search and employer-board ingestion. The Next.js and TypeScript app lives in `web/`. The FastAPI service in `backend/` serves `/v1`, and a background worker refreshes listings and processes digests. Alembic manages the database schema. SQLite supports local fixtures. Live data requires PostgreSQL with pgvector. The Docker stack uses PostgreSQL 16.

## Local setup

Requires Python 3.12, `uv`, Node.js 22 or later, npm, Make, Bash, and `curl`.

<a id="start-the-fixture-demo"></a>

```sh
make setup PORTABLE=1
make up PORTABLE=1
```

Open <http://localhost:3000>. The command runs in the foreground and starts the API on port `8000`. It migrates and seeds `.state/fixture.db` with fictional postings and defaults to the scripted assistant. The default fixture configuration needs no API credentials. Setup installs dependencies from `uv.lock` and `web/package-lock.json` and creates `.env` from `.env.example` if needed.

For the PostgreSQL-backed fixture stack, install Docker with Compose and run the following from a fresh checkout with the default fixture settings.

```sh
test -f .env || install -m 600 .env.example .env
make up
docker compose exec api python -m campusmatch.cli seed
```

Compose builds the images, applies migrations, and starts the API, worker, and web app. Use `make down` to stop the stack. PostgreSQL data persists in the `postgres` volume.

## Configuration

See [`.env.example`](.env.example) for the backend settings. Store credentials in the server environment.

| Setting | Purpose |
| --- | --- |
| `DATABASE_URL` | Backend database connection URL. Compose uses `CONTAINER_DATABASE_URL` for its containers. |
| `DATA_MODE` | `fixture` uses fictional listings. `live` uses employer data. |
| `CAMPUSMATCH_PUBLIC_SOURCE_NETWORK`, `CAMPUSMATCH_PUBLIC_SOURCE_MAX_USD` | Set to `1` and `0` respectively to enable public employer-board sync in live mode. The bundled catalog covers Greenhouse, Lever Global, Lever EU, and Ashby. |
| `AGENT_MODE` | `fixture` uses a scripted assistant. `openai` requires a provider key, a positive `SPEND_CEILING_USD` per process, and configured token rates for custom models. Keyword search runs independently of the provider. |
| `PUBLIC_ORIGIN`, `SESSION_SECRET`, `SECURE_COOKIE` | Set the exact browser origin, a unique secret of at least 32 characters, and `SECURE_COOKIE=true` for HTTPS deployments. |
| `INTERNAL_API_URL` | API origin used by the Next.js `/v1` rewrite at build time. The local default is `http://127.0.0.1:8000`. |

## Verification

```sh
make lint
make test-fixture
```

`make test-fixture` runs the backend suite in fixture mode with SQLite and checks TypeScript. For the full local gate, cache the Docker image and install Playwright Chromium first.

```sh
docker pull pgvector/pgvector:0.8.1-pg16-bookworm
npm --prefix web exec -- playwright install chromium
make verify
```

The full gate uses a disposable PostgreSQL database, checks migrations and repeatable seeding, runs the backend tests and offline fixture evaluations, and replays browser tests against a static build. It uses the local npm cache by default. Set `VERIFY_NPM_FLAGS=` to allow npm to fetch missing packages, or `CAMPUSMATCH_CHROMIUM` to select an installed Chromium executable.

## Operations

Apply migrations before rolling out a matching API and worker. Use `/v1/health/live` for process liveness and `/v1/health/ready` to check database and schema readiness.

- [API and search architecture](docs/architecture.md)
- [Deployment, backup, and rollback](docs/RUNBOOK.md)
- [Employer-board configuration](docs/SOURCES.md)
- [Email configuration](docs/RESEND_SETUP.md)
- [Telegram configuration](docs/telegram.md)

## Repository layout

| Directory | Contents |
| --- | --- |
| [`web/`](web/) | Next.js app and Playwright browser tests |
| [`backend/`](backend/) | FastAPI, employer ingestion, search, workers, database migrations, and Python tests |
| [`evals/`](evals/) | Evaluation runners, fixtures, and benchmark data |
| [`deploy/`](deploy/) | Compose overrides and Caddy configuration |
| [`scripts/`](scripts/) | Local setup and verification scripts |
| [`docs/`](docs/) | Architecture, operations, and evaluation notes |
