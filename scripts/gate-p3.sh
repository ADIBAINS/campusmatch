#!/usr/bin/env bash
source scripts/fixture-postgres.sh

make migrate
make seed
make test
make eval EVAL_ARGS="--output .state/p3-gate"
make build-static

mkdir -p .state/p3-gate
port=$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
export PUBLIC_ORIGIN="http://127.0.0.1:$port" PLAYWRIGHT_BASE_URL="http://127.0.0.1:$port"
PYTHONPATH=backend:. uv run --frozen uvicorn campusmatch.api.main:create_app \
    --factory --host 127.0.0.1 --port "$port" --no-access-log > .state/p3-gate/api.log 2>&1 &
api_pid=$!
trap 'kill "$api_pid" 2>/dev/null || true; wait "$api_pid" 2>/dev/null || true; docker stop "$container" >/dev/null' EXIT
for _ in {1..30}; do
    if curl --silent --fail --max-time 1 "$PUBLIC_ORIGIN/v1/health/ready" >/dev/null; then
        break
    fi
    if ! kill -0 "$api_pid" 2>/dev/null; then
        cat .state/p3-gate/api.log
        exit 1
    fi
    sleep 1
done
curl --silent --fail --max-time 1 "$PUBLIC_ORIGIN/v1/health/ready"
printf '\n'
CAMPUSMATCH_RECORD_DEMO=1 make test-e2e
demo_video=$(rg --files --no-ignore web/test-results -g 'video.webm' | awk '/chat-evidence-refresh/ {print; exit}')
test -s "$demo_video"
cp "$demo_video" .state/p3-gate/chat-demo.webm

if PYTHONPATH=backend:. uv run --frozen python -c \
    'from campusmatch.settings import Settings; s = Settings(); raise SystemExit(not (s.api_key and s.spend_ceiling))'; then
    make eval-live EVAL_ARGS="--turn-limit 4 --output .state/p3-live"
else
    echo "PENDING: provider key and explicit spending ceiling for live smoke test."
fi
rg -q '^\| Ranker \| nDCG@5 \| Recall@10 \|' README.md
rg -q '^\[Open the local demo\]\(http://localhost:8000/\)' README.md
