#!/usr/bin/env bash
source scripts/fixture-postgres.sh

make migrate
make lint
make test
make eval-baseline
make eval-ci
make test PYTEST_ARGS="backend/tests/test_m5.py backend/tests/test_p5.py -k 'outage or unavailable or timeout or readiness or missing_encoder or failed_source'"
OPENBLAS_NUM_THREADS=1 make benchmark BENCHMARK_ARGS="--engine pgvector --sizes 1000 --queries 3 --output .state/p5-gate"
