#!/usr/bin/env bash
set -euo pipefail
export DATA_MODE=fixture AGENT_MODE=fixture OPENAI_API_KEY= EMBEDDING_MODE=off RANKER=keyword NEXT_TELEMETRY_DISABLED=1
export PUBLIC_ORIGIN=http://localhost:${GATE_WEB_PORT:-3000}
export PLAYWRIGHT_BASE_URL="$PUBLIC_ORIGIN"
export INTERNAL_API_URL=http://127.0.0.1:${GATE_API_PORT:-8000}
mkdir -p .state
if [[ -z ${CAMPUSMATCH_CHROMIUM:-} ]] && command -v chromium >/dev/null; then
    export CAMPUSMATCH_CHROMIUM="$(command -v chromium)"
fi
npm --prefix web run build
PYTHONPATH=backend:. .venv/bin/uvicorn campusmatch.api.main:create_app --factory --host 127.0.0.1 --port "${GATE_API_PORT:-8000}" --no-access-log >.state/gate-api.log 2>&1 &
api=$!
web/node_modules/.bin/next start web -p "${GATE_WEB_PORT:-3000}" >.state/gate-web.log 2>&1 &
web=$!
trap 'kill "$web" "$api" 2>/dev/null || true; wait || true' EXIT
for _ in {1..60}; do
    kill -0 "$web" "$api" || { cat .state/gate-{api,web}.log; exit 1; }
    if curl -fsS "$PUBLIC_ORIGIN/v1/health/ready" >/dev/null 2>&1; then break; fi
    sleep 1
done
curl -fsS "$PUBLIC_ORIGIN/v1/health/ready"
make test-e2e
