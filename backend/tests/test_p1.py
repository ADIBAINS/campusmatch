import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, select

from campusmatch.api.main import create_app
from campusmatch.db.schema import feedback, sessions
from campusmatch.ingest.fixtures import close_fixture_e
from campusmatch.search import repository
from campusmatch.search.contracts import Criteria

OFFICE = {"mode": "office", "city": "Delhi NCR"}
REMOTE = {"mode": "remote", "country": "IN"}
INITIAL = {
    "role": "backend",
    "query": "backend",
    "graduation_year": 2028,
    "preferred_skills": ["go", "sql"],
    "locations": [OFFICE],
}


def test_cumulative_search_oracle(seeded, settings):
    with TestClient(create_app(settings, seeded), headers={"x-campusmatch": "1"}) as client:
        def search(criteria, expected):
            response = client.post("/v1/search", json={"criteria": criteria})
            assert response.status_code == 200, response.text
            cards = {card["id"]: card for card in response.json()["cards"]}
            assert set(cards) == set(expected)
            return cards

        for name in ("live", "ready"):
            assert client.get(f"/health/{name}").status_code == 200
        search(INITIAL, "ADE")
        paid = INITIAL | {"locations": [OFFICE, REMOTE], "pay_policy": "confirmed_paid"}
        cards = search(paid, "ABE")
        assert cards["B"]["eligibility"] == "Graduation rule unspecified"
        # Turn three is a reference read. The pinned ordering is tested through chat.
        explicit = paid | {"explicit_eligibility": True}
        search(explicit, "AE")
        close_fixture_e(seeded)
        search(explicit, "A")
        assert client.get("/v1/jobs/E").json()["status"] == "closed"
        search(explicit | {"locations": [REMOTE]}, "")

        assert client.post("/v1/sessions").status_code == 201
        with seeded.begin() as connection:
            owner = connection.scalars(select(sessions.c.id)).one()
            connection.execute(insert(feedback).values(owner=owner, job_id="A", state="hidden", created_at=0))
        search(explicit, "")


@pytest.mark.parametrize("predicate,leaked", [
    ("graduation_allowed", "G"), ("is_fresh", "H"), ("internship_only", "I"),
])
def test_filter_ablation(seeded, settings, monkeypatch, predicate, leaked):
    # Replace one SQL predicate in the test process only. No request can disable it.
    criteria = Criteria.model_validate(INITIAL)
    with seeded.connect() as connection:
        def ids():
            query = repository.eligible(settings, None, criteria)
            return set(connection.scalars(query))
        assert ids() == set("ADE")
        monkeypatch.setattr(repository, predicate, lambda *args: True)
        assert ids() == set("ADE") | {leaked}


def test_min_amount_contract(seeded, settings):
    criteria = INITIAL | {"pay_policy": "min_amount", "locations": [OFFICE, REMOTE]}
    with TestClient(create_app(settings, seeded), headers={"x-campusmatch": "1"}) as client:
        assert client.post("/v1/search", json={"criteria": criteria}).status_code == 422
        terms = {"amount": 20000, "currency": "INR"}
        for period, expected in [("month", {"A"}), ("year", set())]:
            body = criteria | {"minimum_pay": terms | {"period": period}}
            response = client.post("/v1/search", json={"criteria": body})
            assert response.status_code == 200
            assert {card["id"] for card in response.json()["cards"]} == expected
