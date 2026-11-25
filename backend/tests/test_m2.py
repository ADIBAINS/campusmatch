import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier, Event
from uuid import uuid4

from fastapi.testclient import TestClient
import httpx2
import pytest
from sqlalchemy import select, update

from campusmatch.agent.fixture import FixtureAgent, RecordedAgent
from campusmatch.agent.openai import OpenAIAgent, ProviderUnavailable
from campusmatch.api.main import create_app
from campusmatch.db.core import epoch
from campusmatch.db.schema import conversations, sessions, turns
from campusmatch.ingest.fixtures import close_fixture_e
from campusmatch.settings import ROOT

HEADERS = {"x-campusmatch": "1"}
CASES = json.loads((ROOT / "evals/corpora/conversations.json").read_text())


def browser(app):
    return TestClient(app, headers=HEADERS)


def start(client):
    response = client.post("/v1/sessions")
    assert response.status_code == 201
    assert "httponly" in response.headers["set-cookie"].lower()
    return client.post("/v1/conversations").json()["id"]


def turn(client, conversation, version, message, request_id=None):
    return client.post(
        f"/v1/conversations/{conversation}/turns",
        json={
            "expected_version": version,
            "message": message,
            "client_request_id": request_id or uuid4().hex,
        },
    )


@pytest.mark.parametrize(
    "case", [case for case in CASES if "steps" in case], ids=lambda case: case["id"]
)
def test_golden_conversation(seeded, settings, case):
    with browser(create_app(settings, seeded)) as client:
        conversation = start(client)
        version = 0
        for step in case["steps"]:
            if step.get("event") == "close_e":
                close_fixture_e(seeded)
                continue
            response = turn(client, conversation, version, step["message"])
            if step.get("not_found"):
                assert response.status_code == 404
                continue
            assert response.status_code == 200, response.text
            data = response.json()
            version += 1
            assert data["state_version"] == version
            if "ids" in step:
                assert {job["id"] for job in data["cards"]} == set(step["ids"])
            if step.get("pin"):
                with seeded.begin() as connection:
                    connection.execute(
                        update(turns)
                        .where(turns.c.id == data["id"])
                        .values(displayed=step["pin"])
                    )
            if step.get("clarify"):
                assert data["operation"] == "clarify"
                assert data["text"].count("?") == 1
            if "tool" in step:
                assert data["operation"] == step["tool"]
            if "position" in step:
                assert data["previous_result_reference"]["position"] == step["position"]
            if "job" in step:
                assert data["previous_result_reference"]["job_id"] == step["job"]
            if "eligibility" in step:
                assert step["eligibility"] in data["text"]
            if "status" in step:
                assert data["cards"][0]["status"] == step["status"]
            if "patch" in step:
                trace = client.get(
                    f"/v1/conversations/{conversation}/traces/{data['trace_id']}"
                ).json()
                assert [(p["op"], p["field"]) for p in trace["patch"]] == [
                    tuple(p) for p in step["patch"]
                ]
            if step["message"] == "Actually, remote only." and case["id"] == "demo":
                state = data["filter_chips"]
                assert (
                    state["explicit_eligibility"] and state["graduation_year"] == 2028
                )
                assert state["preferred_skills"] == ["go", "sql"]
                assert state["pay_policy"] == "confirmed_paid"
                assert [(p["mode"], p["country"]) for p in state["locations"]] == [
                    ("remote", "IN")
                ]


def test_retry_replays_before_version_and_checks_payload(seeded, settings):
    with browser(create_app(settings, seeded)) as client:
        cid = start(client)
        original = turn(client, cid, 0, "backend", "stable")
        assert original.status_code == 200
        replay = turn(client, cid, 0, "backend", "stable")
        assert replay.json() == original.json()
        assert turn(client, cid, 1, "compare", "stable").status_code == 409
        assert client.get(f"/v1/conversations/{cid}").json()["state_version"] == 1


