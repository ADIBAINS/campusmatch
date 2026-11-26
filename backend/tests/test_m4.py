from dataclasses import replace
import json

import httpx2
import pytest
from sqlalchemy import func, select, update

from campusmatch.db.core import epoch
from campusmatch.db.schema import (
    embeddings,
    evidence,
    jobs,
    revisions,
    sources,
    sync_runs,
    tasks,
)
from campusmatch.ingest.fixtures import FIXTURE_SOURCE
from campusmatch.ingest.greenhouse import (
    Greenhouse,
    SourceReadError,
    SyncBusy,
    board_lock,
    normalize_job,
    run_sync,
)
from campusmatch.ingest.store import FIXTURES, upsert_job
from campusmatch.ingest.worker import MAX_ATTEMPTS, claim, complete, fail, replay
from campusmatch.settings import DIMENSIONS, ROOT

RECORD = json.loads((ROOT / "evals/corpora/greenhouse-recorded.json").read_text())
FIRST, SECOND = RECORD["job"], RECORD["second"]
BOARD = "test-allowlisted"
JOB_ID = f"gh:{BOARD}:101"


def agent(config, scenario):
    def remote(request):
        page = request.url.params.get("page")
        if scenario == "timeout" or (scenario == "partial" and page):
            raise httpx2.ReadTimeout("simulated")
        if not page and scenario in {"paged", "partial"}:
            return httpx2.Response(
                200,
                json={"jobs": [FIRST], "meta": {"total": 2}},
                headers={"link": '<?content=true&page=2>; rel="next"'},
            )
        contents = {
            "full": [FIRST, SECOND],
            "paged": [SECOND],
            "partial": [],
            "missing": [SECOND],
            "edit": [FIRST | {"title": "Backend Platform Intern"}, SECOND],
            "closed": [FIRST | {"status": "closed"}, SECOND],
            "short": [FIRST],
        }[scenario]
        return httpx2.Response(
            200,
            json={
                "jobs": contents,
                "meta": {
                    "total": 2 if scenario in {"paged", "short"} else len(contents)
                },
            },
        )

    return Greenhouse(config, httpx2.Client(transport=httpx2.MockTransport(remote)))


def test_source_snapshots_are_scoped_idempotent_and_complete(seeded, settings):
    settings = replace(settings, boards=(BOARD,))
    now = epoch(settings.search_time())

    def sync(scenario, increment=0):
        return run_sync(
            seeded,
            settings,
            BOARD,
            provider=agent(settings, scenario),
            now=now + increment,
        )

    def state(job_id=JOB_ID):
        with seeded.connect() as connection:
            return (
                connection.execute(select(jobs).where(jobs.c.id == job_id))
                .mappings()
                .one()
            )

    initial = sync("paged")
    assert (
        initial["postings"] == 2
        and initial["known_amount"]
        == initial["known_graduation"]
        == initial["known_location"]
        == 1
    )
    assert sync("full", 1)["postings"] == 2 and state()["current_revision"] == 1
    assert state()["last_seen"] == now + 1
    assert sync("edit", 2)["postings"] == 2 and state()["current_revision"] == 2
    assert (
        sync("missing", 3)["postings"] == 1
        and state()["misses"] == 1
        and state()["active"]
    )
    for i, error in enumerate(("partial", "short", "timeout"), 4):
        with pytest.raises(SourceReadError):
            sync(error, i)
        assert state()["misses"] == 1 and state()["active"]
        with seeded.connect() as connection:
            assert (
                connection.scalar(
                    select(sources.c.last_complete_at).where(
                        sources.c.id == f"gh:{BOARD}"
                    )
                )
                == now + 3
            )
    sync("missing", 7)
    assert not state()["active"] and state()["misses"] == 2
    assert state("A")["active"] and state("A")["misses"] == 0
    sync("edit", 8)
    assert (
        state()["active"]
        and state()["misses"] == 0
        and state()["current_revision"] == 2
    )
    sync("closed", 9)
    assert not state()["active"] and state()["misses"] == 0
    sync("full", 10)
    assert state()["active"]
    with seeded.connect() as connection:
        assert (
            connection.scalar(
                select(func.count())
                .select_from(sync_runs)
                .where(sync_runs.c.complete.is_(False))
            )
            == 3
        )
        for rev in connection.execute(
            select(revisions).where(revisions.c.job_id == JOB_ID)
        ):
            assert "hidden text" not in rev.text
            for span in connection.execute(
                select(evidence).where(
                    evidence.c.job_id == JOB_ID, evidence.c.revision == rev.revision
                )
            ):
                assert rev.text[span.start : span.end] == span.quote


