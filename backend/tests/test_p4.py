from dataclasses import replace

import httpx2
from sqlalchemy import insert, update

from campusmatch.db.core import epoch
from campusmatch.db.schema import jobs, link_checks, sources
from campusmatch.ingest.greenhouse import normalize_job
from campusmatch.ingest.link_checks import observe
from campusmatch.ingest.store import upsert_job
from campusmatch.ingest.worker import work
from campusmatch.search.contracts import Criteria
from campusmatch.search.repository import job_details
from campusmatch.search.service import diversify, search
from evals.verification import measure


def test_verification_reasons_do_not_exclude_an_open_fixture_posting(seeded, settings):
    now = epoch(settings.search_time())
    with seeded.begin() as connection:
        connection.execute(insert(link_checks).values(
            job_id="A", revision=1, status="dead", checked_at=now,
        ))
        cards, _, _ = search(connection, settings, None, Criteria(query="backend"))
        selected = next(card for card in cards if card["id"] == "A")
        assert selected["verification_status"] == "suspect"
        assert any("404 or 410" in reason for reason in selected["verification_reasons"])
        assert selected["status"] == "open"

        connection.execute(update(jobs).where(jobs.c.id == "A").values(last_seen=0))
        stale = job_details(connection, settings, None, "A")
        assert "Source verification is overdue." in stale["verification_reasons"]
        cards, _, _ = search(connection, settings, None, Criteria(query="backend"))
        assert not any(card["id"] == "A" for card in cards)


def test_link_checks_use_provider_identity_and_ignore_redirects(database, settings):
    board = "campus"
    now = epoch()
    with database.begin() as connection:
        connection.execute(insert(sources).values(
            id="gh:campus", provider="greenhouse", board=board, mode="live", created_at=now,
        ))
        for identifier, url in (
            (1, "https://job-boards.greenhouse.io/campus/jobs/1?ref=example"),
            (2, "https://job-boards.greenhouse.io/another/jobs/2"),
            (3, "https://job-boards.greenhouse.io/campus/jobs/3"),
        ):
            posting = normalize_job(board, {
                "id": identifier, "title": "Backend intern",
                "absolute_url": url, "content": "<p>Internship using Python.</p>",
            })
            upsert_job(connection, "gh:campus", posting, now)
    observed = []

    def remote(request):
        observed.append((request.method, str(request.url)))
        if request.url.path.endswith("/1"):
            return httpx2.Response(200)
        return httpx2.Response(302, headers={"Location": "https://example.org/"})

    with httpx2.Client(transport=httpx2.MockTransport(remote), follow_redirects=False) as client:
        assert observe(database, replace(settings, boards=(board,)), 5, client=client) == {
            "reachable": 1, "dead": 0, "unknown": 1,
        }
        assert not any(observe(database, replace(settings, boards=(board,)), 5, client=client).values())
    assert observed == [
        ("HEAD", "https://job-boards.greenhouse.io/campus/jobs/1"),
        ("HEAD", "https://job-boards.greenhouse.io/campus/jobs/3"),
    ]


def test_mmr_promotes_distinct_matches_without_dropping_duplicates():
    copy = {"title": "Backend Engineer Intern", "text": "Build Python services with Postgres."}
    rows = {
        "A": copy, "B": copy,
        "C": {"title": "UI Accessibility Internship", "text": "Review keyboard navigation."},
    }
    assert diversify(list("ABC"), rows, {"A": 1, "B": 0.98, "C": 0.85}) == list("ACB")


def test_worker_triggers_daily_digest_in_fixture_mode(seeded, settings, monkeypatch):
    runs = []
    monkeypatch.setattr("campusmatch.ingest.worker.generate", lambda *args: runs.append(args) or 0)
    work(seeded, settings, once=True)
    assert runs == [(seeded, settings)]


def test_verification_measurement_counts_the_confusion_matrix():
    rows = [
        {"verification_score": score, "label": label}
        for score, label in [(75, "unreliable"), (50, "legitimate"), (25, "unreliable"), (0, "legitimate")]
    ]
    result = measure(rows, 50)
    assert result["precision"] == result["recall"] == 0.5
    assert sum(value for key, value in result.items() if key.startswith(("true_", "false_"))) == 4
