"""Synthetic Ashby payloads exercise the public-board path without network access."""

from dataclasses import replace

import httpx2
import pytest
from sqlalchemy import select, update

from campusmatch.db.schema import jobs, revisions, sync_runs
from campusmatch.ingest.ashby import Ashby
from campusmatch.ingest.greenhouse import (
    FAILED_SYNC_RETRY_SECONDS,
    SourceReadError,
    run_sync,
)
from campusmatch.ingest.link_checks import observe
from campusmatch.ingest.reparse import reparse_current

BOARD = "synthetic-company"
POSTING = {
    "title": "Backend Engineering Trainee",
    "jobUrl": f"https://jobs.ashbyhq.com/{BOARD}/source-job",
    "location": "Bengaluru",
    "address": {"postalAddress": {"addressCountry": "India"}},
    "secondaryLocations": [{"location": "Delhi NCR"}],
    "descriptionPlain": "Use Python on the backend. We accept students graduating in 2028.",
    "employmentType": "Intern",
    "workplaceType": "Hybrid",
    "isListed": True,
    "publishedAt": "2026-11-20T12:00:00Z",
    "compensation": {"compensationTierSummary": "₹20,000 per month"},
}


def test_import_reparse_probe_and_close_from_complete_snapshots(database, settings):
    config = replace(settings, ashby_boards=(BOARD,))
    state = {"apiVersion": "1", "jobs": [POSTING, {"isListed": False}]}

    def route(request):
        if request.method == "HEAD":
            assert str(request.url) == POSTING["jobUrl"]
            return httpx2.Response(204)
        assert request.url.host == "api.ashbyhq.com"
        assert request.url.params["includeCompensation"] == "true"
        return httpx2.Response(200, json=state)

    with httpx2.Client(transport=httpx2.MockTransport(route)) as client:
        adapter = Ashby(config, client)
        report = run_sync(
            database, config, BOARD, provider=adapter, provider_name="ashby", now=1
        )
        assert report["open_internships"] == 1 and report["known_pay"] == 0
        assert report["known_graduation"] == 1
        assert reparse_current(database, now=2)["errors"] == []
        assert observe(database, config, 1, client=client)["reachable"] == 1

        state["jobs"] = [POSTING, POSTING]
        with pytest.raises(SourceReadError):
            run_sync(
                database, config, BOARD, provider=adapter, provider_name="ashby", now=3
            )
        state["jobs"] = [dict(POSTING, jobUrl="https://example.com/wrong-board/job")]
        with pytest.raises(SourceReadError):
            run_sync(
                database, config, BOARD, provider=adapter, provider_name="ashby", now=4
            )
        with database.connect() as connection:
            assert connection.scalar(select(jobs.c.misses)) == 0
            assert connection.scalar(select(revisions.c.source_created_at)) is None
            board_fields = connection.scalar(select(revisions.c.board_fields))
            assert board_fields["published_at"] == POSTING["publishedAt"]
            assert board_fields["all_locations"] == ["Bengaluru", "Delhi NCR"]
        state["jobs"] = []
        for now in (5, 6):
            run_sync(
                database,
                config,
                BOARD,
                provider=adapter,
                provider_name="ashby",
                now=now,
            )
            with database.connect() as connection:
                assert connection.scalar(select(jobs.c.active)) is (now == 5)
        with database.begin() as connection:
            connection.execute(update(revisions).values(normalizer_version="legacy"))
        assert (
            run_sync(
                database,
                config,
                BOARD,
                provider=adapter,
                provider_name="ashby",
                now=7,
                scheduled=True,
            )
            is None
        )
        with database.connect() as connection:
            assert "failed" in connection.scalars(select(sync_runs.c.outcome)).all()


def test_failed_scheduled_board_read_backs_off(database, settings):
    config = replace(settings, ashby_boards=(BOARD,))
    requests = []

    def unavailable(request):
        requests.append(request)
        return httpx2.Response(429)

    with httpx2.Client(transport=httpx2.MockTransport(unavailable)) as client:
        adapter = Ashby(config, client)
        with pytest.raises(SourceReadError, match="outside ASHBY_BOARDS"):
            adapter.fetch("other-board")
        assert not requests
        with pytest.raises(SourceReadError):
            run_sync(
                database,
                config,
                BOARD,
                provider=adapter,
                provider_name="ashby",
                now=20,
                scheduled=True,
            )
        assert (
            run_sync(
                database,
                config,
                BOARD,
                provider=adapter,
                provider_name="ashby",
                now=21,
                scheduled=True,
            )
            is None
        )
        with pytest.raises(SourceReadError):
            run_sync(
                database,
                config,
                BOARD,
                provider=adapter,
                provider_name="ashby",
                now=20 + FAILED_SYNC_RETRY_SECONDS,
                scheduled=True,
            )
        assert len(requests) == 2


def test_worker_processes_telegram_during_a_board_read(database, settings, monkeypatch):
    from threading import Event
    from types import SimpleNamespace

    from campusmatch.channels import bot, telegram
    from campusmatch.ingest import worker

    started, release = Event(), Event()

    class StopWorker(Exception):
        pass

    def blocked_refresh(engine, config):
        started.set()
        assert release.wait(5)

    def telegram_task():
        assert started.wait(3)
        assert not release.is_set()
        release.set()
        raise StopWorker

    monkeypatch.setattr(worker, "source_network_enabled", lambda: True)
    monkeypatch.setattr(worker, "refresh_boards", blocked_refresh)
    monkeypatch.setattr(
        telegram,
        "TelegramConfig",
        lambda: SimpleNamespace(mode="webhook", token="fixture"),
    )
    monkeypatch.setattr(telegram, "TelegramTransport", lambda _: None)
    monkeypatch.setattr(
        bot, "TelegramBot", lambda *args: SimpleNamespace(work_once=telegram_task)
    )
    config = replace(
        settings,
        data_mode="live",
        database_url="postgresql+psycopg://fixture@localhost/fixture",
    )
    with pytest.raises(StopWorker):
        worker.work(database, config)
