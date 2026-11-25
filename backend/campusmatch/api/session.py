import hashlib
import hmac
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import case, delete, insert, select, update

from campusmatch.db.core import epoch
from campusmatch.db.schema import auth_accounts, auth_sessions, sessions

COOKIE = "campusmatch"
MAX_AGE = 7 * 24 * 3600
RATE_LIMIT = 90
PERSISTENT_OWNER = 2**62


def signature(settings, value):
    return hmac.new(
        settings.secret.encode(), value.encode(), hashlib.sha256
    ).hexdigest()


def protect(settings, request):
    origin = request.headers.get("origin")
    allowed = (settings.origin, *settings.origin_aliases)
    if (origin and origin not in allowed) or request.headers.get(
        "sec-fetch-site"
    ) == "cross-site":
        raise HTTPException(403, "Cross-site write blocked")
    if not origin and request.headers.get("x-campusmatch") != "1":
        raise HTTPException(403, "Write requires application request header")


def session_id(settings, request):
    token = request.cookies.get(COOKIE, "")
    identifier, _, tag = token.partition(".")
    if (
        (len(identifier) == 32 or (len(identifier) == 33 and identifier.startswith("a")))
        and len(tag) == 64
        and tag.isascii()
        and hmac.compare_digest(tag, signature(settings, identifier))
    ):
        return identifier
    return None


def account_owner(identifier, now):
    return (
        select(auth_accounts.c.owner)
        .join(auth_sessions, auth_sessions.c.account_id == auth_accounts.c.account_id)
        .where(auth_sessions.c.id == identifier, auth_sessions.c.expires_at > now)
        .scalar_subquery()
    )


def find_owner(engine, settings, request, *, required=True, charge=False):
    identifier = session_id(settings, request)
    if identifier:
        now = epoch()
        owner = account_owner(identifier, now) if len(identifier) == 33 else identifier
        valid = (sessions.c.id == owner) & (sessions.c.expires_at > now)
        if len(identifier) == 32:
            # A guest cookie issued before registration must never authenticate the account.
            valid &= sessions.c.expires_at < PERSISTENT_OWNER
        if charge:
            reset = sessions.c.rate_window <= now - 60
            with engine.begin() as connection:
                resolved = connection.scalar(
                    update(sessions)
                    .where(
                        valid,
                        (sessions.c.rate_count < RATE_LIMIT) | reset,
                    )
                    .values(
                        rate_window=case((reset, now), else_=sessions.c.rate_window),
                        rate_count=case((reset, 1), else_=sessions.c.rate_count + 1),
                    )
                    .returning(sessions.c.id)
                )
                if resolved:
                    return resolved
                if connection.scalar(select(sessions.c.id).where(valid)):
                    raise HTTPException(
                        429, "Session rate limit reached", headers={"Retry-After": "60"}
                    )
        else:
            with engine.connect() as connection:
                resolved = connection.scalar(select(sessions.c.id).where(valid))
                if resolved:
                    return resolved
    if required:
        raise HTTPException(401, "Start a session first")
    return None


def create_guest(connection, now):
    owner = uuid4().hex
    connection.execute(
        insert(sessions).values(
            id=owner, expires_at=now + MAX_AGE, rate_window=now, rate_count=0
        )
    )
    return owner


def set_session_cookie(settings, response, identifier):
    response.set_cookie(
        COOKIE,
        f"{identifier}.{signature(settings, identifier)}",
        max_age=MAX_AGE,
        httponly=True,
        secure=settings.secure_cookie,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(settings, response):
    response.delete_cookie(COOKIE, path="/", secure=settings.secure_cookie, httponly=True, samesite="lax")


def start_session(engine, settings, request, response):
    protect(settings, request)
    if find_owner(engine, settings, request, required=False):
        return
    now = epoch()
    with engine.begin() as connection:
        connection.execute(delete(sessions).where(sessions.c.expires_at <= now))
        identifier = create_guest(connection, now)
    set_session_cookie(settings, response, identifier)
