from dataclasses import dataclass, field
import html
import http.client
import json
import logging
from typing import Protocol


@dataclass(frozen=True)
class EmailMessage:
    subject: str
    text: str
    html: str
    link: str | None = None


class EmailProvider(Protocol):
    available: bool

    def send(
        self, destination: str, message: EmailMessage, idempotency_key: str
    ) -> None: ...


class EmailDeliveryError(Exception):
    pass


class UnavailableEmailProvider:
    available = False

    def send(
        self, destination: str, message: EmailMessage, idempotency_key: str
    ) -> None:
        raise EmailDeliveryError("Email delivery is not configured")


class ResendEmailProvider:
    available = True
    endpoint = "api.resend.com"
    timeout_seconds = 10

    def __init__(self, api_key: str, from_address: str):
        if not api_key or "\r" in api_key or "\n" in api_key:
            raise ValueError("RESEND_API_KEY must be a non-empty single-line value")
        if not from_address or "\r" in from_address or "\n" in from_address:
            raise ValueError("RESEND_FROM_EMAIL must be a non-empty single-line value")
        self._api_key = api_key
        self._from_address = from_address

    def send(
        self, destination: str, message: EmailMessage, idempotency_key: str
    ) -> None:
        if (
            not idempotency_key
            or len(idempotency_key) > 256
            or "\r" in idempotency_key
            or "\n" in idempotency_key
        ):
            raise EmailDeliveryError("Invalid email idempotency key")
        payload = json.dumps({
            "from": self._from_address,
            "to": [destination],
            "subject": message.subject,
            "text": message.text,
            "html": message.html,
        })
        connection = http.client.HTTPSConnection(
            self.endpoint, timeout=self.timeout_seconds
        )
        try:
            connection.request(
                "POST",
                "/emails",
                body=payload,
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                    "Idempotency-Key": idempotency_key,
                },
            )
            response = connection.getresponse()
            response.read()
            if not 200 <= response.status < 300:
                raise EmailDeliveryError(
                    f"Email provider returned HTTP {response.status}"
                )
        except EmailDeliveryError:
            raise
        except (http.client.HTTPException, OSError):
            raise EmailDeliveryError("Email delivery request failed") from None
        finally:
            connection.close()


def email_provider_from_settings(settings):
    if settings.resend_api_key and settings.resend_from_email:
        return ResendEmailProvider(
            settings.resend_api_key, settings.resend_from_email
        )
    return UnavailableEmailProvider()


def link_email(subject: str, link: str, action: str) -> EmailMessage:
    safe_link = html.escape(link, quote=True)
    safe_subject = html.escape(subject)
    safe_action = html.escape(action)
    return EmailMessage(
        subject=subject,
        text=f"{subject}\n\n{action}:\n{link}",
        html=(
            f"<p>{safe_subject}</p>"
            f'<p><a href="{safe_link}">{safe_action}</a></p>'
        ),
        link=link,
    )


@dataclass
class FakeEmailProvider:
    available: bool = True
    messages: list[dict[str, str]] = field(default_factory=list)

    def send(
        self, destination: str, message: EmailMessage, idempotency_key: str
    ) -> None:
        if any(message["idempotency_key"] == idempotency_key for message in self.messages):
            return
        record = {
            "destination": destination,
            "subject": message.subject,
            "text": message.text,
            "html": message.html,
            "idempotency_key": idempotency_key,
        }
        if message.link is not None:
            record["link"] = message.link
        self.messages.append(record)
