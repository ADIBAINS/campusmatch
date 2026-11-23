from campusmatch.api.main import create_app
from campusmatch.digests import generate
from test_m2 import browser, start


def test_daily_digest_opt_in_is_idempotent_and_owned(seeded, settings):
    app = create_app(settings, seeded)
    a, b = browser(app), browser(app)
    start(a)
    start(b)
    profile = {"consent": True, "preferences": {"query": "backend"}}
    assert a.put("/v1/me/profile", json=profile).is_success
    assert generate(seeded, settings) == 0
    assert a.put("/v1/me/profile", json=profile | {"digest_enabled": True}).is_success
    assert generate(seeded, settings) == 1
    assert generate(seeded, settings) == 0
    assert "example.org" in a.get("/v1/me/inbox").text
    assert "No current matches" in b.get("/v1/me/inbox").text
    assert a.put("/v1/me/profile", json=profile | {"digest_enabled": False}).is_success
    assert "No current matches" in a.get("/v1/me/inbox").text
