import json

import httpx2

from campusmatch.agent.openai import OpenAIAgent
from campusmatch.api.main import create_app
from campusmatch.search.contracts import Criteria
from evals.corpus import read
from evals.ranking import ndcg, recall
from test_m2 import browser, start, turn


def test_corpus_splits_and_metrics():
    queries = read("search-intents")
    assert len(queries) == 40 and len(read("conversations")) == 20
    assert len({query["id"] for query in queries}) == len(queries)
    for query in queries:
        Criteria.model_validate(query["criteria"])
        assert {
            item["split"] for item in queries if item["group"] == query["group"]
        } == {query["split"]}
    assert ndcg({"A": 2, "B": 1}, ["A", "B"]) == 1
    assert 0 < ndcg({"A": 2, "B": 1}, ["B", "A"]) < 1
    assert recall({"A": 2, "B": 1}, ["A", "C"]) == 0.5
    assert ndcg({}, []) is None


def test_process_liveness_and_schema_readiness(settings, tmp_path):
    from dataclasses import replace

    app = create_app(
        replace(settings, database_url=f"sqlite:///{tmp_path / 'unmigrated.db'}")
    )
    with browser(app) as client:
        assert client.get("/v1/health/live").status_code == 200
        assert client.get("/v1/health/ready").status_code == 503
        response = client.post("/v1/search", json={"criteria": {"query": "backend"}})
        assert response.status_code == 503
        assert response.json()["detail"] == "Database temporarily unavailable"


def test_provider_timeout_after_tool_does_not_commit(seeded, settings):
    from dataclasses import replace

    calls = []

    def remote(request):
        body = json.loads(request.content)
        calls.append(body)
        if len(calls) == 2:
            raise httpx2.ReadTimeout("simulated after search")
        return httpx2.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "tool_calls": [
                                {
                                    "id": "a",
                                    "type": "function",
                                    "function": {
                                        "name": "search_jobs",
                                        "arguments": '{"query":"backend"}',
                                    },
                                }
                            ]
                        }
                    }
                ]
            },
        )

    config = replace(settings, agent_mode="openai", api_key="recorded-test")
    agent = OpenAIAgent(
        config, client=httpx2.Client(transport=httpx2.MockTransport(remote))
    )
    with browser(create_app(config, seeded, agent)) as client:
        cid = start(client)
        assert turn(client, cid, 0, "backend").status_code == 503
        assert client.get(f"/v1/conversations/{cid}").json()["state_version"] == 0


def test_missing_encoder_leaves_direct_search_available(seeded, settings):
    from dataclasses import replace

    active = replace(settings, ranker="hybrid", embedding_mode="off")
    with browser(create_app(active, seeded)) as client:
        response = client.post("/v1/search", json={"criteria": {"query": "golang"}})
        assert response.status_code == 200
        assert [row["id"] for row in response.json()["cards"]] == ["B"]
        assert response.json()["warnings"]
