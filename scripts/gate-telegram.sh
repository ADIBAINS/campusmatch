#!/usr/bin/env bash
source scripts/fixture-postgres.sh

# The deterministic suite and browser run never use the live channel transport.
export TELEGRAM_MODE=fake
make setup NPM_FLAGS=--offline
make migrate
make seed
make lint
make test
make eval EVAL_ARGS='--output .state/telegram-gate/eval'
make demo EVAL_ARGS='--output .state/telegram-gate/demo'
bash scripts/fixture-browser.sh .state/telegram-gate
PYTHONPATH=backend:. uv run --frozen python -m campusmatch.channels.cli smoke
