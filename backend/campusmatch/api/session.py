import hashlib
import hmac
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import case, delete, insert, select, update

from campusmatch.db.core import epoch
from campusmatch.db.schema import sessions

COOKIE = "campusmatch"
MAX_AGE = 7 * 24 * 3600
RATE_LIMIT = 90


def signature(settings, value):
    return hmac.new(
        settings.secret.encode(), value.encode(), hashlib.sha256
    ).hexdigest()


def protect(settings, request):
    origin = request.headers.get("origin")
    if (origin and origin != settings.origin) or request.headers.get(
        "sec-fetch-site"
    ) == "cross-site":
        raise HTTPException(403, "Cross-site write blocked")
    if not origin and request.headers.get("x-campusmatch") != "1":
        raise HTTPException(403, "Write requires application request header")


def find_owner(engine, settings, request, *, required=True, charge=False):
    token = request.cookies.get(COOKIE, "")
    owner, _, tag = token.partition(".")
    if (
        len(owner) == 32
        and len(tag) == 64
        and tag.isascii()
        and hmac.compare_digest(tag, signature(settings, owner))
    ):
        now = epoch()
        valid = (sessions.c.id == owner) & (sessions.c.expires_at > now)
        if charge:
            reset = sessions.c.rate_window <= now - 60
            with engine.begin() as connection:
                updated = connection.execute(
                    update(sessions)
                    .where(
                        valid,
                        (sessions.c.rate_count < RATE_LIMIT) | reset,
                    )
                    .values(
                        rate_window=case((reset, now), else_=sessions.c.rate_window),
                        rate_count=case((reset, 1), else_=sessions.c.rate_count + 1),
                    )
                )
                if updated.rowcount:
                    return owner
                if connection.scalar(select(sessions.c.id).where(valid)):
                    raise HTTPException(
                        429, "Session rate limit reached", headers={"Retry-After": "60"}
                    )
        else:
            with engine.connect() as connection:
                if connection.scalar(select(sessions.c.id).where(valid)):
                    return owner
    if required:
        raise HTTPException(401, "Start a session first")
    return None


def start_session(engine, settings, request, response):
    protect(settings, request)
    owner = find_owner(engine, settings, request, required=False)
    if owner:
        return
    owner, now = uuid4().hex, epoch()
    with engine.begin() as connection:
        connection.execute(delete(sessions).where(sessions.c.expires_at <= now))
        connection.execute(
            insert(sessions).values(
                id=owner, expires_at=now + MAX_AGE, rate_window=now, rate_count=0
            )
        )
    response.set_cookie(
        COOKIE,
        f"{owner}.{signature(settings, owner)}",
        max_age=MAX_AGE,
        httponly=True,
        secure=settings.secure_cookie,
        samesite="lax",
        path="/",
    )
