#!/usr/bin/env bash
source scripts/fixture-postgres.sh

PYTHONPATH=backend:. uv run --frozen pytest \
    backend/tests/test_m3.py backend/tests/test_p2.py
make eval EVAL_ARGS="--p2 --output .state/p2-gate"
