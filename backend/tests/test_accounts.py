from dataclasses import replace
from secrets import token_urlsafe
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from time import sleep

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select
from starlette.requests import Request

from campusmatch.api.credentials import charge_attempt, client_address, derive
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


def test_search_history_paginates_and_owner_scopes_rename_and_delete(seeded, settings):
    app = create_app(settings, seeded, telegram=TelegramConfig(mode="off"))
    owner = TestClient(app, headers=HEADERS)
    stranger = TestClient(app, headers=HEADERS)
    assert owner.post("/v1/sessions").status_code == 201
    assert stranger.post("/v1/sessions").status_code == 201
    conversation_ids = [owner.post("/v1/conversations").json()["id"] for _ in range(3)]

    first = owner.get("/v1/me/history?limit=2").json()
    second = owner.get(f"/v1/me/history?limit=2&offset={first['next_offset']}").json()
    assert len(first["items"]) == 2
    assert first["next_offset"] == 2
    assert len(second["items"]) == 1
    assert second["next_offset"] is None
    assert {item["id"] for item in first["items"] + second["items"]} == set(conversation_ids)

    target = conversation_ids[0]
    assert owner.put(
        f"/v1/conversations/{target}/label", json={"label": "   "}
    ).status_code == 422
    assert owner.put(
        f"/v1/conversations/{target}/label",
        json={"label": "Blocked write"},
        headers={"X-CampusMatch": "1", "Origin": "https://example.org"},
    ).status_code == 403
    renamed = owner.put(
        f"/v1/conversations/{target}/label",
        json={"label": "Backend internships"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["label"] == "Backend internships"
    assert any(
        item["id"] == target and item["label"] == "Backend internships"
        for item in owner.get("/v1/me/history").json()["items"]
    )

    assert stranger.put(
        f"/v1/conversations/{target}/label", json={"label": "Not mine"}
    ).status_code == 404
    assert stranger.delete(f"/v1/conversations/{target}").status_code == 404
    assert target not in {
        item["id"] for item in stranger.get("/v1/me/history").json()["items"]
    }
    assert owner.delete(f"/v1/conversations/{target}").status_code == 204
    assert target not in {
        item["id"] for item in owner.get("/v1/me/history").json()["items"]
    }


def test_auth_throttles_are_per_account_and_client_and_ignore_untrusted_forwarded_ip(
    seeded, settings
):
    settings = replace(settings, trusted_proxies=("10.0.0.0/8",))
    direct = Request(
        {
            "type": "http",
            "method": "POST",
            "scheme": "http",
            "path": "/v1/account/login",
            "query_string": b"",
            "headers": [(b"x-forwarded-for", b"203.0.113.8")],
            "client": ("198.51.100.4", 1234),
            "server": ("localhost", 8000),
        }
    )
    proxied = Request(
        {
            "type": "http",
            "method": "POST",
            "scheme": "http",
            "path": "/v1/account/login",
            "query_string": b"",
            "headers": [(b"x-forwarded-for", b"203.0.113.8, 10.1.1.2")],
            "client": ("10.1.1.1", 1234),
            "server": ("localhost", 8000),
        }
    )
    assert client_address(direct, settings) == "198.51.100.4"
    assert client_address(proxied, settings) == "203.0.113.8"

    for _ in range(10):
        charge_attempt(seeded, settings, "account-one", direct)
    with pytest.raises(HTTPException) as limited_account:
        charge_attempt(seeded, settings, "account-one", direct)
    assert limited_account.value.status_code == 429
    for number in range(20):
        charge_attempt(seeded, settings, f"account-{number}", direct)
    with pytest.raises(HTTPException) as limited_client:
        charge_attempt(seeded, settings, "account-last", direct)
    assert limited_client.value.status_code == 429


def test_account_sessions_and_data_export_are_owner_scoped(seeded, settings):
    app = create_app(settings, seeded, telegram=TelegramConfig(mode="off"))
    first = TestClient(app, headers=HEADERS)
    second = TestClient(app, headers=HEADERS)
    first.post("/v1/sessions")
    second.post("/v1/sessions")
    first_search = first.post("/v1/conversations").json()["id"]
    second_search = second.post("/v1/conversations").json()["id"]
    first_credentials = {"username": "first_student", "password": token_urlsafe(24)}
    second_credentials = {"username": "second_student", "password": token_urlsafe(24)}
    assert first.post("/v1/account/register", json=first_credentials).status_code == 201
    assert second.post("/v1/account/register", json=second_credentials).status_code == 201

    first_device = TestClient(app, headers=HEADERS)
    assert first_device.post("/v1/account/login", json=first_credentials).status_code == 200
    first_sessions = first.get("/v1/account/sessions").json()["items"]
    second_sessions = second.get("/v1/account/sessions").json()["items"]
    assert len(first_sessions) == 2
    assert len(second_sessions) == 1
    assert first.delete(
        f"/v1/account/sessions/{second_sessions[0]['id']}"
    ).status_code == 404

    first_export = first.get("/v1/me/export").json()
    second_export = second.get("/v1/me/export").json()
    assert first_export["provenance"] == "human"
    assert [item["id"] for item in first_export["searches"]] == [first_search]
    assert [item["id"] for item in second_export["searches"]] == [second_search]
    assert first.delete("/v1/account/sessions").json()["revoked"] == 1
    assert first.get("/v1/account/sessions").json()["items"] == [
        next(item for item in first_sessions if item["current"])
    ]
    assert second.get("/v1/account/sessions").json()["items"][0]["id"] == second_sessions[0]["id"]


def test_password_hashing_concurrency_stays_bounded(monkeypatch):
    lock = Lock()
    active = 0
    maximum = 0

    def slow_hash(*args, **kwargs):
        nonlocal active, maximum
        with lock:
            active += 1
            maximum = max(maximum, active)
        sleep(0.45)
        with lock:
            active -= 1
        return b"\x00" * 32

    monkeypatch.setattr("campusmatch.api.credentials.hashlib.scrypt", slow_hash)

    def work():
        try:
            derive("password", b"x" * 16)
            return None
        except HTTPException as error:
            return error.status_code

    with ThreadPoolExecutor(max_workers=3) as executor:
        results = list(executor.map(lambda _: work(), range(3)))
    assert maximum == 2
    assert results.count(503) == 1
    assert results.count(None) == 2
