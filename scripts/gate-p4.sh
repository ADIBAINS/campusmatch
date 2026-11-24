#!/usr/bin/env bash
source scripts/fixture-postgres.sh

make migrate
make test
make verification-report
if [[ -n ${P4_LIVE_BOARD:-} && ${CAMPUSMATCH_PUBLIC_SOURCE_NETWORK:-} == 1 && ${CAMPUSMATCH_PUBLIC_SOURCE_MAX_USD:-} == 0 ]]; then
    DATA_MODE=live make sync BOARD="$P4_LIVE_BOARD" PROVIDER="${P4_LIVE_PROVIDER:-greenhouse}"
else
    echo "PENDING: configured board and network settings for live sync."
fi
