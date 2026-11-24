from argparse import ArgumentParser
from dataclasses import replace
from itertools import count
import json
import logging
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import sleep
from uuid import uuid4

from sqlalchemy.exc import SQLAlchemyError

from campusmatch.cli import migrate
from campusmatch.db.core import make_engine
from campusmatch.ingest.fixtures import seed
from campusmatch.logging import configure_logging
from campusmatch.settings import Settings

from .bot import TelegramBot
from .messages import parts
from .telegram import TelegramConfig, TelegramError, TelegramTransport, polling
from .transport import CliSimulatorTransport


def simulate(settings, config, transport):
    with TemporaryDirectory(prefix="campusmatch-bot-") as temporary:
        url = f"sqlite:///{Path(temporary) / 'fixture.db'}"
        settings = replace(
            settings,
            database_url=url,
            data_mode="fixture",
            agent_mode="fixture",
            embedding_mode="off",
            ranker="keyword",
            secure_cookie=False,
        )
        engine = make_engine(url)
        try:
            migrate(engine)
            seed(engine)
            bot = TelegramBot(engine, settings, config, transport)
            user = {"id": 1, "is_bot": False}
            chat = {"id": 1, "type": "private"}
            for update_id, line in zip(count(1), transport.stdin):
                message = line.strip()
                if not message:
                    continue
                if message.startswith("/tap "):
                    update = {
                        "update_id": update_id,
                        "callback_query": {
                            "id": str(update_id),
                            "data": message.split(maxsplit=1)[1],
                            "from": user,
                            "message": {
                                "chat": chat,
                                "message_id": transport.last_message or 1,
                            },
                        },
                    }
                elif message.startswith("{"):
                    try:
                        update = json.loads(message)
                    except ValueError:
                        transport.emit({"notice": "Invalid Update JSON."})
                        continue
                else:
                    update = {
                        "update_id": update_id,
                        "message": {
                            "message_id": update_id,
                            "from": user,
                            "chat": chat,
                            "text": message,
                        },
                    }
                bot.enqueue(update)
                while bot.work_once():
                    pass
        finally:
            engine.dispose()


def smoke():
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    target = os.getenv("TELEGRAM_TEST_CHAT_ID", "")
    if not token or not target:
        print("PENDING: telegram token")
        return
    if not target.isascii() or not target.isdecimal() or not 0 < int(target) < 2**52:
        raise ValueError("TELEGRAM_TEST_CHAT_ID must be a positive private chat ID")
    transport = TelegramTransport(token)
    for attempt in range(2):
        try:
            transport.send(
                int(target), parts("CampusMatch Telegram delivery smoke test.")[0]
            )
            print("Telegram live delivery smoke passed.")
            return
        except TelegramError as error:
            if error.status != 429 or attempt:
                raise
            sleep(error.retry_after)


def main():
    parser = ArgumentParser(description="CampusMatch Telegram channel")
    parser.add_argument("command", choices=("simulate", "poll", "webhook", "smoke"))
    command = parser.parse_args().command
    configure_logging()
    try:
        if command == "smoke":
            smoke()
            return
        config = TelegramConfig()
        if command == "simulate":
            simulate(
                Settings(),
                replace(
                    config, mode="fake", token="", secret="", allowed_ids=frozenset()
                ),
                CliSimulatorTransport(sys.stdin, sys.stdout),
            )
            return
        transport = TelegramTransport(config.token)
        if command == "webhook":
            if config.mode != "webhook":
                raise ValueError("Set TELEGRAM_MODE=webhook")
            if (
                transport.register(os.getenv("TELEGRAM_WEBHOOK_URL", ""), config.secret)
                is not True
            ):
                raise ValueError("Telegram did not confirm registration")
            print("Telegram webhook registered.")
            return
        if config.mode != "polling":
            raise ValueError("Set TELEGRAM_MODE=polling")
        settings = Settings()
        engine = make_engine(settings.database_url)
        try:
            polling(TelegramBot(engine, settings, config, transport), transport)
        finally:
            engine.dispose()
    except (TelegramError, ValueError) as error:
        sys.exit(str(error))
    except SQLAlchemyError as error:
        logging.getLogger("campusmatch.telegram").error(
            "telegram_database_error",
            extra={"trace_id": uuid4().hex, "error_type": type(error).__name__},
        )
        sys.exit("Telegram database temporarily unavailable.")


if __name__ == "__main__":
    main()
