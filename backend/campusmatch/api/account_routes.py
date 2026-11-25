import hashlib
import logging
import re
import secrets
from fastapi import HTTPException, Path as PathParam, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import delete, insert, select, update
from starlette.concurrency import run_in_threadpool

from campusmatch.api.account_links import issue_link
from campusmatch.api.credentials import (
    authenticate,
    browser_account,
    charge_attempt,
    change_password,
    credentials_from,
    logout,
    new_hash,
    password_from,
    read_credentials,
    read_password_payload,
    open_browser_session,
)
from campusmatch.api.email import EmailDeliveryError, EmailProvider, link_email
from campusmatch.api.accounts import upsert
from campusmatch.api.session import (
    PERSISTENT_OWNER,
    clear_session_cookie,
    create_guest,
    find_owner,
    protect,
    session_id,
)
from campusmatch.db.core import write_transaction, epoch, utc
from campusmatch.db.schema import (
    auth_accounts,
    auth_sessions,
    auth_tokens,
    channel_identities,
    conversations,
    digests,
    feedback,
    profiles,
    sessions,
    turns,
    telegram_links,
)

logger = logging.getLogger("campusmatch.email")
EMAIL_PATTERN = re.compile(
    r"[A-Z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?"
    r"(?:\.[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?)+",
    re.IGNORECASE | re.ASCII,
)
EMAIL_VERIFY_AGE = 3600
PASSWORD_RESET_AGE = 1800


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EmailAddress(RequestModel):
    email: str = Field(min_length=5, max_length=254)

    @field_validator("email")
    @classmethod
    def valid_email(cls, value):
        normalized = value.strip().lower()
        if not EMAIL_PATTERN.fullmatch(normalized):
            raise ValueError("Invalid email address")
        return normalized


class EmailRegistration(EmailAddress):
    password: str

    @field_validator("password")
    @classmethod
    def valid_password(cls, value):
        if len(value) < 12 or len(value.encode()) > 256:
            raise ValueError("Use a password of at least 12 characters and at most 256 bytes")
        return value


class EmailToken(RequestModel):
    token: str = Field(min_length=32, max_length=128)


class PasswordReset(EmailToken):
    password: str

    @field_validator("password")
    @classmethod
    def valid_password(cls, value):
        if len(value) < 12 or len(value.encode()) > 256:
            raise ValueError("Use a password of at least 12 characters and at most 256 bytes")
        return value


class EmailDigestSubscription(RequestModel):
    enabled: bool


def payload_as_from_data(model, data):
    try:
        return model.model_validate(data)
    except ValidationError:
        raise HTTPException(422, "Enter valid account details") from None


async def payload_as(request, model):
    return payload_as_from_data(model, await read_password_payload(request))


def stored_token(settings, token):
    return hashlib.sha256((settings.secret + token).encode()).hexdigest()


def issue_token(connection, settings, account_id, purpose, now, lifetime):
    token = secrets.token_urlsafe(32)
    digest = stored_token(settings, token)
    connection.execute(
        delete(auth_tokens).where(
            auth_tokens.c.account_id == account_id,
            auth_tokens.c.purpose == purpose,
        )
    )
    connection.execute(
        insert(auth_tokens).values(
            token_hash=digest,
            account_id=account_id,
            purpose=purpose,
            expires_at=now + lifetime,
        )
    )
    return token


async def deliver_token(provider, settings, email, purpose, token):
    page = "verify-email" if purpose == "verify" else "reset-password"
    subject = "Verify your CampusMatch email" if purpose == "verify" else "Reset your CampusMatch password"
    link = f"{settings.origin}/{page}/?token={token}"
    action = "Verify your email address" if purpose == "verify" else "Reset your password"
    try:
        await run_in_threadpool(
            provider.send,
            email,
            link_email(subject, link, action),
            stored_token(settings, token),
        )
    except EmailDeliveryError:
        logger.error("email_delivery_failed", extra={"purpose": purpose})


