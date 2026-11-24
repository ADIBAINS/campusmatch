"""Replay the recorded feed against a disposable, freshly migrated PostgreSQL database."""

from dataclasses import replace
import hashlib
import json
from pathlib import Path
from time import perf_counter

import httpx2
from sqlalchemy import event, func, select

from campusmatch.cli import migrate
from campusmatch.db.core import epoch, make_engine
from campusmatch.db.schema import revisions
from campusmatch.ingest.greenhouse import Greenhouse, run_sync
from campusmatch.search.contracts import Criteria
from campusmatch.search.service import search
from campusmatch.settings import Settings

corpus = Path("evals/corpora/greenhouse-recorded.json").read_bytes()
record = json.loads(corpus)
board = "baseline-recorded"
fixture_settings = Settings()
if (
    fixture_settings.data_mode != "fixture"
    or fixture_settings.database_url.count("@127.0.0.1:") != 1
):
    raise SystemExit("Run this benchmark with scripts/fixture-postgres.sh.")
settings = replace(fixture_settings, data_mode="live", boards=(board,), ranker="keyword")
engine = make_engine(settings.database_url)
migrate(engine)
with engine.connect() as connection:
    if connection.scalar(select(func.count()).select_from(revisions)):
        raise SystemExit("Use a disposable database with no postings.")
now = epoch(settings.search_time())
rows = [record["job"], record["second"]]
requests = statements = response_bytes = 0

@event.listens_for(engine, "before_cursor_execute")
def count_sql(*args):
    global statements
    statements += 1

def respond(request):
    global requests, response_bytes
    requests += 1
    response = httpx2.Response(200, json={"jobs": rows, "meta": {"total": len(rows)}})
    response_bytes += len(response.content)
    return response

def revision_count():
    with engine.connect() as connection:
        return connection.scalar(select(func.count()).select_from(revisions))

results = []
with httpx2.Client(transport=httpx2.MockTransport(respond)) as client:
    adapter = Greenhouse(settings, client)
    for scenario in ("cold", "unchanged", "edit"):
        if scenario == "edit":
            rows[0] = rows[0] | {"title": "Backend Platform Intern"}
        previous = revision_count()
        requests = statements = response_bytes = 0
        start = perf_counter()
        run_sync(engine, settings, board, provider=adapter, now=now)
        elapsed = perf_counter() - start
        sql = statements
        results.append({
            "scenario": scenario, "requests": requests, "response_bytes": response_bytes,
            "sql_statements": sql, "revision_writes": revision_count() - previous,
            "sync_ms": round(elapsed * 1000, 2),
        })

with engine.connect() as connection:
    criteria = Criteria(query="backend")
    for _ in range(5):
        search(connection, settings, None, criteria)
    samples = []
    for _ in range(100):
        start = perf_counter()
        cards, _, _ = search(connection, settings, None, criteria)
        assert cards
        samples.append((perf_counter() - start) * 1000)

print(json.dumps({
    "provenance": "measured-offline-fixture", "data_provenance": "fixture",
    "corpus_sha256": hashlib.sha256(corpus).hexdigest(), "posting_count": len(rows),
    "source_transport": "httpx2.MockTransport", "database": "PostgreSQL",
    "search_query": criteria.query, "search_samples": len(samples),
    "search_p95_ms_nearest_rank": round(sorted(samples)[94], 2), "sync": results,
}, indent=2))
engine.dispose()
