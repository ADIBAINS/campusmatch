# CampusMatch

CampusMatch is a global tech job board with remote, hybrid and on-site roles across experience levels. Use the remote filters to find where employers hire. Students can still filter by career stage and graduation year. Open a listing for the employer’s wording and application link.

[Open CampusMatch](https://campusmatch-mu.vercel.app)

## Run locally

Requires Python 3.12, [uv](https://docs.astral.sh/uv/), Node.js 22+, npm and Make.

<a id="start-the-fixture-demo"></a>

```sh
make setup PORTABLE=1
make up PORTABLE=1
```

Open [localhost:3000](http://localhost:3000). The local demo uses fictional listings, SQLite and a scripted assistant. It needs no API keys. Run setup once to download locked dependencies.

## Check changes

```sh
make lint
make test-fixture
```

For the full local check, install Docker, cache the PostgreSQL/pgvector image and install Playwright Chromium with `npm --prefix web exec -- playwright install chromium`. Then run `make verify`. An existing Chromium installation can be selected with `CAMPUSMATCH_CHROMIUM`.

## Production

Next.js frontend, FastAPI backend, PostgreSQL 16 with pgvector. The worker syncs the bundled Greenhouse, Lever Global, Lever EU and Ashby employer boards. Search and in-app alerts can run without a model provider. OpenAI, email delivery and Telegram use separate server-side settings in [`.env.example`](.env.example).

[Deployment and rollback](docs/RUNBOOK.md) · [Search architecture](docs/architecture.md) · [Public source plan](docs/SOURCES.md) · [Telegram](docs/telegram.md) · [Email setup](docs/RESEND_SETUP.md)

## Maintenance

CampusMatch is a solo-maintained project by Adil Bains. Changes go directly to `main`. External contributions are closed.
