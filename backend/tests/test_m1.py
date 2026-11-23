from fastapi.testclient import TestClient
import pytest
from sqlalchemy import insert, update

from campusmatch.api.main import create_app
from campusmatch.db.core import epoch
from campusmatch.db.schema import feedback, jobs, sessions
from campusmatch.ingest.fixtures import close_fixture_e
from campusmatch.search.contracts import Criteria
from campusmatch.search.service import search


NCR = {"mode": "office", "city": "Delhi NCR"}
REMOTE = {"mode": "remote", "country": "IN"}
CRITERIA = {
    "role": "backend",
    "query": "backend",
    "graduation_year": 2028,
    "locations": [NCR, REMOTE],
}


@pytest.mark.parametrize(
    "changes,expected",
    [
        ({"locations": [NCR]}, "ADE"),
        ({"pay_policy": "confirmed_paid"}, "ABE"),
        ({"pay_policy": "confirmed_paid", "explicit_eligibility": True}, "AE"),
        (
            {
                "pay_policy": "confirmed_paid",
                "explicit_eligibility": True,
                "locations": [REMOTE],
            },
            "",
        ),
        ({"locations": [REMOTE]}, "BF"),
        ({"locations": [REMOTE], "pay_policy": "confirmed_paid"}, "B"),
        ({"graduation_year": 2027}, "BF"),
        ({"minimum_pay": {"amount": 20000, "currency": "INR", "period": "month"}}, "A"),
        ({"minimum_pay": {"amount": 20000, "currency": "INR", "period": "year"}}, ""),
        ({"query": "golang"}, "B"),
        ({"query": "postgres"}, "AE"),
        ({"required_skills": ["C++"]}, ""),
    ],
)
def test_direct_api_eligibility(seeded, settings, changes, expected):
    with TestClient(
        create_app(settings, seeded), headers={"x-campusmatch": "1"}
    ) as client:
        response = client.post("/v1/search", json={"criteria": CRITERIA | changes})
    assert response.status_code == 200, response.text
    assert {job["id"] for job in response.json()["cards"]} == set(expected)


def test_hidden_stale_and_closed_in_sql(seeded, settings):
    now = epoch(settings.search_time())
    with seeded.begin() as connection:
        connection.execute(
            insert(sessions).values(id="owner", expires_at=now + 100, rate_window=now)
        )
        connection.execute(
            insert(feedback).values(
                owner="owner", job_id="A", state="hidden", created_at=now
            )
        )
        connection.execute(
            update(jobs).where(jobs.c.id == "B").values(last_seen=now - 49 * 3600)
        )
    close_fixture_e(seeded)
    criteria = Criteria.model_validate(CRITERIA | {"pay_policy": "confirmed_paid"})
    with seeded.connect() as connection:
        assert search(connection, settings, "owner", criteria)[0] == []
        assert [
            card["id"] for card in search(connection, settings, None, criteria)[0]
        ] == ["A"]
    with TestClient(
        create_app(settings, seeded), headers={"x-campusmatch": "1"}
    ) as client:
        assert client.get("/v1/jobs/E").json()["status"] == "closed"
        assert client.get("/v1/jobs/B").json()["status"] == "unverified"
