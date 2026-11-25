import json
from dataclasses import replace

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import insert, select, text

from campusmatch.agent.contracts import verified_claims
from campusmatch.api.main import create_app
from campusmatch.cli import ROOT
from campusmatch.db.core import epoch
from campusmatch.db.schema import evidence, revisions, sources
from campusmatch.ingest.lever import normalize_lever
from campusmatch.ingest.store import upsert_job
from campusmatch.search.repository import job_details
from campusmatch.settings import FIXTURE_TIME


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
                "VALUES (:id, :source_id, :external_id, NULL, :active, "
                ":first_seen, :last_seen, :misses)"
            ),
            {
                "id": "legacy-job",
                "source_id": "legacy-source",
                "external_id": "legacy-job",
                "active": True,
                "first_seen": 1,
                "last_seen": 1,
                "misses": 0,
            },
        )
        connection.execute(
            text(
                "INSERT INTO job_revisions "
                "(job_id, revision, hash, text, created_at, title, company, url, role, "
                "job_type, pay_status, seniority, search_aliases, source_reference) "
                "VALUES (:job_id, :revision, :hash, :text, :created_at, :title, :company, "
                ":url, :role, :job_type, :pay_status, :seniority, :search_aliases, "
                ":source_reference)"
            ),
            {
                "job_id": "legacy-job",
                "revision": 1,
                "hash": "hash",
                "text": "old text",
                "created_at": 1,
                "title": "Intern",
                "company": "Example",
                "url": "https://example.org/job",
                "role": "other",
                "job_type": "internship",
                "pay_status": "unknown",
                "seniority": "intern",
                "search_aliases": "",
                "source_reference": "{}",
            },
        )
        connection.execute(
            text("UPDATE jobs SET current_revision = :revision WHERE id = :job_id"),
            {"revision": 1, "job_id": "legacy-job"},
        )
        connection.execute(
            text(
                'INSERT INTO evidence (job_id, revision, field, "start", "end", quote) '
                "VALUES (:job_id, :revision, :field, :start, :end, :quote)"
            ),
            {
                "job_id": "legacy-job",
                "revision": 1,
                "field": "discipline",
                "start": 0,
                "end": 5,
                "quote": "Intern",
            },
        )
        connection.execute(
            text(
                'INSERT INTO evidence (job_id, revision, field, "start", "end", quote) '
                "VALUES (:job_id, :revision, :field, :start, :end, :quote)"
            ),
            {
                "job_id": "legacy-job",
                "revision": 1,
                "field": "skills",
                "start": 0,
                "end": 3,
                "quote": "old",
            },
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
    assert old_revision.source_created_at is None


def test_job_detail_exposes_full_plain_text_and_employer_fields_only_on_detail(
    database, settings
):
    posting = {
        "id": "synthetic-details",
        "text": "Backend Engineering Intern",
        "workplaceType": "hybrid",
        "country": "India",
        "categories": {
            "location": "Bengaluru",
            "commitment": "Intern",
            "team": "Platform",
            "department": "Engineering",
        },
        "allLocations": ["Bengaluru", "Pune"],
        "salaryRange": {
            "currency": "INR",
            "min": 25000,
            "max": 30000,
            "interval": "month",
        },
        "createdAt": (epoch(FIXTURE_TIME) - 181 * 86400) * 1000,
        "description": (
            "<h2>Requirements</h2><ul>"
            "<li>Bachelor's degree in engineering.</li>"
            "<li>2027 batch preferred.</li>"
            "</ul>"
        ),
        "hostedUrl": "https://jobs.example.org/synthetic-details",
    }
    job = normalize_lever("drivetrain", posting)
    now = epoch(settings.search_time())
    with database.begin() as connection:
        connection.execute(
            insert(sources).values(
                id="synthetic-detail-source",
                provider="lever",
                board="drivetrain",
                mode="fixture",
                created_at=now,
            )
        )
        upsert_job(connection, "synthetic-detail-source", job, now)

    with TestClient(create_app(settings, database)) as client:
        detail = client.get(f"/v1/jobs/{job['id']}")
        listing = client.post(
            "/v1/search",
            json={"criteria": {"query": ""}},
            headers={"X-CampusMatch": "1"},
        )

    assert detail.status_code == 200
    data = detail.json()
    assert data["company"] == "Drivetrain"
    assert data["description"] == (
        "Requirements\nBachelor's degree in engineering.\n2027 batch preferred."
    )
    assert "<" not in data["description"]
    assert data["created_on_board"] is not None
    assert data["created_on_board"].endswith("+00:00")
    assert data["created_on_board"] != data["first_seen"]
    assert data["first_seen"] == data["last_checked"]
    assert data["old_posting_warning"]["age_days"] == 181
    assert any(
        statement["text"] == "2027 batch preferred."
        and not statement["interpreted"]
        and statement["message"] == "CampusMatch couldn't interpret this requirement."
        for statement in data["stated_requirements"]
    )
    assert {
        field["field"] for field in data["board_fields"]
    } >= {
        "workplace_type",
        "location",
        "country",
        "all_locations",
        "commitment",
        "team",
        "department",
        "salary_range",
    }
    country = next(field for field in data["board_fields"] if field["field"] == "country")
    assert verified_claims(
        json.dumps(
            {
                "claims": [
                    {
                        "job_id": job["id"],
                        "revision": 1,
                        "source_kind": "employer_board_field",
                        "field": country["field"],
                        "quote": country["value"],
                    }
                ]
            }
        ),
        [data],
    )
    assert listing.status_code == 200
    assert "description" not in listing.json()["cards"][0]
    assert "stated_requirements" not in listing.json()["cards"][0]

    with TestClient(create_app(replace(settings, old_posting_warning_days=200), database)) as client:
        detail = client.get(f"/v1/jobs/{job['id']}")
    assert detail.json()["old_posting_warning"] is None
