from dataclasses import replace

import pytest

from campusmatch.api.main import create_app
from campusmatch.ingest.fixtures import close_fixture_e
from campusmatch.search.contracts import Criteria
from campusmatch.search.service import serving_ranker
from evals.coverage import measure_coverage
from test_m2 import browser, start, turn


def test_thin_chat_suggestions_preserve_other_filters_and_require_an_explicit_turn(seeded, settings):
    with browser(create_app(settings, seeded)) as client:
        conversation = start(client)
        for version, message in enumerate((
            "I graduate in 2028. Find backend internships in Delhi NCR. I know Go and SQL.",
            "Remote within India works too. Only show confirmed paid roles.",
            "Only roles that explicitly accept my batch.",
        )):
            assert turn(client, conversation, version, message).status_code == 200
        close_fixture_e(seeded)
        response = turn(client, conversation, 3, "Actually, remote only.")
        assert response.status_code == 200
        result = response.json()
        assert result["cards"] == [] and result["filter_chips"]["explicit_eligibility"]
        options = {option["id"]: option for option in result["suggestions"]}
        assert options["allow_unknown_graduation"]["eligible_count"] == 1
        assert options["restore_offices"]["eligible_count"] == 1
        assert "clear_pay" not in options
        recovery = client.post(f"/v1/conversations/{conversation}/turns", json={
            "client_request_id": "try-relaxation", "expected_version": 4,
            "message": "Include unspecified graduation rules",
            "criteria": options["allow_unknown_graduation"]["criteria"],
        }).json()
        assert [card["id"] for card in recovery["cards"]] == ["B"]
        assert recovery["filter_chips"]["pay_policy"] == "confirmed_paid"
        assert recovery["filter_chips"]["graduation_year"] == 2028


def test_why_not_reports_exclusion_and_enforces_conversation_ownership(seeded, settings):
    app = create_app(settings, seeded)
    with browser(app) as owner, browser(app) as stranger:
        conversation = start(owner)
        start(stranger)
        assert turn(owner, conversation, 0, "I graduate in 2028. Only roles that explicitly accept my batch.").status_code == 200
        path = f"/v1/jobs/B/why-not?conversation_id={conversation}"
        assert stranger.get(path).status_code == 404
        body = owner.get(path).json()
        assert not body["eligible"]
        assert any(reason["id"] == "eligibility" and reason["evidence"] == [] for reason in body["reasons"])
        assert owner.get(path.replace("/jobs/B/", "/jobs/missing/")).status_code == 404


@pytest.mark.parametrize("query", ["Go", "golang", "SQL", "C++", "cplusplus", ".NET", "dotnet", "Node.js", "nodejs", "Python"])
def test_auto_ranker_preserves_exact_skill_queries(settings, query):
    live = replace(settings, database_url="postgresql+psycopg://localhost/fixture",
                   data_mode="live", embedding_mode="local", ranker="auto")
    assert serving_ranker(live, Criteria(query=query)) == "keyword"
    assert serving_ranker(live, Criteria(query="backend API internships")) == "hybrid"
    assert serving_ranker(replace(live, embedding_mode="off"), Criteria(query="backend")) == "keyword"
    assert serving_ranker(replace(settings, ranker="auto"), Criteria(query="backend")) == "keyword"


def test_coverage_counts_eligibility_independently_of_query_matching(seeded, settings):
    with seeded.connect() as connection:
        report = measure_coverage(connection, settings, [{
            "id": "unsupported-keyword", "split": "development",
            "criteria": {"query": "unmatchedquery"},
        }])
    assert report["data_mode"] == "fixture"
    assert report["india_eligible"] == 6
    assert report["source_refresh_hours"] == settings.source_refresh_hours
    assert report["source_freshness"][0]["source"] == "fixture-v1"
    assert report["source_freshness"][0]["last_success_age_seconds"] == 0
    assert report["delhi_ncr_office"] == 4
    assert report["intents"][0]["eligible_with_india_default"] == 6
    assert report["intents"][0]["keyword_matches_with_india_default"] == 0
