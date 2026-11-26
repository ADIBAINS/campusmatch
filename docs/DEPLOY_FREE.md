# CampusMatch deployment on free plans

CampusMatch uses two Northflank Sandbox services and a private PostgreSQL add-on. A separate Vercel Hobby project hosts the Next.js site. The hosted site uses live listings, the scripted agent, and keyword search. Telegram uses the live Bot API. Keep the deployment within the providers’ free quotas. [Northflank Sandbox](https://northflank.com/pricing) · [Vercel Hobby](https://vercel.com/docs/plans/hobby)

## Northflank

Connect the CampusMatch GitHub repository to a Sandbox project. Give the integration access to this repository. Create a private PostgreSQL 16 add-on in the project. Link its `POSTGRES_URI` to the services and the migration job as `DATABASE_URL`. PostgreSQL provides the task queue for the Telegram worker. The migration enables `pgvector`. [Northflank PostgreSQL](https://northflank.com/docs/v1/application/databases-and-persistence/deploy-databases-on-northflank/deploy-postgresql-on-northflank)

Set the source branch to `main` for both services. Use the Dockerfile and build context at the repository root.

- **API** uses the Dockerfile’s default command. Expose port `8000` over public HTTPS and set its readiness check to `/v1/health/ready`.
- **Telegram worker** uses `python -m campusmatch.cli worker` as its command override. It needs outbound access to Telegram and an internal database connection. Leave its ports unpublished.

Use the same source revision and the smallest deployment sizes supported by Sandbox. Configure `DATA_MODE=live`, `AGENT_MODE=fixture`, `EMBEDDING_MODE=off`, `RANKER=keyword`, `SECURE_COOKIE=true`, and `DEMO_TRACE=false` at runtime. Set `PUBLIC_ORIGIN` to the Vercel production origin, with no trailing slash. Add any production custom domain to `PUBLIC_ORIGIN_ALIASES`, for example `https://campusmatch.adibains.me`. Separate multiple exact HTTPS origins with commas. Browser session cookies are scoped to the domain that issued them. Create a random `SESSION_SECRET` of at least 32 characters. Keep credentials in the service’s secret settings.

Before opening the site, run the following in a one-off job that uses the backend image and shared database settings.

```bash
python -m campusmatch.cli migrate
```

For the account update, apply migration `0005` using the new backend revision before activating that revision on either service. This adds the account and linking tables alongside existing data. Coordinate the migration and Northflank rollout because readiness checks expect the schema version shipped with the API. Redeploy the Vercel frontend after the new API reports ready.

Set `LEVER_BOARDS=omnidesigntech,hevodata,merklescience,drivetrain,fampay,safe,zimperium,acceldata`, `CAMPUSMATCH_PUBLIC_SOURCE_NETWORK=1`, and `CAMPUSMATCH_PUBLIC_SOURCE_MAX_USD=0` on the worker. It checks the allowlisted boards and refreshes each board six hours after its last successful snapshot by default. Set the allowlist during the release. After the worker deploys, a successful refresh creates updated revisions when normalized facts change. The worker checks for due boards every 15 minutes. Change the interval with `SOURCE_REFRESH_HOURS`. For immediate refresh, run `make sync PROVIDER=lever BOARD=<board>` from the matching revision in an authorized production job. Verify completed imports and compare the public counts for each new work opportunity filter. The [source register](../evals/live_supply/source-approvals.json) records the approved boards.

Confirm that the API’s `/v1/health/ready` returns 200 and says `database=postgresql`, `data_mode=live` and `agent_mode=fixture`. For a separate fixture deployment, set `DATA_MODE=fixture` on both services and run `python -m campusmatch.cli seed` after migrations.

## Vercel

Import the same private GitHub repository into a personal Hobby account. Choose the Next.js framework and set Root Directory to `web`. Set `INTERNAL_API_URL` to the Northflank API’s HTTPS origin. Next.js forwards the browser’s `/v1` requests through the website’s origin. Configure the Northflank API’s `PUBLIC_ORIGIN` with the Vercel production URL before checking cookie-based chat. [Vercel monorepos](https://vercel.com/docs/monorepos)

Verify the website’s `/v1/health/ready` path and complete a search, a refinement and a page refresh in the browser.

## Telegram

Set `TELEGRAM_MODE=webhook` on both Northflank services. Give the API and worker the same random `TELEGRAM_WEBHOOK_SECRET`. Keep `TELEGRAM_BOT_TOKEN` in the worker’s runtime secrets and your local Git-ignored `.env` for webhook registration. Set `TELEGRAM_ALLOWED_USER_IDS` to your test chat ID on both services while validating the rollout.

With the same webhook secret in your local environment, register Telegram after the API and worker are running.

```bash
make bot-webhook URL=https://your-api-host/v1/telegram/webhook
```

In the private bot chat, send `/start`, tap Accept, then send a search. Verify the result buttons and open one posting’s evidence. [Telegram channel guide](telegram.md)