def test_owner_isolation_feedback_profile_and_delete(seeded, settings):
    with (
        browser(create_app(settings, seeded)) as a,
        browser(create_app(settings, seeded)) as b,
    ):
        one, two = start(a), start(b)
        first = turn(a, one, 0, "backend").json()
        assert b.get(f"/v1/conversations/{one}").status_code == 404
        assert turn(b, one, 1, "anything").status_code == 404
        assert (
            b.get(f"/v1/conversations/{one}/traces/{first['trace_id']}").status_code
            == 404
        )
        for _ in range(2):
            assert (
                a.put(
                    "/v1/me/jobs/A/feedback",
                    json={"state": "hidden", "reason": "too_senior"},
                ).status_code
                == 200
            )
        assert {c["id"] for c in turn(a, one, 1, "backend").json()["cards"]} == set(
            "BCDEFG"
        )
        assert {c["id"] for c in turn(b, two, 0, "backend").json()["cards"]} == set(
            "ABCDEFG"
        )
        profile = {"preferences": {"role": "backend"}}
        assert (
            a.put("/v1/me/profile", json=profile | {"consent": False}).status_code
            == 422
        )
        assert (
            a.put("/v1/me/profile", json=profile | {"consent": True}).status_code == 200
        )
        assert a.post("/v1/conversations").json()["filter_chips"]["role"] == "backend"
        assert a.delete("/v1/me").status_code == 204
        assert a.get(f"/v1/conversations/{one}").status_code == 401
        assert b.get(f"/v1/conversations/{two}").status_code == 200
        with seeded.connect() as connection:
            assert (
                connection.scalar(
                    select(conversations.c.id).where(conversations.c.id == one)
                )
                is None
            )


def test_foreign_turn_reference_rejected(seeded, settings):
    with browser(create_app(settings, seeded)) as a:
        one = start(a)
        history = turn(a, one, 0, "backend").json()
    foreign = RecordedAgent(
        [("get_job_details", {"turn_id": history["id"], "position": 1})]
    )
    with browser(create_app(settings, seeded, foreign)) as b:
        two = start(b)
        assert turn(b, two, 0, "foreign result").status_code == 404


def test_two_concurrent_turns_one_commit(seeded, settings):
    barrier = Barrier(2, timeout=8)

    class Concurrent(FixtureAgent):
        def run(self, *args):
            barrier.wait()
            return super().run(*args)

    with (
        browser(create_app(settings, seeded, Concurrent())) as client,
        ThreadPoolExecutor(2) as pool,
    ):
        cid = start(client)
        requests = [
            pool.submit(turn, client, cid, 0, "backend", key)
            for key in ("first", "second")
        ]
        assert sorted(future.result().status_code for future in requests) == [200, 409]
        assert len(client.get(f"/v1/conversations/{cid}").json()["turns"]) == 1


def test_duplicate_in_progress_and_abandoned_recovery(seeded, settings):
    entered, done = Event(), Event()

    class Wait(FixtureAgent):
        def run(self, message, criteria, history, execute):
            if not entered.is_set():
                entered.set()
                assert done.wait(8)
            return super().run(message, criteria, history, execute)

    with (
        browser(create_app(settings, seeded, Wait())) as client,
        ThreadPoolExecutor(1) as pool,
    ):
        cid = start(client)
        first = pool.submit(turn, client, cid, 0, "backend", "lease")
        assert entered.wait(8)
        in_progress = turn(client, cid, 0, "backend", "lease")
        assert in_progress.status_code == 409 and in_progress.headers["retry-after"]
        with seeded.begin() as connection:
            connection.execute(
                update(turns)
                .where(turns.c.client_request_id == "lease")
                .values(lease_until=epoch() - 1)
            )
        try:
            assert turn(client, cid, 0, "backend", "lease").status_code == 200
        finally:
            done.set()
        assert first.result().status_code == 409


