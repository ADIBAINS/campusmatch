#!/usr/bin/env bash
# Use a disposable server and random loopback port, independent of the user's DB.
set -euo pipefail
image=pgvector/pgvector:0.8.1-pg16-bookworm
if ! docker image inspect "$image" >/dev/null; then
    echo "PENDING: cache $image in the local Docker daemon for the PostgreSQL gate." >&2
    exit 1
fi
export POSTGRES_PASSWORD
POSTGRES_PASSWORD=$(python3 -c 'import secrets; print(secrets.token_hex(24))')
container=$(docker run --pull never -d --rm --tmpfs /var/lib/postgresql/data:rw,size=1200m -p 127.0.0.1::5432 -e POSTGRES_PASSWORD "$image")
trap 'docker stop "$container" >/dev/null' EXIT
for attempt in {1..60}; do
    if docker exec "$container" pg_isready -h 127.0.0.1 -U postgres -q; then break; fi
    sleep 1
done
port=$(docker port "$container" 5432/tcp)
export DATABASE_URL="postgresql+psycopg://postgres@127.0.0.1:${port##*:}/postgres"
export TEST_DATABASE_URL="$DATABASE_URL" PGPASSWORD="$POSTGRES_PASSWORD"
export DATA_MODE=fixture AGENT_MODE=fixture EMBEDDING_MODE=off RANKER=keyword
export OPENAI_API_KEY= PROVIDER_API_KEY= SPEND_CEILING_USD=0
"$@"
