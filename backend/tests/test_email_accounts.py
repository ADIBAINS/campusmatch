from secrets import token_urlsafe
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient
from sqlalchemy import select

from campusmatch.api.email import FakeEmailProvider
from campusmatch.api.main import create_app
from campusmatch.channels.telegram import TelegramConfig
from campusmatch.db.schema import auth_accounts, auth_tokens
from campusmatch.search.daily_digest import generate, send_email_digests

HEADERS = {"X-CampusMatch": "1"}


def test_email_registration_verification_and_password_reset_are_single_use(
    seeded, settings
):
    mail = FakeEmailProvider()
    app = create_app(
        settings,
        seeded,
        telegram=TelegramConfig(mode="off"),
        email_provider=mail,
    )
    guest = TestClient(app, headers=HEADERS)
    assert guest.post("/v1/sessions").status_code == 201
    conversation_id = guest.post("/v1/conversations").json()["id"]
    assert guest.put(
        "/v1/me/jobs/A/feedback", json={"state": "saved"}
    ).status_code == 200
    password = token_urlsafe(24)
    registered = guest.post(
        "/v1/account/register",
        json={"email": " Student@example.com ", "password": password},
    )
    assert registered.status_code == 202
    assert len(mail.messages) == 1
    assert mail.messages[0]["destination"] == "student@example.com"
    verify_token = parse_qs(urlsplit(mail.messages[0]["link"]).query)["token"][0]
    with seeded.connect() as connection:
        stored = connection.scalar(select(auth_tokens.c.token_hash))
        assert stored != verify_token

    verified = guest.post(
        "/v1/account/email/verify", json={"token": verify_token}
    )
    assert verified.status_code == 200
    account = guest.get("/v1/account").json()
    assert account["email"] == "student@example.com"
    assert account["email_verified"] is True
    assert account["conversations"][0]["id"] == conversation_id
    assert guest.get("/v1/me/jobs").json()["cards"][0]["id"] == "A"
    assert guest.post(
        "/v1/account/email/verify", json={"token": verify_token}
    ).status_code == 400

    other_device = TestClient(app, headers=HEADERS)
    assert other_device.post(
        "/v1/account/login",
        json={"email": "student@example.com", "password": password},
    ).status_code == 200
    known = other_device.post(
        "/v1/account/password/forgot", json={"email": "student@example.com"}
    )
    unknown = other_device.post(
        "/v1/account/password/forgot", json={"email": "nobody@example.com"}
    )
    assert (known.status_code, known.content) == (unknown.status_code, unknown.content)
    assert known.status_code == 202
    reset_token = parse_qs(urlsplit(mail.messages[-1]["link"]).query)["token"][0]
    replacement = token_urlsafe(24)
    assert other_device.post(
        "/v1/account/password/reset",
        json={"token": reset_token, "password": replacement},
    ).status_code == 204
    assert other_device.get("/v1/account").json() == {"username": None}
    assert guest.get("/v1/account").json() == {"username": None}
    assert other_device.post(
        "/v1/account/password/reset",
        json={"token": reset_token, "password": replacement},
    ).status_code == 400
    assert other_device.post(
        "/v1/account/login",
        json={"email": "student@example.com", "password": password},
    ).status_code == 401
    assert other_device.post(
        "/v1/account/login",
        json={"email": "student@example.com", "password": replacement},
    ).status_code == 200


def test_existing_username_account_can_add_and_verify_email(seeded, settings):
    mail = FakeEmailProvider()
    app = create_app(
        settings,
        seeded,
        telegram=TelegramConfig(mode="off"),
        email_provider=mail,
    )
    browser = TestClient(app, headers=HEADERS)
    assert browser.post("/v1/account/register", json={
        "username": "legacy_student",
        "password": token_urlsafe(24),
    }).status_code == 201

    email = "legacy@example.com"
    assert browser.post(
        "/v1/account/email/verification", json={"email": email}
    ).status_code == 202
    assert browser.get("/v1/account").json()["email_verified"] is False
    token = parse_qs(urlsplit(mail.messages[-1]["link"]).query)["token"][0]
    assert browser.post(
        "/v1/account/email/verify", json={"token": token}
    ).status_code == 200
    account = browser.get("/v1/account").json()
    assert account["username"] == "legacy_student"
    assert account["email"] == email
    assert account["email_verified"] is True


def test_email_routes_are_csrf_protected_and_unconfigured_provider_is_explicit(
    seeded, settings
):
    app = create_app(settings, seeded, telegram=TelegramConfig(mode="off"))
    browser = TestClient(app, headers=HEADERS)
    denied = browser.post(
        "/v1/account/register",
        json={"email": "student@example.com", "password": token_urlsafe(24)},
        headers={"X-CampusMatch": "1", "Origin": "https://example.org"},
    )
    assert denied.status_code == 403
    unavailable = browser.post(
        "/v1/account/register",
        json={"email": "student@example.com", "password": token_urlsafe(24)},
    )
    assert unavailable.status_code == 503
    assert "not configured" in unavailable.json()["detail"]


def test_email_digest_is_opt_in_idempotent_and_unsubscribable(seeded, settings):
    mail = FakeEmailProvider()
    app = create_app(
        settings,
        seeded,
        telegram=TelegramConfig(mode="off"),
        email_provider=mail,
    )
    browser = TestClient(app, headers=HEADERS)
    assert browser.post("/v1/sessions").status_code == 201
    assert browser.post(
        "/v1/account/register",
        json={"email": "alerts@example.com", "password": token_urlsafe(24)},
    ).status_code == 202
    verification = parse_qs(urlsplit(mail.messages[-1]["link"]).query)["token"][0]
    assert browser.post(
        "/v1/account/email/verify", json={"token": verification}
    ).status_code == 200
    assert browser.put(
        "/v1/me/profile", json={"consent": True, "preferences": {"query": "backend"}}
    ).status_code == 200
    assert browser.put("/v1/me/digest/email", json={"enabled": True}).json() == {
        "enabled": True
    }

    assert generate(seeded, settings) == 1
    assert send_email_digests(seeded, settings, mail) == 1
    first_delivery = mail.messages[-1]
    assert first_delivery["destination"] == "alerts@example.com"
    assert "New roles match your saved search" in first_delivery["text"]
    assert "View role details" in first_delivery["text"]
    assert "Fixture demo: these listings are fictional." in first_delivery["text"]
    assert "/search/?job=" in first_delivery["html"]
    assert "Turn off email alerts" in first_delivery["html"]
    assert "/unsubscribe/?token=" in first_delivery["html"]
    assert send_email_digests(seeded, settings, mail) == 0
    assert mail.messages.count(first_delivery) == 1

    unsubscribe_token = parse_qs(urlsplit(first_delivery["link"]).query)["token"][0]
    assert browser.post(
        "/v1/account/email-digest/unsubscribe",
        json={"token": unsubscribe_token},
    ).json() == {"unsubscribed": True}
    assert browser.get("/v1/me/digest").json()["email_enabled"] is False
    assert browser.post(
        "/v1/account/email-digest/unsubscribe",
        json={"token": unsubscribe_token},
    ).status_code == 400
