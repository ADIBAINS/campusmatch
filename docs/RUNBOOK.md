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
