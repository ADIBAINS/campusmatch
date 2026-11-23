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
container=$(docker run --pull never -d --rm -p 127.0.0.1::5432 -e POSTGRES_PASSWORD "$image")
trap 'docker stop "$container" >/dev/null' EXIT
for attempt in {1..60}; do
    if docker exec "$container" pg_isready -h 127.0.0.1 -U postgres -q; then break; fi
    sleep 1
done
port=$(docker port "$container" 5432/tcp)
export DATABASE_URL="postgresql+psycopg://postgres@127.0.0.1:${port##*:}/postgres"
export TEST_DATABASE_URL="$DATABASE_URL" PGPASSWORD="$POSTGRES_PASSWORD"
export DATA_MODE=fixture AGENT_MODE=fixture EMBEDDING_MODE=off RANKER=keyword UV_OFFLINE=1
make migrate
counts() {
    PYTHONPATH=backend:. uv run --frozen python - <<'PY'
from sqlalchemy import func, select
from campusmatch.db.core import make_engine
from campusmatch.db.schema import metadata
from campusmatch.settings import Settings
with make_engine(Settings().database_url).connect() as connection:
    for name, table in sorted(metadata.tables.items()):
        print(name, connection.scalar(select(func.count()).select_from(table)))
PY
}
make seed
first=$(counts)
make seed
second=$(counts)
diff -u <(echo "$first") <(echo "$second")
echo "$second"
PYTHONPATH=backend:. uv run --frozen pytest backend/tests/test_m0.py backend/tests/test_m1.py backend/tests/test_p1.py
make explain OUTPUT=docs/query-plan.md
python3 - <<'PY'
import json
from pathlib import Path
cases = json.loads(Path("evals/cases/conversations.json").read_text())
print(f"PENDING for P3 chat gate: {len(cases)} behavior cases require the agent suite.")
PY
