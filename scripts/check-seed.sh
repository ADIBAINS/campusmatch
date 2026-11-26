#!/usr/bin/env bash
set -euo pipefail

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
