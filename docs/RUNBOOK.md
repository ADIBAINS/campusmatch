# Deployment and operations

## Single-host HTTPS release

Use an owner-operated Linux host with Docker Compose, DNS pointing to the host and inbound ports 80 and 443. Keep PostgreSQL and the API bound to the host loopback for operator access. The browser uses Caddy on the public HTTPS origin.

Set `CAMPUSMATCH_DOMAIN`, `PUBLIC_ORIGIN=https://your-domain`, `SECURE_COOKIE=true`, `DEMO_TRACE=false` and a unique `SESSION_SECRET` in the host’s `.env`. Set a unique `POSTGRES_PASSWORD` and use its URL-encoded value in both database URLs. Record a release tag in `CAMPUSMATCH_TAG`. Choose fixture or live data explicitly. Keep `AGENT_MODE=fixture` for a credential-free release.

```bash
docker compose -f compose.yaml -f deploy/compose.https.yaml up -d --wait db
docker compose -f compose.yaml -f deploy/compose.https.yaml build
docker compose -f compose.yaml -f deploy/compose.https.yaml run --rm --no-deps migrate
# Fixture releases only
docker compose -f compose.yaml -f deploy/compose.https.yaml run --rm --no-deps api python -m campusmatch.cli seed
docker compose -f compose.yaml -f deploy/compose.https.yaml up -d --wait
```

Check `/v1/health/live`, `/v1/health/ready` and one query through the public origin. Finish the browser replay in fixture mode before exposing the host. The backend image is shared between API and worker. The default images use keyword search. For local inference on a host, install the optional model stack and mount a shared model cache in both services using a host-specific image override. `make fetch-model` is for the local environment and does not populate container images.

## Database backup and restore

Create a separate staging database for a restoration test.

```bash
docker compose exec -T db pg_dump -U campusmatch -d campusmatch -Fc > campusmatch.dump
docker compose exec -T db createdb -U campusmatch campusmatch_restore
docker compose exec -T db pg_restore -U campusmatch -d campusmatch_restore --no-owner --exit-on-error < campusmatch.dump
```

Check migration version, source counts and one known evidence span in the restored database. Point a staging instance at it and verify readiness. The dump contains session and conversation data and belongs in private backup storage. Switch production to the verified restore only during an approved maintenance window.

## Failed imports and task recovery

Inspect the worker JSON logs and `sync_runs` by board and trace ID. Failed and partial snapshots do not advance missed-posting counters or the completion timestamp. Confirm the token is in `GREENHOUSE_BOARDS` or `LEVER_BOARDS` and set `DATA_MODE=live`, `CAMPUSMATCH_PUBLIC_SOURCE_NETWORK=1` and `CAMPUSMATCH_PUBLIC_SOURCE_MAX_USD=0`. Run `make sync BOARD=your_board` for Greenhouse or pass `PROVIDER=lever`. Check the aggregate counts and last-verified age. To disable a board, set its `sources.enabled` flag to false through the operator database connection. Historical cards remain available as unverified.

Check `tasks.state`, attempts and lease expiry for stalled embedding work. After fixing the encoder or cache, run `make replay JOB=gh:your_board:123 REASON='model cache repaired'`. Only quarantined tasks are requeued. A worker that dies after a claim leaves a lease that becomes reclaimable. Nightly imports use the UTC calendar day and poll every 15 minutes. An interrupted run is recorded as abandoned at the next attempt.

## Model or dependency outage

Check provider status and the per-turn timeout, then use a trace ID to find the redacted event. If the provider fails, keep the existing chat state and retry with the same client ID. Direct search remains available with a healthy database. Temporary absence of embeddings falls back to keyword retrieval with a visible warning. If readiness is 503, confirm database reachability, the migration version and the vector extension.

## Rollback

Record the prior image tags and database backup before migration. Repoint services to the prior tags and restart without a rebuild when the schema is compatible. For a breaking migration, rehearse restoration to a fresh database from the pre-release dump and switch connection URLs in a maintenance window. Verify readiness, a direct search and an owned conversation after rollback.

