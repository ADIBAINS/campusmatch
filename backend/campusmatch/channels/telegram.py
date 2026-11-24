from dataclasses import dataclass, field
import json
import logging
import os
import re
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

logger = logging.getLogger("campusmatch.telegram")
UPDATE_TYPES = ["message", "callback_query"]
CALLBACK_BYTES = 64
SECRET_PATTERN = r"[A-Za-z0-9_-]{1,256}"


@dataclass(frozen=True)
class TelegramConfig:
    mode: str = field(default_factory=lambda: os.getenv("TELEGRAM_MODE", "off"))
    token: str = field(
        default_factory=lambda: os.getenv("TELEGRAM_BOT_TOKEN", ""), repr=False
    )
    secret: str = field(
        default_factory=lambda: os.getenv("TELEGRAM_WEBHOOK_SECRET", ""), repr=False
    )
    allowed_ids: frozenset[int] = field(
        default_factory=lambda: frozenset(
            int(value)
            for value in os.getenv("TELEGRAM_ALLOWED_USER_IDS", "").split(",")
            if value.strip()
        )
    )
    max_turns: int = field(
        default_factory=lambda: int(os.getenv("TELEGRAM_MAX_TURNS_PER_DAY", "30"))
    )

    def __post_init__(self):
        if self.mode not in {"off", "fake", "polling", "webhook"}:
            raise ValueError("TELEGRAM_MODE must be off, fake, polling or webhook")
        if self.max_turns < 1:
            raise ValueError("TELEGRAM_MAX_TURNS_PER_DAY must be positive")
        if self.mode == "webhook" and not re.fullmatch(SECRET_PATTERN, self.secret):
            raise ValueError("Set a valid TELEGRAM_WEBHOOK_SECRET for webhook mode")


class TelegramError(Exception):
    def __init__(self, status, retry_after=0):
        self.status = status
        self.retry_after = retry_after
        super().__init__(f"Telegram request failed ({status})")


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class TelegramTransport:
    def __init__(self, token, *, opener=None):
        if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
            raise ValueError("Set a valid TELEGRAM_BOT_TOKEN")
        self._url = f"https://api.telegram.org/bot{token}/"
        self._opener = opener or build_opener(ProxyHandler({}), NoRedirects())

    def call(self, method, payload, *, timeout=8):
        # urllib does not emit request URLs, which contain the bot token.
        req = Request(
            self._url + method,
            json.dumps(payload).encode(),
            {"Content-Type": "application/json"},
        )
        status = 0
        try:
            with self._opener.open(req, timeout=timeout) as response:
                data = json.load(response)
                status = response.status
        except HTTPError as error:
            status = error.code
            with error:
                try:
                    data = json.load(error)
                except (ValueError, OSError):
                    data = {}
        except (URLError, OSError, ValueError):
            raise TelegramError(0) from None
        if isinstance(data, dict) and data.get("ok") is True and 200 <= status < 300:
            return data.get("result")
        if not isinstance(data, dict):
            data = {}
        code = data.get("error_code", status)
        code = code if type(code) is int else status
        params = data.get("parameters") or {}
        retry = params.get("retry_after") if isinstance(params, dict) else None
        raise TelegramError(
            code, retry if type(retry) is int and retry > 0 else 1
        ) from None

    def send(self, chat_id, part):
        payload = {
            "chat_id": chat_id,
            "parse_mode": "HTML",
            "text": part["text"],
            "link_preview_options": {"is_disabled": True},
            "reply_markup": {"inline_keyboard": part.get("buttons", [])},
        }
        if "edit" in part:
            payload["message_id"] = part["edit"]
            self.call("editMessageText", payload)
        else:
            self.call("sendMessage", payload)

    def typing(self, chat_id):
        self.call("sendChatAction", {"chat_id": chat_id, "action": "typing"}, timeout=3)

    def answer(self, callback_id, text=""):
        self.call(
            "answerCallbackQuery",
            {"callback_query_id": callback_id, "text": text},
            timeout=3,
        )

    def updates(self, offset, *, wait=25):
        return self.call(
            "getUpdates",
            {"offset": offset, "timeout": wait, "allowed_updates": UPDATE_TYPES},
            timeout=wait + 8,
        )

    def register(self, url, secret):
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.fragment
        ):
            raise ValueError("Supply the public HTTPS URL of the Telegram webhook")
        return self.call(
            "setWebhook",
            {
                "url": url,
                "secret_token": secret,
                "allowed_updates": UPDATE_TYPES,
                "max_connections": 4,
            },
        )


def telegram_event(update):
    if not isinstance(update, dict):
        return None
    update_id = update.get("update_id")
    callback = update.get("callback_query")
    if callback is not None and not isinstance(callback, dict):
        return None
    message = callback.get("message") if callback is not None else update.get("message")
    if not isinstance(message, dict):
        return None
    sender = (callback if callback is not None else message).get("from")
    chat = message.get("chat")
    if (
        not isinstance(sender, dict)
        or not isinstance(chat, dict)
        or chat.get("type") != "private"
    ):
        return None
    user_id, chat_id = sender.get("id"), chat.get("id")
    if (
        not all(
            type(value) is int and 0 < value < 2**52
            for value in (update_id, user_id, chat_id)
        )
        or user_id != chat_id
        or sender.get("is_bot")
    ):
        return None
    event = {}
    if callback is not None:
        token, query_id, message_id = (
            callback.get("data"),
            callback.get("id"),
            message.get("message_id"),
        )
        if (
            not isinstance(token, str)
            or not token.isascii()
            or not 0 < len(token) <= CALLBACK_BYTES
            or not isinstance(query_id, str)
            or not 0 < len(query_id) <= 128
            or type(message_id) is not int
            or not 0 < message_id < 2**52
        ):
            return None
        event = {"token": token, "callback": query_id, "edit": message_id}
    elif isinstance(message.get("text"), str) and message["text"].strip():
        value = message["text"].strip()
        event = {"text": value} if len(value) <= 2000 else {"too_long": True}
    return (update_id, user_id, chat_id, event) if event else None


def polling(bot, transport):
    offset = None
    while True:
        while bot.work_once():
            pass
        try:
            updates = transport.updates(offset, wait=1 if bot.has_pending() else 25)
        except TelegramError as error:
            if error.status in {401, 403, 409}:
                raise
            logger.warning(
                "telegram_poll_retry", extra={"error_type": type(error).__name__}
            )
            sleep(error.retry_after if error.status == 429 else 2)
            continue
        for update in updates:
            bot.enqueue(update)
            offset = update["update_id"] + 1
