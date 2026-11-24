from dataclasses import replace
from copy import deepcopy

from fastapi.testclient import TestClient
import httpx2
import pytest
from sqlalchemy import event
from sqlalchemy.exc import OperationalError

from campusmatch.api.main import create_app
from campusmatch.db.core import make_engine
from campusmatch.db.schema import sources, sync_runs
from campusmatch.ingest.greenhouse import Greenhouse, SourceReadError, run_sync
from evals.ci_gate import RANKERS, verify
from test_m4 import BOARD, FIRST, SECOND


def test_failed_source_keeps_verified_snapshot_and_ui_search(seeded, settings):
    config = replace(settings, boards=(BOARD,))

    def remote(request):
        if request.url.params.get("page"):
            raise httpx2.ReadTimeout("recorded failure on page two")
        return httpx2.Response(200, json={"jobs": [FIRST, SECOND], "meta": {"total": 2}})

    with httpx2.Client(transport=httpx2.MockTransport(remote)) as client:
        provider = Greenhouse(config, client)
        assert run_sync(seeded, config, BOARD, provider=provider)["postings"] == 2

    def partial(request):
        if request.url.params.get("page"):
            raise httpx2.ReadTimeout("recorded failure on page two")
        return httpx2.Response(
            200, json={"jobs": [FIRST], "meta": {"total": 2}},
            headers={"Link": '<?content=true&page=2>; rel="next"'},
        )

    from sqlalchemy import select

    with seeded.connect() as connection:
        previous = connection.scalar(select(sources.c.last_complete_at).where(sources.c.board == BOARD))
    with httpx2.Client(transport=httpx2.MockTransport(partial)) as client:
        with pytest.raises(SourceReadError):
            run_sync(seeded, config, BOARD, provider=Greenhouse(config, client))
    with seeded.connect() as connection:
        assert connection.scalar(select(sources.c.last_complete_at).where(sources.c.board == BOARD)) == previous
        assert set(connection.execute(select(sync_runs.c.outcome, sync_runs.c.complete))) == {
            ("success", True), ("failed", False),
        }

    with TestClient(create_app(settings, seeded), headers={"X-CampusMatch": "1"}) as client:
        assert client.get("/v1/health/ready").status_code == 200
        response = client.post("/v1/search", json={"criteria": {"query": "golang"}})
        assert response.status_code == 200 and [card["id"] for card in response.json()["cards"]] == ["B"]


def test_database_outage_returns_safe_traceable_503(settings):
    engine = make_engine("sqlite:///:memory:")

    @event.listens_for(engine, "do_connect")
    def disconnected(*_):
        raise OperationalError(None, None, RuntimeError("injected private diagnostic"))

    try:
        with TestClient(create_app(settings, engine), headers={"X-CampusMatch": "1"}) as client:
            assert client.get("/v1/health/live").status_code == 200
            assert client.get("/v1/health/ready").status_code == 503
            response = client.post("/v1/search", json={"criteria": {"query": "backend"}})
            assert response.status_code == 503
            assert response.headers["retry-after"] == "2"
            assert response.headers["X-CampusMatch-Trace"]
            assert response.json() == {"detail": "Database temporarily unavailable"}
    finally:
        engine.dispose()


def test_ci_gate_uses_margin_and_rejects_must_pass_failure():
    baseline = {
        "failures": [],
        "behavior": {"failures": []},
        "metadata": {"corpus_hash": "identical", "model_revision": "fixture", "database": "postgresql", "seed": 12345},
        "encoder_mode": "fixture", "judgment_mode": "synthetic",
        "ranking": {"heldout": {ranker: {"ndcg_at_5": 0.75, "heldout_scored": 10} for ranker in RANKERS}},
    }
    changed = deepcopy(baseline)
    changed["ranking"]["heldout"]["hybrid"]["ndcg_at_5"] = 0.73
    verify(baseline, changed, 0.02)
    changed["ranking"]["heldout"]["hybrid"]["ndcg_at_5"] = 0.729
    with pytest.raises(ValueError, match="regressed"):
        verify(baseline, changed, 0.02)
    changed["behavior"]["failures"].append({"case": "must pass"})
    with pytest.raises(ValueError, match="deterministic"):
        verify(baseline, changed, 0.02)
