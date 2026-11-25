import json

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import insert, select, text

from campusmatch.agent.contracts import verified_claims
from campusmatch.cli import ROOT
from campusmatch.db.core import epoch
from campusmatch.db.schema import evidence, revisions, sources
from campusmatch.ingest.lever import normalize_lever
from campusmatch.ingest.store import upsert_job
from campusmatch.search.repository import job_details


def test_lever_keeps_board_fields_and_classifications_out_of_employer_quotes():
    posting = {
        "id": "synthetic-remote-in",
        "text": "Gen AI Engineering Intern",
        "workplaceType": "remote",
        "categories": {
            "location": "India",
            "commitment": "Intern",
            "team": "FP&A",
            "department": "Product",
        },
        "description": "<h2>About</h2><p>We build tools with Python and Go.</p>",
        "hostedUrl": "https://jobs.example.org/synthetic-remote-in",
    }

    job = normalize_lever("synthetic-board", posting)

    assert job["source_fields"] == posting
    assert job["board_fields"] == {
        "workplace_type": "remote",
        "location": "India",
        "commitment": "Intern",
        "team": "FP&A",
        "department": "Product",
    }
    assert "Remote: India" not in job["text"]
    assert job["text"] == "About\nWe build tools with Python and Go."
    assert "discipline" not in job["evidence"]
    assert job["technical_status"] == "technical"
    assert all(
        quote in job["text"]
        for spans in job["evidence"].values()
        for quote in ([spans] if isinstance(spans, str) else spans)
    )


def test_only_employer_quotes_and_board_fields_can_ground_claims(database, settings):
    posting = {
        "id": "synthetic-claim",
        "text": "Gen AI Engineering Intern",
        "workplaceType": "remote",
        "categories": {"location": "India"},
        "description": "<p>This internship is paid. Build internal tools with Python.</p>",
        "hostedUrl": "https://jobs.example.org/synthetic-claim",
    }
    job = normalize_lever("synthetic-board", posting)
    now = epoch(settings.search_time())
    with database.begin() as connection:
        connection.execute(
            insert(sources).values(
                id="synthetic-source",
                provider="lever",
                board="synthetic-board",
                mode="fixture",
                created_at=now,
            )
        )
        upsert_job(connection, "synthetic-source", job, now)
    with database.connect() as connection:
        card = job_details(connection, settings, None, job["id"])

    assert card["classification"]["technical_discipline"] == "technical"
    assert {field["source_kind"] for field in card["board_fields"]} == {
        "employer_board_field"
    }
    assert {span["source_kind"] for span in card["evidence"]} == {"employer_quote"}
    quote = card["evidence"][0]
    verified_claims(
        json.dumps({
            "claims": [{
                "job_id": job["id"],
                "revision": 1,
                "field": quote["field"],
                "quote": quote["quote"],
            }]
        }),
        [card],
    )
    assert verified_claims(
        json.dumps({
            "claims": [{
                "job_id": job["id"],
                "revision": 1,
                "source_kind": "employer_board_field",
                "field": "workplace_type",
                "quote": "remote",
            }]
        }),
        [card],
    )
    with pytest.raises(ValueError):
        verified_claims(
            json.dumps({
                "claims": [{
                    "job_id": job["id"],
                    "revision": 1,
                    "source_kind": "campusmatch_classification",
                    "field": "technical_discipline",
                    "quote": "technical",
                }]
            }),
            [card],
        )


def test_0006_migrates_existing_evidence_as_unclassified(database):
    config = Config(str(ROOT / "alembic.ini"))
    with database.begin() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, "0005")
    with database.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO sources (id, provider, board, mode, enabled, created_at) "
                "VALUES (:id, :provider, :board, :mode, :enabled, :created_at)"
            ),
            {
                "id": "legacy-source",
                "provider": "fixture",
                "board": "legacy",
                "mode": "fixture",
                "enabled": True,
                "created_at": 1,
            },
        )
        connection.execute(
            text(
                "INSERT INTO jobs (id, source_id, external_id, current_revision, active, "
                "first_seen, last_seen, misses) "
                "VALUES ('legacy-job', 'legacy-source', 'legacy-job', 1, 1, 1, 1, 0)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO job_revisions "
                "(job_id, revision, hash, text, created_at, title, company, url, role, "
                "job_type, pay_status, seniority, search_aliases, source_reference) "
                "VALUES ('legacy-job', 1, 'hash', 'old text', 1, 'Intern', 'Example', "
                "'https://example.org/job', 'other', 'internship', 'unknown', 'intern', "
                "'', '{}')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO evidence (job_id, revision, field, start, end, quote) "
                "VALUES ('legacy-job', 1, 'discipline', 0, 5, 'Intern')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO evidence (job_id, revision, field, start, end, quote) "
                "VALUES ('legacy-job', 1, 'skills', 0, 3, 'old')"
            )
        )
    with database.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")

    with database.connect() as connection:
        old_quote = connection.execute(
            select(evidence)
            .where(evidence.c.job_id == "legacy-job", evidence.c.field == "discipline")
        ).one()
        fixture_quote = connection.execute(
            select(evidence)
            .where(evidence.c.job_id == "legacy-job", evidence.c.field == "skills")
        ).one()
        old_revision = connection.execute(
            select(revisions).where(revisions.c.job_id == "legacy-job")
        ).one()
    assert old_quote.source_kind == "legacy_unknown"
    assert fixture_quote.source_kind == "employer_quote"
    assert old_revision.technical_status == "technical"
    assert old_revision.source_fields is None
