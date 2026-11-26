from sqlalchemy import insert

from campusmatch.api.main import create_app
from campusmatch.db.core import epoch
from campusmatch.db.schema import sources
from campusmatch.ingest.greenhouse import normalize_job
from campusmatch.ingest.lever import normalize_lever
from campusmatch.ingest.store import upsert_job
from test_m2 import browser


def test_early_career_uses_verified_placement_and_preserves_batch_rules(database, settings):
    examples = [
        ("a", "Software Engineer Intern", "Bengaluru, India", "Open to the class of 2028."),
        ("b", "Software Engineer Intern", "Pune", "Final year (graduating 2027)."),
        ("c", "New Graduate Software Engineer", "Remote worldwide", "Join our engineering team."),
        ("d", "Software Development Engineer", "Pune", "1–3 years of professional software development experience."),
        ("e", "Software Engineer", "Tokyo, Japan", "We provide visa sponsorship. 2 years of experience."),
        ("f", "Junior Software Engineer", "Tokyo, Japan", "No visa sponsorship available."),
        ("g", "Software Engineer Intern", "Remote: US", "Join our worldwide remote team."),
        ("h", "Junior Software Engineer", "Bengaluru", "4+ years of software engineering experience."),
        ("i", "Junior Software Engineer", "Delhi", "Join our engineering team."),
        ("j", "Software Engineer", "Remote: India", "3 years of experience."),
        ("k", "Marketing Intern", "Pune", "Join our team."),
        ("m", "Software Engineer Intern", "Remote: Europe", "Join our worldwide remote team."),
        ("l", "Software Engineer", "Remote", "2 or more years of experience."),
    ]
    now = epoch(settings.search_time())
    with database.begin() as connection:
        connection.execute(insert(sources).values(
            id="employer", board="employer", provider="greenhouse", mode="fixture",
            enabled=True, created_at=now, last_complete_at=now,
        ))
        for key, title, location, body in examples:
            item = normalize_job("employer", {
                "id": key, "title": title, "location": {"name": location}, "content": body,
                "absolute_url": f"https://careers.example.org/{key}",
            })
            upsert_job(connection, "employer", item, now, enqueue=False)

    with browser(create_app(settings, database)) as client:
        def search(placement, career_stage="all", **filters):
            result = client.post("/v1/search", json={"criteria": {
                "placement": placement, "career_stage": career_stage, **filters,
            }})
            assert result.status_code == 200, result.text
            return {item["id"].rsplit(":", 1)[-1]: item for item in result.json()["cards"]}

        all_roles = search("accessible")
        assert set(all_roles) == {"a", "b", "c", "d", "e", "i", "j"}
        assert set(search("india_onsite", "internship", graduation_year=2028)) == {"a"}
        assert set(search("worldwide", "graduate")) == {"c"}
        assert set(search("india_remote", "junior")) == {"j"}
        assert set(search("relocation", "junior")) == {"e"}
        assert all_roles["e"]["locations"] == [{"mode": "office", "place": "Tokyo"}]
        assert {item["field"]: item["quote"] for item in all_roles["e"]["evidence"]}["relocation"] == "We provide visa sponsorship"
        assert all_roles["d"]["career_stage"] == "junior"


def test_lever_remote_combines_country_and_workplace_type():
    posting = {
        "id": "posting", "text": "Software Engineering Intern", "workplaceType": "remote",
        "hostedUrl": "https://jobs.lever.co/example/posting",
    }
    assert normalize_lever("example", posting | {"categories": {"location": "India"}})["locations"] == [("remote", "IN")]
    assert normalize_lever("example", posting | {"categories": {"location": "Bengaluru"}})["locations"] == []


def test_global_remote_search_separates_workplace_and_applicant_geography(database, settings):
    now = epoch(settings.search_time())
    examples = [
        ("us", "Senior Software Engineer", "United States", "Remote"),
        ("world", "Senior Product Designer", "Worldwide", "Remote"),
        ("unknown", "Senior Operations Lead", "Remote", "Remote"),
        ("hybrid", "Software Engineer Intern", "Bengaluru", "Hybrid"),
    ]
    with database.begin() as connection:
        connection.execute(insert(sources).values(
            id="employer", board="employer", provider="lever", mode="fixture",
            enabled=True, created_at=now, last_complete_at=now,
        ))
        for key, title, place, workplace in examples:
            item = normalize_lever("employer", {
                "id": key, "text": title, "workplaceType": workplace,
                "categories": {"location": place},
                "description": "<p>Remote in India is discussed as an option.</p>" if key == "hybrid" else "",
                "hostedUrl": f"https://jobs.lever.co/employer/{key}",
            })
            upsert_job(connection, "employer", item, now, enqueue=False)

    with browser(create_app(settings, database)) as client:
        def search(**filters):
            response = client.post("/v1/search", json={"criteria": {
                "placement": "remote", "career_stage": "any", **filters,
            }})
            assert response.status_code == 200
            return {card["id"].rsplit(":", 1)[-1]: card for card in response.json()["cards"]}

        all_remote = search()
        assert set(all_remote) == {"us", "world", "unknown"}
        assert "location" in all_remote["unknown"]["unknowns"]
        assert set(search(locations=[{"mode": "remote", "country": "IN"}])) == {"world"}
        assert set(search(locations=[{"mode": "remote", "country": "US"}])) == {"us", "world"}
        assert set(search(locations=[{"mode": "remote", "country": "WORLD"}])) == {"world"}
        assert set(search(placement="hybrid")) == {"hybrid"}
        assert not search(placement="onsite")


def test_browse_pages_past_ranked_search_limit(database, settings):
    now = epoch(settings.search_time())
    with database.begin() as connection:
        connection.execute(insert(sources).values(
            id="browse", board="browse", provider="greenhouse", mode="fixture",
            enabled=True, created_at=now, last_complete_at=now,
        ))
        for index in range(60):
            raw = {
                "id": index, "title": "Senior Platform Engineer",
                "location": {"name": "Remote, Canada; Remote, United Kingdom"},
                "content": "Build infrastructure.",
                "absolute_url": f"https://careers.example.org/{index}",
            }
            job = normalize_job("browse", raw)
            assert job["locations"] == [("remote", "CA"), ("remote", "GB")]
            upsert_job(connection, "browse", job, now, enqueue=False)
    criteria = {
        "career_stage": "any", "placement": "remote",
        "locations": [{"mode": "remote", "country": "CA"}],
    }
    with browser(create_app(settings, database)) as client:
        ids = []
        cursor = None
        for _ in range(4):
            response = client.post("/v1/search?browse=true", json={
                "criteria": criteria, "limit": 17, "cursor": cursor,
            })
            assert response.status_code == 200, response.text
            page = response.json()
            ids.extend(item["id"] for item in page["cards"])
            cursor = page["next_cursor"]
        assert cursor is None
        assert len(ids) == len(set(ids)) == 60
