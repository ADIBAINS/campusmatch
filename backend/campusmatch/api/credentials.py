import hashlib
import hmac
from ipaddress import ip_address, ip_network
import json
import re
import secrets
from threading import BoundedSemaphore
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import delete, insert, select, update

from campusmatch.api.accounts import upsert
from campusmatch.api.session import (
    MAX_AGE,
    PERSISTENT_OWNER,
    clear_session_cookie,
    create_guest,
    session_id,
    set_session_cookie,
    signature,
)
from campusmatch.db.core import write_transaction, epoch
from campusmatch.db.schema import auth_accounts, auth_attempts, auth_sessions, sessions

USERNAME = re.compile(r"[a-z0-9][a-z0-9_-]{2,31}", re.ASCII)
EMAIL = re.compile(
    r"[A-Z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?"
    r"(?:\.[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?)+",
    re.IGNORECASE | re.ASCII,
)
WINDOW = 600
HASH_SLOTS = BoundedSemaphore(2)


async def read_password_payload(request):
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 4096:
            raise HTTPException(413, "Account request is too large")
        body.extend(chunk)
    try:
        data = json.loads(body)
        if not isinstance(data, dict):
            raise ValueError
    except (ValueError, RecursionError):
        raise HTTPException(422, "Enter valid account details") from None
    return data


def password_from(data, field):
    try:
        password = data[field]
        if not isinstance(password, str):
            raise ValueError
        length = len(password.encode())
    except (KeyError, ValueError):
        raise HTTPException(422, "Enter a valid password") from None
    if len(password) < 12 or length > 256:
        raise HTTPException(
            422, "Use a password of at least 12 characters and at most 256 bytes"
        )
    return password


def credentials_from(data):
    username = data.get("username")
    email = data.get("email")
    identifier = email if email is not None else username
    if not isinstance(identifier, str):
        raise HTTPException(422, "Enter a valid account identifier and password")
    identifier = identifier.strip().lower()
    if email is not None:
        if len(identifier) > 254 or not EMAIL.fullmatch(identifier):
            raise HTTPException(422, "Enter a valid email address and password")
    elif not USERNAME.fullmatch(identifier):
        raise HTTPException(
            422, "Use 3–32 letters, digits, dashes or underscores for your username"
        )
    return identifier, password_from(data, "password")


async def read_credentials(request):
    return credentials_from(await read_password_payload(request))


def client_address(request, settings):
    peer = request.client.host if request.client else ""
    try:
        address = ip_address(peer.split("%", 1)[0])
    except ValueError:
        return "unknown"
    trusted = tuple(ip_network(value, strict=False) for value in settings.trusted_proxies)
    if not any(address in network for network in trusted):
        return address.compressed

    forwarded = request.headers.get("x-forwarded-for", "").split(",")
    if not forwarded or len(forwarded) > 10:
        return address.compressed
    try:
        chain = [ip_address(value.strip().split("%", 1)[0]) for value in forwarded]
    except ValueError:
        return address.compressed
    resolved = address
    for candidate in reversed(chain):
        if not any(resolved in network for network in trusted):
            break
        resolved = candidate
    return resolved.compressed


def charge_attempt(engine, settings, identity, request):
    window = epoch() // WINDOW
    # Store a keyed digest so mistyped usernames are not kept in the throttle table.
    named = signature(settings, "auth-account:" + identity)
    client = signature(settings, "auth-client:" + client_address(request, settings))
    with engine.begin() as connection:
        connection.execute(
            delete(auth_attempts).where(auth_attempts.c.window < window - 1)
        )
        for bucket, limit in ((named, 10), (client, 30)):
            credited = connection.scalar(
                upsert(connection, auth_attempts)
                .values(bucket=bucket, window=window, count=1)
                .on_conflict_do_update(
                    index_elements=[auth_attempts.c.bucket, auth_attempts.c.window],
                    set_={"count": auth_attempts.c.count + 1},
                    where=auth_attempts.c.count < limit,
                )
                .returning(auth_attempts.c.count)
            )
            if credited is None:
                raise HTTPException(
                    429,
                    "Too many account attempts. Try again later",
                    headers={"Retry-After": str(WINDOW - epoch() % WINDOW)},
                )


def derive(password, salt):
    if not HASH_SLOTS.acquire(timeout=0.25):
        raise HTTPException(
            503, "Sign-in is busy. Try again shortly", headers={"Retry-After": "2"}
        )
    try:
        # OWASP's 32 MiB scrypt configuration keeps the two bounded jobs within the demo host.
        return hashlib.scrypt(
            password.encode(),
            salt=salt,
            n=2**15,
            r=8,
            p=3,
            maxmem=64 * 1024 * 1024,
            dklen=32,
        ).hex()
    finally:
        HASH_SLOTS.release()


def new_hash(password):
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}:{derive(password, salt)}"


def verify_password(password, stored):
    salt, digest = (stored or ("0" * 32 + ":" + "0" * 64)).split(":", 1)
    matches = hmac.compare_digest(derive(password, bytes.fromhex(salt)), digest)
    return bool(stored) and matches


