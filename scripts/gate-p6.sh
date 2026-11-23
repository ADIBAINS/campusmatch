#!/usr/bin/env bash
set -euo pipefail
make setup
make migrate
make seed
make seed
make test
make eval EVAL_ARGS='--output .state/p6-eval'
make demo EVAL_ARGS='--output .state/p6-demo'
bash scripts/browser-gate.sh
make pilot
if [[ -n ${JUDGMENTS:-} ]]; then
    PYTHONPATH=backend:. uv run --frozen python -m evals.run offline --gold --judgments "$JUDGMENTS" --output .state/p6-judged
else
    echo 'PENDING: held-out human relevance and grounding judgments'
fi
echo 'PENDING: paid live-provider verification and public hosting credentials'
