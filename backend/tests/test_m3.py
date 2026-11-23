from dataclasses import replace
import json

from sqlalchemy import insert, update

from campusmatch.db.core import epoch
from campusmatch.db.schema import embeddings, feedback, jobs, revisions, sessions
from campusmatch.ingest.fixtures import FIXTURE_SOURCE
from campusmatch.ingest.store import FIXTURES, upsert_job
from campusmatch.search.contracts import Criteria
from campusmatch.search.service import RRF_K, search
from campusmatch.settings import DIMENSIONS
from evals.fixture_vectors import KEY


def vector(x=1, y=0):
    return [float(x), float(y), *([0.0] * (DIMENSIONS - 2))]


def seed_vectors(db):
    with db.begin() as connection:
        for identifier in "ABCDEFGHI":
            connection.execute(
                insert(embeddings).values(
                    job_id=identifier,
                    revision=1,
                    model=KEY,
                    dimensions=DIMENSIONS,
                    vector=vector(1, identifier == "A"),
                )
            )


def test_similarity_never_expands_hard_eligibility(seeded, settings):
    seed_vectors(seeded)
    with seeded.begin() as connection:
        connection.execute(update(jobs).where(jobs.c.id == "E").values(active=False))
    criteria = Criteria.model_validate(
        {
            "query": "backend",
            "graduation_year": 2028,
            "pay_policy": "confirmed_paid",
            "locations": [
                {"mode": "office", "city": "Delhi NCR"},
                {"mode": "remote", "country": "IN"},
            ],
        }
    )
    with seeded.connect() as connection:
        for variant in ("vector", "hybrid", "personalized"):
            cards, trace, warnings = search(
                connection,
                replace(settings, ranker=variant),
                None,
                criteria,
                vector(),
                model_key=KEY,
            )
            assert set(trace) == {c["id"] for c in cards} == set("AB")
            assert not warnings
            first = trace["B"]
            assert first["vector_rank"] == 1
            score = 1 / (RRF_K + 1) + (
                1 / (RRF_K + first["keyword_rank"]) if first["keyword_rank"] else 0
            )
            assert first["fusion_score"] == score


def test_current_revision_vectors_and_lexical_fallback(seeded, settings):
    seed_vectors(seeded)
    listing = json.loads(FIXTURES.read_text())[0]
    with seeded.begin() as connection:
        upsert_job(
            connection,
            FIXTURE_SOURCE,
            listing | {"title": "New Backend Internship"},
            epoch(settings.search_time()),
        )
    criteria = Criteria(query="backend")
    with seeded.connect() as connection:
        config = replace(settings, ranker="vector")
        cards, _, _ = search(
            connection, config, None, criteria, vector(), model_key=KEY
        )
        assert "A" not in {card["id"] for card in cards}
        cards, _, warnings = search(connection, config, None, criteria)
        assert "A" in {card["id"] for card in cards} and warnings


def test_explicit_preference_and_confirmed_reason_are_soft(seeded, settings):
    seed_vectors(seeded)
    now = epoch(settings.search_time())
    with seeded.begin() as connection:
        connection.execute(
            insert(sessions).values(id="owner", expires_at=now + 200, rate_window=now)
        )
        connection.execute(
            update(revisions)
            .where(revisions.c.job_id.in_(("B", "C")))
            .values(seniority="advanced")
        )
        connection.execute(
            insert(feedback).values(
                owner="owner", job_id="B", state="saved", created_at=now
            )
        )
    criteria = Criteria(query="backend", preferred_skills=["sql"])
    config = replace(settings, ranker="personalized", reason_rerank=True)
    with seeded.begin() as connection:
        saved, scores_before, _ = search(
            connection, config, "owner", criteria, vector(), model_key=KEY
        )
        assert {card["id"] for card in saved} == set("ABCDEFG")
        assert saved[0]["id"] in {"A", "E"}
        connection.execute(update(feedback).values(state="hidden", reason="too_senior"))
        ranked, scores_after, _ = search(
            connection, config, "owner", criteria, vector(), model_key=KEY
        )
        assert {card["id"] for card in ranked} == set("ACDEFG")
        assert scores_after["A"]["final_score"] - scores_after["C"]["final_score"] > (
            scores_before["A"]["final_score"] - scores_before["C"]["final_score"]
        )