def browser_account(connection, settings, request, *, lock=False):
    identifier = session_id(settings, request)
    if not identifier or len(identifier) != 33:
        return None
    query = (
        select(
            auth_accounts.c.account_id,
            auth_accounts.c.username,
            auth_accounts.c.email,
            auth_accounts.c.email_verified_at,
            auth_accounts.c.owner,
        )
        .join(auth_sessions, auth_sessions.c.account_id == auth_accounts.c.account_id)
        .where(auth_sessions.c.id == identifier, auth_sessions.c.expires_at > epoch())
    )
    if lock:
        query = query.with_for_update(of=auth_accounts)
    return connection.execute(query).mappings().one_or_none()


def authenticate(engine, settings, request, response, username, password, register):
    charge_attempt(engine, settings, username, request)
    now = epoch()
    if register:
        encoded = new_hash(password)
        with write_transaction(engine) as connection:
            if browser_account(connection, settings, request):
                raise HTTPException(409, "Sign out before creating another account")
            guest = session_id(settings, request)
            # Lock and promote only an active, still-anonymous browser owner.
            owner = (
                connection.scalar(
                    select(sessions.c.id)
                    .where(
                        sessions.c.id == guest,
                        sessions.c.expires_at > now,
                        sessions.c.expires_at < PERSISTENT_OWNER,
                    )
                    .with_for_update()
                )
                if guest and len(guest) == 32
                else None
            )
            owner = owner or create_guest(connection, now)
            inserted = connection.scalar(
                upsert(connection, auth_accounts)
                .values(
                    account_id=uuid4().hex,
                    username=username,
                    owner=owner,
                    password_hash=encoded,
                )
                .on_conflict_do_nothing()
                .returning(auth_accounts.c.account_id)
            )
            if inserted is None:
                raise HTTPException(409, "That username is unavailable")
            connection.execute(
                update(sessions)
                .where(sessions.c.id == owner)
                .values(expires_at=PERSISTENT_OWNER)
            )
            account_id = inserted
            open_browser_session(connection, settings, request, response, account_id, now)
    else:
        with engine.connect() as connection:
            account = connection.execute(
                select(
                    auth_accounts.c.account_id,
                    auth_accounts.c.password_hash,
                    auth_accounts.c.email_verified_at,
                ).where(
                    auth_accounts.c.email == username
                    if "@" in username
                    else auth_accounts.c.username == username
                )
            ).mappings().one_or_none()
        record = (
            account["password_hash"]
            if account and ("@" not in username or account["email_verified_at"] is not None)
            else None
        )
        if not verify_password(password, record):
            raise HTTPException(401, "Username or password is incorrect")
        with write_transaction(engine) as connection:
            # Recheck the account still exists if deleted while hashing.
            if (
                connection.scalar(
                    select(auth_accounts.c.account_id)
                    .where(
                        auth_accounts.c.account_id == account["account_id"],
                        auth_accounts.c.password_hash == account["password_hash"],
                    )
                    .with_for_update()
                )
                is None
            ):
                raise HTTPException(401, "Username or password is incorrect")
            account_id = account["account_id"]
            open_browser_session(connection, settings, request, response, account_id, now)
    return {"account_id": account_id, "username": username}


def change_password(engine, settings, request, response, current, replacement):
    with engine.connect() as connection:
        account = browser_account(connection, settings, request)
        if not account:
            raise HTTPException(401, "Sign in first")
        account_id = account["account_id"]
        record = connection.scalar(
            select(auth_accounts.c.password_hash).where(
                auth_accounts.c.account_id == account_id
            )
        )
    charge_attempt(engine, settings, account_id, request)
    if not verify_password(current, record):
        raise HTTPException(401, "Current password is incorrect")
    if current == replacement:
        raise HTTPException(422, "Choose a different password")
    encoded = new_hash(replacement)
    with write_transaction(engine) as connection:
        account = browser_account(connection, settings, request, lock=True)
        if not account or account["account_id"] != account_id:
            raise HTTPException(401, "Sign in first")
        changed = connection.scalar(
            update(auth_accounts)
            .where(
                auth_accounts.c.account_id == account_id,
                auth_accounts.c.password_hash == record,
            )
            .values(password_hash=encoded)
            .returning(auth_accounts.c.account_id)
        )
        if not changed:
            raise HTTPException(409, "Account credentials changed. Try again")
        connection.execute(
            delete(auth_sessions).where(auth_sessions.c.account_id == account_id)
        )
        open_browser_session(connection, settings, request, response, account_id, epoch())


def open_browser_session(connection, settings, request, response, account_id, now):
    identifier = "a" + uuid4().hex
    old = session_id(settings, request)
    connection.execute(
        delete(auth_sessions).where(
            (auth_sessions.c.expires_at <= now) | (auth_sessions.c.id == old)
        )
    )
    connection.execute(
        insert(auth_sessions).values(
            id=identifier, account_id=account_id, expires_at=now + MAX_AGE
        )
    )
    set_session_cookie(settings, response, identifier)


def logout(engine, settings, request, response):
    identifier = session_id(settings, request)
    if identifier and len(identifier) == 33:
        with engine.begin() as connection:
            connection.execute(
                delete(auth_sessions).where(auth_sessions.c.id == identifier)
            )
    clear_session_cookie(settings, response)
