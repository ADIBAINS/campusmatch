from dataclasses import replace

from fastapi.testclient import TestClient
from sqlalchemy import insert, select, update

from campusmatch.api.main import create_app
from campusmatch.db.core import epoch
from campusmatch.db.schema import jobs, revisions, sources, worker_heartbeats
from campusmatch.ingest.greenhouse import Snapshot, run_sync
from campusmatch.ingest.lever import normalize_lever
from campusmatch.ingest.reparse import reparse_current
from campusmatch.ingest.store import digest, upsert_job
from campusmatch.ingest.version import NORMALIZER_VERSION
from campusmatch.ingest.worker import work
from campusmatch.settings import FIXTURE_TIME


BOARD = "drivetrain"


def lever_posting(identifier="synthetic-version"):
    return {
        "id": identifier,
        "text": "Backend Engineering Intern",
        "workplaceType": "hybrid",
        "categories": {"location": "Bengaluru", "commitment": "Intern"},
        "description": "<p>Build API services with Go.</p>",
        "hostedUrl": f"https://jobs.example.org/{identifier}",
    }


def add_source_job(database, job, now, *, mode="fixture", last_complete_at=None):
    source_id = f"lever:{BOARD}"
    with database.begin() as connection:
        connection.execute(
            insert(sources).values(
                id=source_id,
                provider="lever",
                board=BOARD,
                mode=mode,
                created_at=now,
                last_complete_at=last_complete_at,
            )
        )
        upsert_job(connection, source_id, job, now)
    return source_id


def legacy_hash(job):
    return digest({key: value for key, value in job.items() if key not in {"closed", "source_reference"}})


def test_reparse_is_dry_by_default_and_apply_is_idempotent(database, settings):
    now = epoch(settings.search_time())
    job = normalize_lever(BOARD, lever_posting())
    add_source_job(database, job, now)
    legacy_job = job | {"title": "Legacy title"}
    with database.begin() as connection:
        connection.execute(
            update(revisions)
            .where(revisions.c.job_id == job["id"])
            .values(
                normalizer_version="legacy",
                title=legacy_job["title"],
                hash=legacy_hash(legacy_job),
            )
        )
        connection.execute(
            update(jobs)
            .where(jobs.c.id == job["id"])
            .values(active=False, misses=2)
        )

    dry_run = reparse_current(database, now=now)
    assert dry_run["mode"] == "dry-run"
    assert dry_run["would_reparse"] == 1
    item = dry_run["items"][0]
    assert item["status"] == "would_reparse"
    assert item["before"]["normalizer_version"] == "legacy"
    assert item["before"]["title"] == "Legacy title"
    assert item["after"]["normalizer_version"] == NORMALIZER_VERSION
    assert item["after"]["title"] == job["title"]
    with database.connect() as connection:
        stored = connection.execute(
            select(
                jobs.c.active,
                jobs.c.last_seen,
                jobs.c.misses,
                revisions.c.normalizer_version,
            )
            .join(
                revisions,
                (revisions.c.job_id == jobs.c.id)
                & (revisions.c.revision == jobs.c.current_revision),
            )
            .where(jobs.c.id == job["id"])
        ).one()
    assert stored.active is False
    assert stored.last_seen == now
    assert stored.misses == 2
    assert stored.normalizer_version == "legacy"

    applied = reparse_current(database, apply=True, now=now + 10)
    assert applied["reparsed"] == 1
    assert applied["items"][0]["status"] == "reparsed"
    with database.connect() as connection:
        revision = connection.execute(
            select(
                jobs.c.current_revision,
                jobs.c.active,
                jobs.c.last_seen,
                jobs.c.misses,
                revisions.c.normalizer_version,
            )
            .join(
                revisions,
                (revisions.c.job_id == jobs.c.id)
                & (revisions.c.revision == jobs.c.current_revision),
            )
            .where(jobs.c.id == job["id"], revisions.c.revision == jobs.c.current_revision)
        ).one()
    assert revision.current_revision == 2
    assert revision.active is False
    assert revision.last_seen == now
    assert revision.misses == 2
    assert revision.normalizer_version == NORMALIZER_VERSION

    repeated = reparse_current(database, apply=True, now=now + 20)
    assert repeated["reparsed"] == 0
    assert repeated["already_current"] == 1


def test_nightly_sync_bypasses_daily_skip_for_old_normalizer(database, settings):
    now = epoch(FIXTURE_TIME)
    job = normalize_lever(BOARD, lever_posting("synthetic-nightly"))
    add_source_job(database, job, now, mode="live", last_complete_at=now)
    with database.begin() as connection:
        connection.execute(
            update(revisions)
            .where(revisions.c.job_id == job["id"])
            .values(normalizer_version="legacy", hash=legacy_hash(job))
        )

    class Provider:
        def fetch(self, board):
            return Snapshot(board, [job])

    config = replace(settings, lever_boards=(BOARD,))
    result = run_sync(
        database, config, BOARD, provider=Provider(), provider_name="lever",
        now=now, nightly=True,
    )
    assert result is not None
    assert result["postings"] == 1
    with database.connect() as connection:
        current = connection.execute(
            select(revisions.c.normalizer_version)
            .join(jobs, jobs.c.current_revision == revisions.c.revision)
            .where(jobs.c.id == job["id"])
        ).scalar_one()
    assert current == NORMALIZER_VERSION
    assert run_sync(
        database, config, BOARD, provider=Provider(), provider_name="lever",
        now=now + 1, nightly=True,
    ) is None


def test_worker_heartbeat_and_health_endpoint_expose_build_versions(
    database, settings
):
    config = replace(settings, build_revision="test-build-sha")
    work(database, config, once=True)

    with database.connect() as connection:
        status = connection.execute(select(worker_heartbeats)).mappings().one()
    assert status["build_revision"] == "test-build-sha"
    assert status["normalizer_version"] == NORMALIZER_VERSION

    with TestClient(create_app(config, database)) as client:
        response = client.get("/v1/health/ready")
    assert response.status_code == 200
    data = response.json()
    assert data["build_revision"] == "test-build-sha"
    assert data["normalizer_version"] == NORMALIZER_VERSION
    assert data["worker"]["build_revision"] == "test-build-sha"
    assert data["worker"]["normalizer_version"] == NORMALIZER_VERSION
    assert data["worker"]["last_heartbeat_at"]
    assert "secret" not in data
