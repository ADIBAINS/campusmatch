# CampusMatch

CampusMatch helps students in India find internships and early-career roles, and offers a separate browse mode for global remote jobs at every experience level. Browse employer listings, filter by graduation year, pay and location, and open a role to see the employer text behind those facts. Refine a search in chat, compare roles or save them for later.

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

Next.js frontend, FastAPI backend, PostgreSQL 16 with pgvector. The worker syncs approved Greenhouse, Lever and Ashby boards from configured allowlists or a reviewed source catalog. Search and in-app alerts can run without a model provider. OpenAI, email delivery and Telegram use separate server-side settings in [`.env.example`](.env.example).

[Deployment and rollback](docs/RUNBOOK.md) · [Search architecture](docs/architecture.md) · [Public source plan](docs/SOURCES.md) · [Telegram](docs/telegram.md) · [Email setup](docs/RESEND_SETUP.md)

## Maintenance

CampusMatch is a solo-maintained project by Adil Bains. Changes go directly to `main`. External contributions are closed.
