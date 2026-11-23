import json
from collections import Counter

import httpx2
import pytest
from sqlalchemy import func, select

from campusmatch.db.schema import revisions
from campusmatch.ingest.corpus import import_rows, lever
from campusmatch.ingest.greenhouse import SourceReadError
from campusmatch.settings import ROOT


def test_lever_snapshot_reimport(database):
    raw = {
        "id": "abc",
        "text": "API Intern",
        "description": "<b>Paid internship</b>",
        "hostedUrl": "https://example.org/abc",
        "categories": {"location": "Delhi"},
    }
    client = httpx2.Client(
        transport=httpx2.MockTransport(lambda _: httpx2.Response(200, json=[raw]))
    )
    with client:
        with pytest.raises(SourceReadError):
            list(lever(client, "another", ["demo"], 3))
        rows = list(lever(client, "demo", ["demo"], 3))
    for _ in range(2):
        import_rows(database, "lever", "demo", rows)
    with database.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(revisions)) == 1
        row = conn.execute(select(revisions)).one()
        assert "<b>" not in row.text and row.source_reference["url"] == raw["hostedUrl"]


def test_gold_intents_are_ungraded_and_grouped():
    intents = json.loads((ROOT / "evals/gold/intents.json").read_text())
    assert Counter(q["split"] for q in intents) == {"development": 20, "heldout": 10}
    assert len({q["id"] for q in intents}) == 30
    assert all("grades" not in q for q in intents)
    for q in intents:
        assert {r["split"] for r in intents if r["group"] == q["group"]} == {q["split"]}
