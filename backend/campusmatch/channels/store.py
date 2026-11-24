from dataclasses import dataclass
from uuid import uuid4

from sqlalchemy import delete, insert, select, update

from campusmatch.api.accounts import upsert
from campusmatch.api.account_links import link_hash
from campusmatch.api.session import PERSISTENT_OWNER
from campusmatch.db.core import write_transaction
from campusmatch.db.schema import channel_identities, channel_updates, sessions, tasks

from .telegram import telegram_event

PROVIDER = "telegram"


@dataclass(frozen=True)
class Receipt:
    queued: bool
    reply: list | None = None


def command_of(event):
    message = event.get("text", "")
    return (
        message.split(maxsplit=1)[0].partition("@")[0].lower()
        if message.startswith("/")
        else ""
    )


def receive(engine, config, update, now):
    parsed = telegram_event(update)
    if (
        parsed
        and config.mode != "off"
        and (not config.allowed_ids or parsed[1] in config.allowed_ids)
    ):
        return enqueue(engine, *parsed, now)
    return None


def identity_for(connection, user_id):
    return (
        connection.execute(
            select(channel_identities)
            .where(
                channel_identities.c.provider == PROVIDER,
                channel_identities.c.external_user_id == user_id,
            )
            .with_for_update()
        )
        .mappings()
        .one_or_none()
    )


def enqueue(engine, update_id, user_id, chat_id, event, now):
    with write_transaction(engine) as connection:
        identity = identity_for(connection, user_id)
        if not identity:
            if command_of(event) != "/start":
                return None
            owner = uuid4().hex
            connection.execute(
                insert(sessions).values(
                    id=owner,
                    expires_at=PERSISTENT_OWNER,
                    rate_window=now,
                    rate_count=0,
                )
            )
            added = connection.execute(
                upsert(connection, channel_identities)
                .values(
                    provider=PROVIDER,
                    external_user_id=user_id,
                    chat_id=chat_id,
                    owner_id=owner,
                    state="awaiting",
                    version=0,
                    send_after_ms=0,
                )
                .on_conflict_do_nothing(
                    index_elements=[
                        channel_identities.c.provider,
                        channel_identities.c.external_user_id,
                    ],
                )
                .returning(channel_identities.c.owner_id)
            ).scalar_one_or_none()
            if added is None:
                connection.execute(delete(sessions).where(sessions.c.id == owner))
            identity = identity_for(connection, user_id)
        if identity["state"] == "blocked" or identity["chat_id"] != chat_id:
            return None
        owner = identity["owner_id"]
        if identity["consent_at"] is None and "text" in event:
            # Keep no pre-consent message content, even when it looks like a command.
            command = command_of(event)
            event = (
                {"text": command}
                if command in {"/start", "/help", "/delete_me"}
                else {}
            )
        elif command_of(event) == "/link":
            parts = event["text"].split(maxsplit=1)
            event = {"text": "/link", "link_hash": link_hash(parts[1]) if len(parts) == 2 else ""}
        added = connection.execute(
            upsert(connection, channel_updates)
            .values(
                id=update_id,
                owner_id=owner,
                event=event,
                next_part=0,
            )
            .on_conflict_do_nothing(index_elements=[channel_updates.c.id])
            .returning(channel_updates.c.id)
        ).scalar_one_or_none()
        if added is None:
            reply = connection.scalar(
                select(channel_updates.c.reply).where(
                    channel_updates.c.id == update_id,
                    channel_updates.c.owner_id == owner,
                )
            )
            return Receipt(queued=False, reply=reply)
        connection.execute(
            insert(tasks).values(
                id=uuid4().hex,
                telegram_update_id=update_id,
                state="pending",
                attempts=0,
                next_attempt=now,
            )
        )
        return Receipt(queued=True)


def save_reply(connection, update_id, reply):
    connection.execute(
        update(channel_updates)
        .where(channel_updates.c.id == update_id)
        .values(reply=reply, event={})
    )