def test_timeout_preserves_state_and_direct_search(seeded, settings):
    agent = RecordedAgent(
        [
            ("search_jobs", {"query": "backend"}),
            ProviderUnavailable("Assistant timed out"),
            (
                "search_jobs",
                {
                    "patch": [
                        {"op": "set", "field": "pay_policy", "value": "confirmed_paid"}
                    ]
                },
            ),
        ]
    )
    with browser(create_app(settings, seeded, agent)) as client:
        cid = start(client)
        assert turn(client, cid, 0, "backend").status_code == 200
        failure = turn(client, cid, 1, "paid only", "retry")
        assert failure.status_code == 503 and failure.headers["retry-after"]
        assert client.get(f"/v1/conversations/{cid}").json()["state_version"] == 1
        assert (
            client.post("/v1/search", json={"criteria": {"query": "Go"}}).status_code
            == 200
        )
        assert turn(client, cid, 1, "paid only", "retry").status_code == 200


def test_native_tool_round_trip_and_unsupported_claim_repair(seeded, settings):
    requests = []
    bad = {
        "claims": [
            {
                "job_id": "B",
                "revision": 1,
                "field": "pay",
                "quote": "B pays ₹700,000 per month.",
            }
        ]
    }

    def mock(request):
        body = json.loads(request.content)
        requests.append(body)
        if len(requests) == 1:
            message = {
                "tool_calls": [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {
                            "name": "search_jobs",
                            "arguments": json.dumps({"query": "golang"}),
                        },
                    }
                ]
            }
        else:
            assert body["messages"][3]["tool_call_id"] == "call_1"
            data = json.loads(body["messages"][3]["content"])
            assert data["cards"][0]["id"] == "B" and data["cards"][0]["unknowns"]
            message = {"content": json.dumps(bad)}
        return httpx2.Response(200, json={"choices": [{"message": message}]})

    config = replace(settings, agent_mode="openai", api_key="recorded-test")
    agent = OpenAIAgent(
        config, client=httpx2.Client(transport=httpx2.MockTransport(mock))
    )
    with browser(create_app(config, seeded, agent)) as client:
        result = turn(client, start(client), 0, "Find Go jobs").json()
        assert len(requests) == 3
        assert result["warnings"] and "700,000" not in json.dumps(result)
        assert result["cards"][0]["pay"] == "Paid · amount undisclosed"


def test_csrf_and_bounded_session(seeded, settings):
    with browser(create_app(settings, seeded)) as client:
        cid = start(client)
        assert (
            client.post(
                "/v1/conversations", headers={"origin": "https://evil.example"}
            ).status_code
            == 403
        )
        with seeded.begin() as connection:
            connection.execute(update(sessions).values(rate_count=90))
        assert turn(client, cid, 0, "backend").status_code == 429
        with seeded.begin() as connection:
            connection.execute(update(sessions).values(expires_at=0))
        assert client.get(f"/v1/conversations/{cid}").status_code == 401


def test_write_origins_accept_explicit_aliases_and_reject_cross_site(seeded, settings):
    primary = "https://campusmatch.example.org"
    alias = "https://careers.example.org"
    config = replace(settings, origin=primary, origin_aliases=(alias,))
    with browser(create_app(config, seeded)) as client:
        for origin in (primary, alias):
            response = client.post(
                "/v1/sessions", headers={"origin": origin, "sec-fetch-site": "same-origin"},
            )
            assert response.status_code == 201
            response = client.post(
                "/v1/conversations", headers={"origin": origin, "sec-fetch-site": "same-origin"},
            )
            assert response.status_code == 201
        for origin in (f"{alias}.evil.example", f"{alias}/", "null"):
            assert client.post("/v1/sessions", headers={"origin": origin}).status_code == 403
        assert client.post(
            "/v1/sessions", headers={"origin": alias, "sec-fetch-site": "cross-site"},
        ).status_code == 403


@pytest.mark.parametrize("alias", ["null", "https://*.example.org", "https://site.example.org/path"])
def test_invalid_write_origin_alias_fails_configuration(settings, alias):
    with pytest.raises(ValueError, match="PUBLIC_ORIGIN_ALIASES"):
        replace(settings, origin_aliases=(alias,))