class ConversationLabel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1, max_length=80)

    @field_validator("label")
    @classmethod
    def nonblank_label(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Label cannot be blank")
        return value


def install_accounts(app, engine, settings, telegram, email_provider):
    async def credentials(request, response, *, register, data=None):
        protect(settings, request)
        username, password = (
            credentials_from(data) if data is not None else await read_credentials(request)
        )
        return await run_in_threadpool(
            authenticate,
            engine,
            settings,
            request,
            response,
            username,
            password,
            register,
        )

    @app.post("/v1/account/register", status_code=201)
    async def register(request: Request, response: Response):
        data = await read_password_payload(request)
        if "email" in data:
            payload = payload_as_from_data(EmailRegistration, data)
            protect(settings, request)
            if not email_provider.available:
                raise HTTPException(503, "Email delivery is not configured in this deployment")
            charge_attempt(engine, settings, payload.email, request)
            now = epoch()
            encoded = await run_in_threadpool(new_hash, payload.password)
            token = None
            with write_transaction(engine) as connection:
                existing = connection.scalar(
                    select(auth_accounts.c.account_id).where(
                        auth_accounts.c.email == payload.email
                    )
                )
                if existing is None:
                    browser = browser_account(connection, settings, request)
                    if browser:
                        raise HTTPException(409, "Sign out before creating another account")
                    guest = session_id(settings, request)
                    owner = (
                        connection.scalar(
                            select(sessions.c.id).where(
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
                    account_id = secrets.token_hex(16)
                    created = connection.scalar(
                        upsert(connection, auth_accounts)
                        .values(
                            account_id=account_id,
                            username=None,
                            email=payload.email,
                            email_verified_at=None,
                            owner=owner,
                            password_hash=encoded,
                        )
                        .on_conflict_do_nothing(index_elements=[auth_accounts.c.email])
                        .returning(auth_accounts.c.account_id)
                    )
                    if created:
                        connection.execute(
                            update(sessions)
                            .where(sessions.c.id == owner)
                            .values(expires_at=PERSISTENT_OWNER)
                        )
                        token = issue_token(
                            connection, settings, account_id, "verify", now, EMAIL_VERIFY_AGE
                        )
            if token:
                await deliver_token(email_provider, settings, payload.email, "verify", token)
            return Response(status_code=202)
        return await credentials(request, response, register=True, data=data)

    @app.post("/v1/account/login")
    async def login(request: Request, response: Response):
        return await credentials(request, response, register=False)

    @app.post("/v1/account/email/verification", status_code=202)
    async def email_verification(request: Request):
        protect(settings, request)
        payload = await payload_as(request, EmailAddress)
        if not email_provider.available:
            raise HTTPException(503, "Email delivery is not configured in this deployment")
        with engine.connect() as connection:
            account = browser_account(connection, settings, request)
        if not account:
            raise HTTPException(401, "Sign in first")
        find_owner(engine, settings, request, charge=True)
        now = epoch()
        token = None
        with write_transaction(engine) as connection:
            existing = connection.scalar(
                select(auth_accounts.c.account_id).where(
                    auth_accounts.c.email == payload.email,
                    auth_accounts.c.account_id != account["account_id"],
                )
            )
            if existing is None:
                connection.execute(
                    update(auth_accounts)
                    .where(auth_accounts.c.account_id == account["account_id"])
                    .values(email=payload.email, email_verified_at=None)
                )
                token = issue_token(
                    connection,
                    settings,
                    account["account_id"],
                    "verify",
                    now,
                    EMAIL_VERIFY_AGE,
                )
        if token:
            await deliver_token(email_provider, settings, payload.email, "verify", token)
        return Response(status_code=202)

    @app.post("/v1/account/email/verify")
    async def verify_email(request: Request, response: Response):
        protect(settings, request)
        payload = await payload_as(request, EmailToken)
        now = epoch()
        token_hash = stored_token(settings, payload.token)
        charge_attempt(engine, settings, token_hash, request)
        with engine.connect() as connection:
            account_id = connection.scalar(
                select(auth_tokens.c.account_id).where(
                    auth_tokens.c.token_hash == token_hash,
                    auth_tokens.c.purpose == "verify",
                    auth_tokens.c.expires_at > now,
                )
            )
        if not account_id:
            raise HTTPException(400, "This verification link is invalid or expired")
        with write_transaction(engine) as connection:
            consumed = connection.scalar(
                delete(auth_tokens)
                .where(
                    auth_tokens.c.token_hash == token_hash,
                    auth_tokens.c.purpose == "verify",
                    auth_tokens.c.expires_at > now,
                )
                .returning(auth_tokens.c.account_id)
            )
            if not consumed:
                raise HTTPException(400, "This verification link is invalid or expired")
            verified_account = connection.scalar(
                update(auth_accounts)
                .where(
                    auth_accounts.c.account_id == account_id,
                    auth_accounts.c.email.is_not(None),
                )
                .values(email_verified_at=now)
                .returning(auth_accounts.c.account_id)
            )
            if not verified_account:
                raise HTTPException(400, "This verification link is invalid or expired")
            open_browser_session(
                connection, settings, request, response, account_id, now
            )
        return {"verified": True}

    @app.post("/v1/account/password/forgot", status_code=202)
    async def forgot_password(request: Request):
        protect(settings, request)
        payload = await payload_as(request, EmailAddress)
        charge_attempt(engine, settings, payload.email, request)
        if not email_provider.available:
            raise HTTPException(503, "Email delivery is not configured in this deployment")
        now = epoch()
        token = None
        with write_transaction(engine) as connection:
            account = connection.execute(
                select(auth_accounts.c.account_id, auth_accounts.c.email)
                .where(
                    auth_accounts.c.email == payload.email,
                    auth_accounts.c.email_verified_at.is_not(None),
                )
            ).mappings().one_or_none()
            if account:
                token = issue_token(
                    connection,
                    settings,
                    account["account_id"],
                    "reset",
                    now,
                    PASSWORD_RESET_AGE,
                )
        if token:
            await deliver_token(email_provider, settings, payload.email, "reset", token)
        return Response(status_code=202)

    @app.post("/v1/account/password/reset", status_code=204)
    async def reset_password(request: Request, response: Response):
        protect(settings, request)
        payload = await payload_as(request, PasswordReset)
        now = epoch()
        token_hash = stored_token(settings, payload.token)
        charge_attempt(engine, settings, token_hash, request)
        with engine.connect() as connection:
            account_id = connection.scalar(
                select(auth_tokens.c.account_id).where(
                    auth_tokens.c.token_hash == token_hash,
                    auth_tokens.c.purpose == "reset",
                    auth_tokens.c.expires_at > now,
                )
            )
        if not account_id:
            raise HTTPException(400, "This reset link is invalid or expired")
        encoded = await run_in_threadpool(new_hash, payload.password)
        with write_transaction(engine) as connection:
            consumed = connection.scalar(
                delete(auth_tokens)
                .where(
                    auth_tokens.c.token_hash == token_hash,
                    auth_tokens.c.purpose == "reset",
                    auth_tokens.c.account_id == account_id,
                    auth_tokens.c.expires_at > now,
                )
                .returning(auth_tokens.c.account_id)
            )
            if not consumed:
                raise HTTPException(400, "This reset link is invalid or expired")
            connection.execute(
                update(auth_accounts)
                .where(auth_accounts.c.account_id == account_id)
                .values(password_hash=encoded)
            )
            connection.execute(
                delete(auth_sessions).where(auth_sessions.c.account_id == account_id)
            )
            connection.execute(
                delete(auth_tokens).where(auth_tokens.c.account_id == account_id)
            )
        clear_session_cookie(settings, response)

    @app.put("/v1/me/digest/email")
    async def email_digest_subscription(request: Request):
        protect(settings, request)
        payload = await payload_as(request, EmailDigestSubscription)
        owner = find_owner(engine, settings, request, charge=True)
        if payload.enabled and not email_provider.available:
            raise HTTPException(503, "Email delivery is not configured in this deployment")
        with write_transaction(engine) as connection:
            if payload.enabled:
                account = browser_account(connection, settings, request)
                if not account or account["email_verified_at"] is None:
                    raise HTTPException(409, "Verify an email address before enabling email alerts")
            changed = connection.execute(
                update(profiles)
                .where(profiles.c.owner == owner)
                .values(digest_email=payload.enabled)
            )
            if changed.rowcount != 1:
                raise HTTPException(409, "Save search preferences before enabling email alerts")
        return {"enabled": payload.enabled}

    @app.post("/v1/account/email-digest/unsubscribe")
    async def unsubscribe_email_digest(request: Request):
        protect(settings, request)
        payload = await payload_as(request, EmailToken)
        now = epoch()
        token_hash = stored_token(settings, payload.token)
        charge_attempt(engine, settings, token_hash, request)
        with write_transaction(engine) as connection:
            account_id = connection.scalar(
                delete(auth_tokens)
                .where(
                    auth_tokens.c.token_hash == token_hash,
                    auth_tokens.c.purpose == "digest_unsubscribe",
                    auth_tokens.c.expires_at > now,
                )
                .returning(auth_tokens.c.account_id)
            )
            if not account_id:
                raise HTTPException(400, "This unsubscribe link is invalid or expired")
            owner = connection.scalar(
                select(auth_accounts.c.owner).where(
                    auth_accounts.c.account_id == account_id
                )
            )
            connection.execute(
                update(profiles)
                .where(profiles.c.owner == owner)
                .values(digest_email=False)
            )
        return {"unsubscribed": True}

    @app.post("/v1/account/logout", status_code=204)
    def sign_out(request: Request, response: Response):
        protect(settings, request)
        logout(engine, settings, request, response)

    @app.put("/v1/account/password", status_code=204)
    async def set_password(request: Request, response: Response):
        protect(settings, request)
        data = await read_password_payload(request)
        await run_in_threadpool(
            change_password,
            engine,
            settings,
            request,
            response,
            password_from(data, "current_password"),
            password_from(data, "new_password"),
        )

    @app.get("/v1/account")
    def dashboard(request: Request):
        with engine.connect() as connection:
            account = browser_account(connection, settings, request)
            if not account:
                return {"username": None}
            owner = account["owner"]
            profile = (
                connection.execute(
                    select(
                        profiles.c.preferences,
                        profiles.c.digest_enabled,
                        profiles.c.digest_email,
                    ).where(profiles.c.owner == owner)
                )
                .mappings()
                .one_or_none()
            )
            identity = (
                connection.execute(
                    select(
                        channel_identities.c.conversation_id, channel_identities.c.state
                    ).where(channel_identities.c.owner_id == owner)
                )
                .mappings()
                .one_or_none()
            )
            recent = connection.execute(
                select(
                    conversations.c.id,
                    conversations.c.state,
                    conversations.c.created_at,
                )
                .where(conversations.c.owner == owner)
                .order_by(conversations.c.created_at.desc(), conversations.c.id)
                .limit(20)
            ).mappings()
            return {
                "account_id": account["account_id"],
                "username": account["username"],
                "email": account["email"],
                "email_verified": account["email_verified_at"] is not None,
                "preferences": profile["preferences"] if profile else None,
                "digest_enabled": profile["digest_enabled"] if profile else False,
                "digest_email": profile["digest_email"] if profile else False,
                "telegram": {
                    "available": telegram.mode != "off",
                    "linked": identity is not None,
                    "blocked": identity is not None and identity["state"] == "blocked",
                },
                "conversations": [
                    {
                        "id": row["id"],
                        "label": row["state"].get("label") or row["state"].get("query") or "Internship search",
                        "created_at": utc(row["created_at"]),
                    }
                    for row in recent
                ],
            }

    @app.get("/v1/me/history")
    def search_history(
        request: Request,
        limit: int = Query(default=20, ge=1, le=50),
        offset: int = Query(default=0, ge=0, le=10_000),
    ):
        owner = find_owner(engine, settings, request)
        with engine.connect() as connection:
            rows = connection.execute(
                select(
                    conversations.c.id,
                    conversations.c.state,
                    conversations.c.created_at,
                )
                .where(conversations.c.owner == owner)
                .order_by(conversations.c.created_at.desc(), conversations.c.id)
                .limit(limit + 1)
                .offset(offset)
            ).mappings().all()
        has_more = len(rows) > limit
        items = rows[:limit]
        return {
            "items": [
                {
                    "id": row["id"],
                    "label": row["state"].get("label") or row["state"].get("query") or "Internship search",
                    "created_at": utc(row["created_at"]),
                }
                for row in items
            ],
            "next_offset": offset + limit if has_more else None,
        }

    @app.get("/v1/account/sessions")
    def list_sessions(request: Request):
        with engine.connect() as connection:
            account = browser_account(connection, settings, request)
            if not account:
                raise HTTPException(401, "Sign in first")
            rows = connection.execute(
                select(auth_sessions.c.id, auth_sessions.c.expires_at)
                .where(
                    auth_sessions.c.account_id == account["account_id"],
                    auth_sessions.c.expires_at > epoch(),
                )
                .order_by(auth_sessions.c.expires_at.desc(), auth_sessions.c.id)
            ).mappings()
            current = session_id(settings, request)
            return {
                "items": [
                    {
                        "id": row["id"],
                        "expires_at": utc(row["expires_at"]),
                        "current": row["id"] == current,
                    }
                    for row in rows
                ]
            }

    @app.delete("/v1/account/sessions", status_code=200)
    def revoke_other_sessions(request: Request):
        protect(settings, request)
        find_owner(engine, settings, request, charge=True)
        with write_transaction(engine) as connection:
            account = browser_account(connection, settings, request, lock=True)
            if not account:
                raise HTTPException(401, "Sign in first")
            current = session_id(settings, request)
            result = connection.execute(
                delete(auth_sessions).where(
                    auth_sessions.c.account_id == account["account_id"],
                    auth_sessions.c.id != current,
                )
            )
            return {"revoked": result.rowcount}

    @app.delete("/v1/account/sessions/{target_session_id}", status_code=204)
    def revoke_session(
        request: Request,
        response: Response,
        target_session_id: str = PathParam(
            min_length=33, max_length=33, pattern=r"^a[0-9a-f]{32}$"
        ),
    ):
        protect(settings, request)
        find_owner(engine, settings, request, charge=True)
        current = session_id(settings, request)
        with write_transaction(engine) as connection:
            account = browser_account(connection, settings, request, lock=True)
            if not account:
                raise HTTPException(401, "Sign in first")
            deleted = connection.scalar(
                delete(auth_sessions)
                .where(
                    auth_sessions.c.id == target_session_id,
                    auth_sessions.c.account_id == account["account_id"],
                )
                .returning(auth_sessions.c.id)
            )
            if not deleted:
                raise HTTPException(404, "Session not found")
        if target_session_id == current:
            clear_session_cookie(settings, response)

    @app.get("/v1/me/export")
    def export_data(request: Request):
        owner = find_owner(engine, settings, request)
        with engine.connect() as connection:
            profile = connection.execute(
                select(profiles.c.preferences, profiles.c.consented_at, profiles.c.digest_enabled)
                .where(profiles.c.owner == owner)
            ).mappings().one_or_none()
            account = connection.execute(
                select(
                    auth_accounts.c.username,
                    auth_accounts.c.email,
                    auth_accounts.c.email_verified_at,
                ).where(auth_accounts.c.owner == owner)
            ).mappings().one_or_none()
            searches = connection.execute(
                select(
                    conversations.c.id,
                    conversations.c.state,
                    conversations.c.created_at,
                )
                .where(conversations.c.owner == owner)
                .order_by(conversations.c.created_at, conversations.c.id)
            ).mappings().all()
            decisions = connection.execute(
                select(feedback.c.job_id, feedback.c.state, feedback.c.reason)
                .where(feedback.c.owner == owner)
                .order_by(feedback.c.job_id)
            ).mappings().all()
            telegram = connection.scalar(
                select(channel_identities.c.owner_id).where(
                    channel_identities.c.owner_id == owner
                )
            )
            digest_history = connection.execute(
                select(digests.c.day, digests.c.mode, digests.c.matches)
                .where(digests.c.owner == owner)
                .order_by(digests.c.day)
            ).mappings().all()
            history = []
            for search in searches:
                turns_for_search = connection.execute(
                    select(turns.c.message, turns.c.response, turns.c.version)
                    .where(
                        turns.c.conversation_id == search["id"],
                        turns.c.version.is_not(None),
                    )
                    .order_by(turns.c.version)
                ).mappings().all()
                history.append(
                    {
                        "id": search["id"],
                        "state": search["state"],
                        "created_at": utc(search["created_at"]),
                        "turns": [dict(turn) for turn in turns_for_search],
                    }
                )
        return {
            "provenance": "human",
            "listing_provenance": settings.data_mode,
            "agent_mode": settings.agent_mode,
            "account": dict(account) if account else None,
            "preferences": dict(profile) if profile else None,
            "searches": history,
            "job_decisions": [dict(row) for row in decisions],
            "telegram_linked": telegram is not None,
            "daily_digests": [
                {"day": row["day"].isoformat(), "mode": row["mode"], "matches": row["matches"]}
                for row in digest_history
            ],
        }

    @app.put("/v1/conversations/{conversation_id}/label")
    def rename_search(conversation_id: str, payload: ConversationLabel, request: Request):
        protect(settings, request)
        owner = find_owner(engine, settings, request, charge=True)
        with write_transaction(engine) as connection:
            state = connection.scalar(
                select(conversations.c.state).where(
                    conversations.c.id == conversation_id,
                    conversations.c.owner == owner,
                )
            )
            if state is None:
                raise HTTPException(404, "Search not found")
            updated_state = {**state, "label": payload.label}
            connection.execute(
                update(conversations)
                .where(
                    conversations.c.id == conversation_id,
                    conversations.c.owner == owner,
                )
                .values(state=updated_state)
            )
        return {"id": conversation_id, "label": payload.label}

    @app.delete("/v1/conversations/{conversation_id}", status_code=204)
    def delete_search(conversation_id: str, request: Request):
        protect(settings, request)
        owner = find_owner(engine, settings, request, charge=True)
        with write_transaction(engine) as connection:
            result = connection.execute(
                delete(conversations).where(
                    conversations.c.id == conversation_id,
                    conversations.c.owner == owner,
                )
            )
            if not result.rowcount:
                raise HTTPException(404, "Search not found")

    def require_account(connection, request):
        account = browser_account(connection, settings, request, lock=True)
        if not account:
            raise HTTPException(401, "Sign in first")
        return account

    def authorize_write(request):
        protect(settings, request)
        find_owner(engine, settings, request, charge=True)

    @app.post("/v1/account/telegram", status_code=201)
    def link_telegram(request: Request):
        authorize_write(request)
        if telegram.mode == "off":
            raise HTTPException(503, "Telegram is unavailable in this deployment")
        with write_transaction(engine) as connection:
            account = require_account(connection, request)
            if connection.scalar(
                select(channel_identities.c.owner_id).where(
                    channel_identities.c.owner_id == account["owner"]
                )
            ):
                raise HTTPException(409, "Telegram is already linked")
            return issue_link(connection, account, epoch())

    @app.delete("/v1/account/telegram", status_code=204)
    def unlink_telegram(request: Request):
        authorize_write(request)
        with write_transaction(engine) as connection:
            account = require_account(connection, request)
            connection.execute(
                delete(telegram_links).where(
                    telegram_links.c.account_id == account["account_id"]
                )
            )
            connection.execute(
                delete(channel_identities).where(
                    channel_identities.c.owner_id == account["owner"]
                )
            )
