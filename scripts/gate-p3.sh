#!/usr/bin/env bash
source scripts/fixture-postgres.sh

make migrate
make seed
make test
make eval EVAL_ARGS="--output .state/p3-gate"
bash scripts/fixture-browser.sh .state/p3-gate

if PYTHONPATH=backend:. uv run --frozen python -c \
    'from campusmatch.settings import Settings; s = Settings(); raise SystemExit(not (s.api_key and s.spend_ceiling))'; then
    make eval-live EVAL_ARGS="--turn-limit 4 --output .state/p3-live"
else
    echo "PENDING: provider key and explicit spending ceiling for live smoke test."
fi
rg -q '^\| Ranker \| nDCG@5 \| Recall@10 \|' README.md
rg -q '^\[Open the local demo\]\(http://localhost:8000/\)' README.md
