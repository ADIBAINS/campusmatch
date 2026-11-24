from secrets import token_urlsafe

from fastapi.testclient import TestClient
from sqlalchemy import select

from campusmatch.api.main import create_app
from campusmatch.channels.telegram import TelegramConfig
from campusmatch.db.schema import auth_accounts, auth_sessions

HEADERS = {"X-CampusMatch": "1"}
CREDENTIALS = {"username": "student_28", "password": token_urlsafe(24)}


def test_account_promotes_guest_and_reissues_revocable_browser_credentials(
    seeded, settings
):
    app = create_app(settings, seeded, telegram=TelegramConfig(mode="off"))
    owner = TestClient(app, headers=HEADERS)
    stranger = TestClient(app, headers=HEADERS)
    assert owner.post("/v1/sessions").status_code == 201
    guest_cookie = owner.cookies.get("campusmatch")
    conversation = owner.post("/v1/conversations").json()["id"]
    assert (
        owner.put("/v1/me/jobs/A/feedback", json={"state": "saved"}).status_code == 200
    )

    registered = owner.post("/v1/account/register", json=CREDENTIALS)
    assert registered.status_code == 201
    assert "HttpOnly" in registered.headers["set-cookie"]
    assert owner.cookies.get("campusmatch") != guest_cookie
    assert owner.get("/v1/account").json()["conversations"][0]["id"] == conversation
    assert owner.get(f"/v1/conversations/{conversation}").status_code == 200
    assert stranger.get(f"/v1/conversations/{conversation}").status_code == 401

    stranger.cookies.set("campusmatch", guest_cookie)
    assert stranger.get(f"/v1/conversations/{conversation}").status_code == 401
    assert (
        stranger.post(
            "/v1/account/login", json=CREDENTIALS | {"password": token_urlsafe(24)}
        ).status_code
        == 401
    )
    assert stranger.post("/v1/account/login", json=CREDENTIALS).status_code == 200
    assert stranger.get(f"/v1/conversations/{conversation}").status_code == 200
    assert stranger.get("/v1/me/jobs").json()["cards"][0]["id"] == "A"

    revoked_cookie = owner.cookies.get("campusmatch")
    assert owner.post("/v1/account/logout").status_code == 204
    owner.cookies.set("campusmatch", revoked_cookie)
    assert owner.get("/v1/account").json() == {"username": None}
    assert stranger.get("/v1/account").json()["username"] == CREDENTIALS["username"]
    with seeded.connect() as connection:
        assert revoked_cookie.split(".")[0] not in list(
            connection.scalars(select(auth_sessions.c.id))
        )
        stored = connection.scalar(select(auth_accounts.c.password_hash))
        assert len(stored) == 97 and CREDENTIALS["password"] not in stored

    assert owner.post("/v1/account/login", json=CREDENTIALS).status_code == 200
    replacement = token_urlsafe(24)
    assert (
        stranger.put(
            "/v1/account/password",
            json={
                "current_password": CREDENTIALS["password"],
                "new_password": replacement,
            },
        ).status_code
        == 204
    )
    assert owner.get("/v1/account").json() == {"username": None}
    assert stranger.get("/v1/account").json()["username"] == CREDENTIALS["username"]
    assert owner.post("/v1/account/login", json=CREDENTIALS).status_code == 401
    assert (
        owner.post(
            "/v1/account/login", json=CREDENTIALS | {"password": replacement}
        ).status_code
        == 200
    )
    assert stranger.delete("/v1/me").status_code == 204
    assert (
        owner.post(
            "/v1/account/login", json=CREDENTIALS | {"password": replacement}
        ).status_code
        == 401
    )


def test_auth_input_redaction_csrf_and_attempt_limit(seeded, settings):
    app = create_app(settings, seeded, telegram=TelegramConfig(mode="off"))
    browser = TestClient(app, headers=HEADERS)
    rejected = browser.post(
        "/v1/account/register", json=CREDENTIALS | {"password": "short"}
    )
    assert rejected.status_code == 422 and '"short"' not in rejected.text
    assert (
        browser.post(
            "/v1/account/register",
            json=CREDENTIALS,
            headers={"Origin": "https://example.org"},
        ).status_code
        == 403
    )
    assert (
        browser.post(
            "/v1/account/register", json=CREDENTIALS | {"password": "a" * 4500}
        ).status_code
        == 413
    )
    for _ in range(10):
        assert browser.post("/v1/account/login", json=CREDENTIALS).status_code == 401
    limited = browser.post("/v1/account/login", json=CREDENTIALS)
    assert limited.status_code == 429 and int(limited.headers["retry-after"]) > 0
