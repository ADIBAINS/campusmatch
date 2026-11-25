import json

from sqlalchemy import insert, select, update

from campusmatch.db.core import epoch
from campusmatch.db.schema import jobs, sources
from campusmatch.ingest.store import FIXTURES, upsert_job
from campusmatch.settings import FIXTURE_TIME

FIXTURE_SOURCE = "fixture-v1"


def seed(engine):
    now = epoch(FIXTURE_TIME)
    corpus = json.loads(FIXTURES.read_text())
    with engine.begin() as connection:
        if (
            connection.scalar(
                select(sources.c.id).where(sources.c.id == FIXTURE_SOURCE)
            )
            is None
        ):
            connection.execute(
                insert(sources).values(
                    id=FIXTURE_SOURCE,
                    provider="fixture",
                    board="interview",
                    mode="fixture",
                    created_at=now,
                    last_complete_at=now,
                )
            )
        for row in corpus:
            # Observation metadata is independent of immutable posting content.
            hours_ago = row.pop("last_seen_hours_ago", 0)
            if row.pop("provenance") != "fixture":
                raise ValueError("Only fixture listings may be seeded")
            row["source_fields"] = {
                "title": row["title"],
                "company_name": row["company"],
                "description": row["text"],
                "url": row["url"],
            }
            upsert_job(connection, FIXTURE_SOURCE, row, now - hours_ago * 3600, queued_at=now)
    return len(corpus)


def close_fixture_e(engine):
    with engine.begin() as connection:
        connection.execute(
            update(jobs)
            .where(jobs.c.id == "E", jobs.c.source_id == FIXTURE_SOURCE)
            .values(active=False)
        )
