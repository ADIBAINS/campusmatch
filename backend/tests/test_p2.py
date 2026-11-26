from collections import Counter
from dataclasses import replace
import json

import httpx2
import pytest
from sqlalchemy import func, select

from campusmatch.db.schema import evidence, revisions
from campusmatch.ingest.corpus import corpus_counts, import_csv
from campusmatch.ingest.greenhouse import SourceReadError
from campusmatch.ingest.lever import Lever, LeverEU
from campusmatch.ingest.reparse import normalize_source
from campusmatch.search.contracts import Criteria
from campusmatch.search.service import search
from evals.fixture_vectors import KEY
from evals.p2 import GOLD
from evals.ranking import bootstrap_mean, pooled_ids
from test_m3 import seed_vectors, vector


def test_hybrid_scores_and_vector_ties(seeded, settings):
    seed_vectors(seeded)
    criteria = Criteria(query="backend", preferred_skills=["go"])
    with seeded.connect() as connection:
        _, vector_trace, _ = search(
            connection, replace(settings, ranker="vector"), None, criteria,
            vector(), model_key=KEY,
        )
        assert vector_trace["B"]["vector_rank"] == 1
        assert vector_trace["C"]["vector_rank"] == 2
        cards, trace, _ = search(
            connection, replace(settings, ranker="hybrid", fusion_weight=0),
            None, criteria, vector(), model_key=KEY,
        )
    assert cards[0]["id"] == "B"
    assert trace["B"]["final_score"] == 1
    assert trace["C"]["final_score"] == 0


def test_curated_import_preserves_revisions_and_normalizes_evidence(database, tmp_path):
    csv_path = tmp_path / "curated.csv"
    header = "id,title,company,description,location,url\n"
    row = (
        'one,Backend Intern,Example,"<p>This internship is paid.</p><p>Golang and Go programming. Uses SQL.</p>",'
        '"Delhi, India",https://example.org/internship\n'
    )
    csv_path.write_text(header + row)
    assert import_csv(database, "campus", csv_path) == 1
    assert import_csv(database, "campus", csv_path) == 1
    with database.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(revisions)) == 1
    csv_path.write_text(header + row.replace("Uses SQL.", "Uses Python."))
    assert import_csv(database, "campus", csv_path) == 1
    with database.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(revisions)) == 2
        current = connection.execute(select(revisions).where(revisions.c.revision == 2)).one()
        quotes = connection.execute(select(evidence).where(evidence.c.revision == 2)).all()
        assert quotes
        assert any(quote.quote == "Golang" for quote in quotes)
        assert all(current.text[quote.start:quote.end] == quote.quote for quote in quotes)
        assert "<p>" not in current.text
    assert corpus_counts(database)["totals"]["live"] == {"active": 1, "early_career": 1}


def test_gold_splits_pool_union_and_group_bootstrap():
    intents = json.loads(GOLD.read_text())
    assert Counter(intent["split"] for intent in intents) == {"development": 20, "heldout": 10}
    assert len({intent["id"] for intent in intents}) == len(intents)
    groups = {}
    for intent in intents:
        assert groups.setdefault(intent["group"], intent["split"]) == intent["split"]
        Criteria.model_validate(intent["criteria"])
    assert pooled_ids({
        "keyword": {"ids": list("ABCDEFGHIJK")},
        "hybrid": {"ids": ["B", "L"]},
    }) == set("ABCDEFGHIJL")
    assert bootstrap_mean({}, seed=7) is None
    assert bootstrap_mean({"same-intent": [0, 1]}, seed=7) == [0.5, 0.5]


@pytest.mark.parametrize("adapter,region,provider", [(Lever, "", "lever"), (LeverEU, ".eu", "lever_eu")])
def test_lever_paginates_allowlisted_postings_and_normalizes_html(settings, monkeypatch, adapter, region, provider):
    monkeypatch.setattr("campusmatch.ingest.lever.PAGE_SIZE", 1)
    config = replace(settings, **{adapter.board_setting: ("campus",)})
    offsets = []

    def respond(request):
        assert request.url.host == f"api{region}.lever.co"
        assert request.url.path == "/v0/postings/campus"
        offset = int(request.url.params["skip"])
        offsets.append(offset)
        jobs = [{
            "id": "one",
            "text": "Backend Engineering",
            "categories": {"commitment": "Intern", "location": "Delhi, India"},
            "description": "<p>This internship is paid.</p>",
            "lists": [{"text": "Requirements", "content": "<li>SQL skills</li>"}],
            "hostedUrl": f"https://jobs{region}.lever.co/campus/one",
        }]
        return httpx2.Response(200, json=jobs if offset == 0 else [])

    with httpx2.Client(transport=httpx2.MockTransport(respond)) as client:
        lever = adapter(config, client)
        with pytest.raises(SourceReadError, match=f"outside {adapter.board_setting.upper()}"):
            lever.fetch("other")
        job, = lever.fetch("campus").jobs
    assert offsets == [0, 1]
    assert job["id"] == f"{provider}:campus:one"
    assert normalize_source(provider, "campus", job["source_fields"]) == job
    assert job["job_type"] == "internship"
    assert job["source_reference"]["id"] == "one"
    assert "<" not in job["text"]
    assert job["evidence"]["pay"] == "This internship is paid"
