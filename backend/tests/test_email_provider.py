import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from campusmatch.api.email import (
    EmailDeliveryError,
    ResendEmailProvider,
    link_email,
)
from campusmatch.api.main import create_app
from campusmatch.ingest.worker import work
from campusmatch.search.daily_digest import email_digest_message
from campusmatch.settings import Settings


def test_resend_provider_uses_server_credentials_and_idempotency(monkeypatch):
    requests = []

    class Response:
        status = 202

        def read(self):
            return b'{"id":"email_123"}'

    class Connection:
        def __init__(self, host, timeout):
            assert host == "api.resend.com"
            assert timeout == 10
            self.closed = False

        def request(self, method, path, body, headers):
            requests.append((method, path, json.loads(body), headers))

        def getresponse(self):
            return Response()

        def close(self):
            self.closed = True

    monkeypatch.setattr(
        "campusmatch.api.email.http.client.HTTPSConnection", Connection
    )
    provider = ResendEmailProvider(
        "server-side-test-key", "CampusMatch <jobs@example.com>"
    )
    provider.send(
        "student@example.com",
        link_email(
            "Reset your password",
            'https://campusmatch.example/reset/?token=a"&b',
            "Reset your password",
        ),
        "stable-request-key",
    )

    method, path, payload, headers = requests[0]
    assert (method, path) == ("POST", "/emails")
    assert headers["Authorization"] == "Bearer server-side-test-key"
    assert headers["Idempotency-Key"] == "stable-request-key"
    assert payload["to"] == ["student@example.com"]
    assert payload["from"] == "CampusMatch <jobs@example.com>"
    assert "token=a&quot;&amp;b" in payload["html"]
    assert "token=a\"&b" in payload["text"]
    assert payload["subject"] == "Reset your password"


def test_resend_provider_does_not_expose_provider_error_body(monkeypatch):
    class Response:
        status = 429

        def read(self):
            return b'{"message":"private response detail"}'

    class Connection:
        def __init__(self, host, timeout):
            pass

        def request(self, method, path, body, headers):
            pass

        def getresponse(self):
            return Response()

        def close(self):
            pass

    monkeypatch.setattr(
        "campusmatch.api.email.http.client.HTTPSConnection", Connection
    )
    provider = ResendEmailProvider("server-side-test-key", "jobs@example.com")
    with pytest.raises(EmailDeliveryError, match="HTTP 429") as error:
        provider.send(
            "student@example.com",
            link_email("Verify", "https://example.com", "Verify"),
            "key",
        )
    assert "private response detail" not in str(error.value)
    assert "server-side-test-key" not in str(error.value)


def test_resend_provider_is_enabled_only_with_complete_server_settings(seeded, settings):
    with pytest.raises(ValueError, match="Set both RESEND_API_KEY and RESEND_FROM_EMAIL"):
        Settings(resend_api_key="server-side-test-key", resend_from_email="")

    configured = replace(
        settings,
        resend_api_key="server-side-test-key",
        resend_from_email="CampusMatch <jobs@example.com>",
    )
    with TestClient(create_app(configured, seeded)) as client:
        assert client.get("/v1/health/ready").json()["email_available"] is True


def test_worker_uses_configured_email_provider(monkeypatch, settings, seeded):
    from campusmatch.api.email import FakeEmailProvider

    mail = FakeEmailProvider()
    delivered_with = []
    monkeypatch.setenv("TELEGRAM_MODE", "off")
    monkeypatch.setattr(
        "campusmatch.ingest.worker.email_provider_from_settings",
        lambda config: mail,
    )
    monkeypatch.setattr("campusmatch.ingest.worker.generate", lambda *_: 0)
    monkeypatch.setattr(
        "campusmatch.ingest.worker.send_email_digests",
        lambda _engine, _settings, provider: delivered_with.append(provider),
    )
    monkeypatch.setattr("campusmatch.ingest.worker.embed_once", lambda *_: False)

    work(seeded, settings, once=True)

    assert delivered_with == [mail]


def test_digest_email_contains_roles_and_escapes_listing_text(settings):
    message = email_digest_message(
        [
            {
                "id": "job&1",
                "title": "<script>alert(1)</script>",
                "company": "A & B",
            }
        ],
        settings,
        "https://campusmatch.example/unsubscribe/?token=one",
    )

    assert "<script>" not in message.html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in message.html
    assert "A &amp; B" in message.html
    assert "/search/?job=job%261" in message.html
    assert "unsubscribe/?token=one" in message.html
    assert "<script>alert(1)</script>" in message.text
