#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export DATABASE_URL="${PORTABLE_DATABASE_URL:-sqlite:///.state/fixture.db}"
export DATA_MODE=fixture
export AGENT_MODE="${AGENT_MODE:-fixture}"
export PUBLIC_ORIGIN="${PUBLIC_ORIGIN:-http://localhost:3000}"
export PYTHONPATH=backend:.
export NEXT_TELEMETRY_DISABLED=1
uv run --frozen python -m campusmatch.cli migrate
uv run --frozen python -m campusmatch.cli seed
npm --prefix web run build
uv run --frozen uvicorn campusmatch.api.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log &
api_pid=$!
trap 'kill "$api_pid" 2>/dev/null || true' EXIT
for _ in {1..20}; do
    if curl --fail --silent --max-time 1 http://127.0.0.1:8000/v1/health/ready >/dev/null; then
        npm --prefix web run start -- --hostname 127.0.0.1
        exit $?
    fi
    if ! kill -0 "$api_pid" 2>/dev/null; then
        echo "CampusMatch API exited before readiness." >&2
        exit 1
    fi
    sleep 1
done
echo "CampusMatch API did not become ready on port 8000." >&2
exit 1