## Rehearse a release locally

```bash
CAMPUSMATCH_PUBLIC_BUILD_NETWORK=1 CAMPUSMATCH_PUBLIC_BUILD_MAX_USD=0 bash scripts/rehearse-release.sh
```

The rehearsal uses a separate Compose project, a loopback-only HTTPS port, a local Caddy CA and generated credentials. It builds the release images, migrates and loads fixtures, then checks readiness, cookie attributes, cross-origin write rejection, direct search and a backup restored into a separate database. Its result is written to `.state/p5-rehearsal`.

## Observed failure behavior

- Provider timeout after tool execution returns a retryable 503. The conversation retains its prior committed version and direct keyword search remains available.
- Missing local encoder returns keyword matches and an explanation that semantic search is unavailable.
- A source timeout on a later page preserves the previous complete snapshot. Direct search remains available.
- A database connection failure leaves process liveness at 200, reports readiness 503, and returns a retryable search 503 with a trace ID for the redacted logs. This deployment uses a single primary.

## Account and email readiness

Migration `0006` adds stable account IDs, optional verified email, hashed one-time tokens, and email-digest state. The API readiness check requires Alembic revision `0006`; migrate before deploying the matching API and static web build. Verify both `/v1/health/ready` and its `email_available` field after rollout. On `saas/stage-1-plan`, migrations `0007_source_truth`, `0008_source_created_at`, and `0009_normalizer_health` follow `0006`, so readiness requires `0009` there. Production still runs `6fb53a6` at `0006` until that branch is deployed.

Resend is the selected provider. `create_app` and the digest worker use `ResendEmailProvider` only when both `RESEND_API_KEY` and `RESEND_FROM_EMAIL` are set; otherwise they use `UnavailableEmailProvider`. The `.env.example` values are blank. On the hosted deployment, set both values in the Northflank API and worker service environments; Vercel hosts only the web frontend and must not receive the API key. Keep the key and sender configuration in server-side secret storage, never in the browser build or logs. The adapter sends through [Resend's HTTPS email endpoint](https://resend.com/docs/api-reference/emails/send-email) with the documented [idempotency header](https://resend.com/docs/dashboard/emails/idempotency-keys) and a bounded request timeout; it does not log the provider response body. Opt-in digests contain only current open matching role titles, employers, CampusMatch detail links, and an unsubscribe link; listing text is HTML-escaped. The offline fake exists for tests only. Tests and fixture verification use fake or mocked providers and make no Resend request.

The web form disables email registration and recovery when readiness reports `email_available: false`, and API requests fail explicitly with 503. Production now has both values set for the verified sender `CampusMatch <noreply@campusmatch.adibains.me>` and readiness reports `email_available: true`. Keep provider account spending controls explicit; this repository does not estimate or enforce Resend billing.

Once a provider is approved and configured, validate the account lifecycle in a private staging environment:

1. Set the exact HTTPS `PUBLIC_ORIGIN`, a unique `SESSION_SECRET` of at least 32 characters, and `SECURE_COOKIE=true`. Set `NEXT_PUBLIC_SITE_URL` to the canonical public URL at web build time. Configure `TRUSTED_PROXIES` only with the reverse-proxy IPs or CIDR ranges that actually connect to the API.
2. Confirm readiness reports `email_available: true`. Register with a new test address, verify the single-use link, sign out and sign in again, then request a password reset and verify all prior browser sessions are revoked.
3. Enable an email digest only after verifying the account address and opting in under Alerts. Run the digest worker twice for the same delivery window and confirm it does not duplicate sends. Follow the generated unsubscribe link and confirm delivery is disabled.
4. Confirm requests and logs do not expose passwords, session credentials, verification links, reset links, or email contents. Delete the staging account and verify its owner-scoped data is removed.
5. Review `/privacy/` and `/terms/` with the owner before public release; both pages are drafts marked “Needs human review.”

The in-app digest does not require email delivery. Keep it separate from email opt-in, which defaults off. Account export is available from Settings; account deletion remains `DELETE /v1/me` and must not be removed.
