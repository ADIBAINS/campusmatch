#!/usr/bin/env bash
set -euo pipefail

make build-static

output="${1:?Provide a browser artifact directory}"
mkdir -p "$output"
port=$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
export PUBLIC_ORIGIN="http://127.0.0.1:$port" PLAYWRIGHT_BASE_URL="http://127.0.0.1:$port"
export RESEND_API_KEY="" RESEND_FROM_EMAIL=""
PYTHONPATH=backend:. uv run --frozen uvicorn campusmatch.api.main:create_app \
    --factory --host 127.0.0.1 --port "$port" --no-access-log > "$output/api.log" 2>&1 &
api_pid=$!
trap 'kill "$api_pid" 2>/dev/null || true; wait "$api_pid" 2>/dev/null || true' EXIT
for _ in {1..30}; do
    if curl --silent --fail --max-time 1 "$PUBLIC_ORIGIN/v1/health/ready" >/dev/null; then
        break
    fi
    if ! kill -0 "$api_pid" 2>/dev/null; then
        cat "$output/api.log"
        exit 1
    fi
    sleep 1
done
curl --silent --fail --max-time 1 "$PUBLIC_ORIGIN/v1/health/ready"
printf '\n'
make test-e2e