def test_source_rejects_unlisted_and_cross_board_pagination(seeded, settings):
    settings = replace(settings, boards=(BOARD,))
    with pytest.raises(SourceReadError, match="allowlist|outside"):
        run_sync(seeded, settings, "unlisted")
    with board_lock(seeded, BOARD), pytest.raises(SyncBusy):
        run_sync(seeded, settings, BOARD, provider=agent(settings, "full"))
    bad = httpx2.Client(
        transport=httpx2.MockTransport(
            lambda _: httpx2.Response(
                200,
                json={"jobs": [FIRST]},
                headers={"link": "<https://example.org/override>; rel=next"},
            )
        )
    )
    with pytest.raises(SourceReadError, match="pagination"):
        Greenhouse(settings, bad).fetch(BOARD)


def test_ambiguous_remote_pay_and_graduation_stay_unknown():
    item = normalize_job(
        BOARD,
        SECOND | {"content": "A degree is useful. We may discuss pay. Work remotely."},
    )
    assert item["locations"] == []
    assert item["pay_status"] == "unknown"
    assert item["years"] == []


def test_crash_reclaims_and_late_result_cannot_write(seeded, settings):
    now = epoch(settings.search_time())
    dead = claim(seeded, now)
    assert dead["job_id"] == "A"
    with seeded.begin() as connection:
        connection.execute(
            update(tasks).where(tasks.c.id != dead["id"]).values(next_attempt=now + 900)
        )
    reclaimed = claim(seeded, dead["lease_until"])
    assert reclaimed["id"] == dead["id"]
    assert reclaimed["owner_token"] != dead["owner_token"]
    listing = json.loads(FIXTURES.read_text())[0]
    with seeded.begin() as connection:
        upsert_job(
            connection,
            FIXTURE_SOURCE,
            listing | {"title": "New Backend Intern"},
            now + 2,
        )
    vector = [1.0] * DIMENSIONS
    assert not complete(seeded, dead, vector, dead["lease_until"] + 1)
    assert not complete(seeded, reclaimed, vector, dead["lease_until"] + 1)
    replacement = claim(seeded, dead["lease_until"] + 1)
    assert replacement["job_id"] == "A" and replacement["revision"] == 2
    assert complete(seeded, replacement, vector, dead["lease_until"] + 2)
    with seeded.connect() as connection:
        assert connection.execute(
            select(embeddings.c.job_id, embeddings.c.revision)
        ).all() == [("A", 2)]


def test_exponential_retries_quarantine_and_operator_replay(seeded, settings):
    now = epoch(settings.search_time())
    with seeded.begin() as connection:
        connection.execute(
            update(tasks)
            .where(tasks.c.job_id != "A")
            .values(next_attempt=max(now, epoch()) + 9000)
        )
    for index in range(MAX_ATTEMPTS):
        task = claim(seeded, now)
        assert task["attempts"] == index + 1
        assert fail(seeded, task, TimeoutError(), now, jitter=lambda low, high: 0)
        delay = 5 * 2**index
        assert claim(seeded, now + delay - 1) is None
        now += delay
    assert claim(seeded, now) is None
    assert replay(seeded, "A", "encoder cache restored") == 1
    task = claim(seeded, epoch())
    assert task["attempts"] == 1 and task["replay_reason"] == "encoder cache restored"
