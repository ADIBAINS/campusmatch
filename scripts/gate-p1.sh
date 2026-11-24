#!/usr/bin/env bash
source scripts/fixture-postgres.sh
make migrate
counts() {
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
first=$(counts)
make seed
second=$(counts)
diff -u <(echo "$first") <(echo "$second")
echo "$second"
PYTHONPATH=backend:. uv run --frozen pytest backend/tests/test_m0.py backend/tests/test_m1.py backend/tests/test_p1.py
make explain OUTPUT=docs/query-plan.md
python3 - <<'PY'
import json
from pathlib import Path
cases = json.loads(Path("evals/corpora/conversations.json").read_text())
print(f"PENDING for P3 chat gate: {len(cases)} behavior cases require the agent suite.")
PY
