#!/usr/bin/env bash
source scripts/fixture-postgres.sh

make setup NPM_FLAGS="${P6_NPM_FLAGS:---offline}"
make migrate

snapshot_counts() {
    PYTHONPATH=backend:. uv run --frozen python - <<'PY'
from sqlalchemy import func, select
from campusmatch.db.core import make_engine
from campusmatch.db.schema import metadata
from campusmatch.settings import Settings

with make_engine(Settings().database_url).connect() as connection:
    for name, table in sorted(metadata.tables.items()):
        print(name, connection.scalar(select(func.count()).select_from(table)))
PY
}
make seed
first=$(snapshot_counts)
make seed
second=$(snapshot_counts)
diff -u <(printf '%s\n' "$first") <(printf '%s\n' "$second")
printf '%s\n' "$second"
make lint
make test
make eval EVAL_ARGS="--output .state/p6-gate/offline"
make demo EVAL_ARGS="--output .state/p6-gate/demo"
bash scripts/fixture-browser.sh .state/p6-gate

if [[ -n ${P6_LIVE_BOARD:-} && ${CAMPUSMATCH_PUBLIC_SOURCE_NETWORK:-} == 1 && ${CAMPUSMATCH_PUBLIC_SOURCE_MAX_USD:-} == 0 ]]; then
    DATA_MODE=live make sync BOARD="$P6_LIVE_BOARD" PROVIDER="${P6_LIVE_PROVIDER:-greenhouse}"
else
    echo "PENDING: configured public source settings for an independent live sync."
fi

if PYTHONPATH=backend:. uv run --frozen python -c \
    'from campusmatch.settings import Settings; s = Settings(); raise SystemExit(not (s.api_key and s.spend_ceiling))'; then
    make eval-live EVAL_ARGS="--turn-limit 4 --output .state/p6-gate/live-model"
else
    echo "PENDING: native provider credentials and spending ceiling."
fi

make pilot-report
if [[ -n ${P6_HUMAN_REPORT:-} ]]; then
    PYTHONPATH=backend:. uv run --frozen python - "$P6_HUMAN_REPORT" <<'PY'
import json
from pathlib import Path
import sys

report = json.loads(Path(sys.argv[1]).read_text())
assert report["judgment_mode"] == "human" and report["encoder_mode"] == "real-local"
assert not report["failures"]
assert all(report["ranking"]["heldout"][ranker]["heldout_scored"] == 10
           for ranker in ("keyword", "vector", "hybrid"))
print("Found human-judged real-encoder results for all ten live held-out intents.")
for pending in report.get("pending", []):
    print(pending)
PY
else
    echo "PENDING: provide the existing human held-out report via P6_HUMAN_REPORT."
fi

if [[ -n ${P6_GROUNDING_REPORT:-} ]]; then
    PYTHONPATH=backend:. uv run --frozen python - "$P6_GROUNDING_REPORT" <<'PY'
import json
from pathlib import Path
import sys

report = json.loads(Path(sys.argv[1]).read_text())
tally = report["human_grounding"]["tally"]
assert tally["supported"] > 0
assert not (tally["unsupported"] or tally["contradicted"] or report["failures"])
print(f"Verified {tally['supported']} human grounding decisions.")
PY
else
    echo "PENDING: independent human grounding review."
fi
