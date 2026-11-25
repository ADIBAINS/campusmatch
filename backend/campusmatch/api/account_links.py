import hashlib
import re
import secrets

from sqlalchemy import delete, select, update

from campusmatch.api.accounts import delete_owner, upsert
from campusmatch.db.schema import (
    auth_accounts,
    channel_callbacks,
    channel_identities,
    conversations,
    digests,
    feedback,
    profiles,
    telegram_links,
)

LINK_MAX_AGE = 600
LINK_CODE = re.compile(r"[A-Za-z0-9_-]{32}", re.ASCII)


def link_hash(code):
    return (
        hashlib.sha256(code.encode("ascii")).hexdigest()
        if LINK_CODE.fullmatch(code)
        else ""
    )


def issue_link(connection, account, now):
    code = secrets.token_urlsafe(24)
    values = {"code_hash": link_hash(code), "expires_at": now + LINK_MAX_AGE}
    connection.execute(
        upsert(connection, telegram_links)
        .values(account_id=account["account_id"], **values)
        .on_conflict_do_update(index_elements=[telegram_links.c.account_id], set_=values)
    )
    return {"code": code, "expires_in": LINK_MAX_AGE}


def eligible_account(connection, telegram_owner, code_hash, now, *, lock=False):
    if not code_hash or connection.scalar(
        select(auth_accounts.c.account_id).where(auth_accounts.c.owner == telegram_owner)
    ):
        return None
    query = (
        select(
            auth_accounts.c.account_id,
            auth_accounts.c.username,
            auth_accounts.c.email,
            auth_accounts.c.owner,
        )
        .join(telegram_links, telegram_links.c.account_id == auth_accounts.c.account_id)
        .where(
            telegram_links.c.code_hash == code_hash, telegram_links.c.expires_at > now
        )
    )
    account = (
        connection.execute(query.with_for_update(of=auth_accounts) if lock else query)
        .mappings()
        .one_or_none()
    )
    if account and connection.scalar(
        select(channel_identities.c.owner_id).where(
            channel_identities.c.owner_id == account["owner"]
        )
    ):
        return None
    return account


def attach_telegram(connection, telegram_owner, code_hash, now):
    # Called while the Telegram identity is locked by the durable worker.
    account = eligible_account(connection, telegram_owner, code_hash, now, lock=True)
    if account is None:
        return False
    consumed = connection.scalar(
        delete(telegram_links)
        .where(
            telegram_links.c.account_id == account["account_id"],
            telegram_links.c.code_hash == code_hash,
            telegram_links.c.expires_at > now,
        )
        .returning(telegram_links.c.account_id)
    )
    if consumed is None:
        return False

    # Retain Telegram's owner so its conversation, pending updates and callback tokens keep
    # their foreign keys. Move the browser's data and repoint its authenticated sessions.
    web_owner = account["owner"]
    connection.execute(
        update(conversations)
        .where(conversations.c.owner == web_owner)
        .values(owner=telegram_owner)
    )
    merge_owner_rows(connection, profiles, web_owner, telegram_owner, ["owner"])
    merge_owner_rows(
        connection, digests, web_owner, telegram_owner, ["owner", "day", "mode"]
    )
    merge_owner_rows(
        connection, feedback, web_owner, telegram_owner, ["owner", "job_id"]
    )
    # Earlier delete confirmations covered the Telegram guest only.
    connection.execute(
        delete(channel_callbacks).where(
            channel_callbacks.c.owner_id == telegram_owner,
            channel_callbacks.c.action["kind"].as_string().in_(["delete", "cancel"]),
        )
    )
    connection.execute(
        update(auth_accounts)
        .where(auth_accounts.c.account_id == consumed)
        .values(owner=telegram_owner)
    )
    delete_owner(connection, web_owner)
    return True


def merge_owner_rows(connection, table, previous, current, keys):
    for row in connection.execute(
        select(table).where(table.c.owner == previous)
    ).mappings():
        values = dict(row) | {"owner": current}
        connection.execute(
            upsert(connection, table)
            .values(**values)
            .on_conflict_do_update(
                index_elements=keys,
                set_={key: value for key, value in values.items() if key not in keys},
            )
        )
