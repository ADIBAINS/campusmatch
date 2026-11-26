#!/usr/bin/env bash
set -euo pipefail
source scripts/fixture-postgres.sh

make setup NPM_FLAGS="${VERIFY_NPM_FLAGS:---offline}"
make migrate

bash scripts/check-seed.sh
make lint
make test
make eval EVAL_ARGS="--output .state/verify/offline"
make demo EVAL_ARGS="--output .state/verify/demo"
bash scripts/fixture-browser.sh .state/verify
