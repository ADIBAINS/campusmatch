from fastapi import HTTPException, Request, Response
from sqlalchemy import delete, select
from starlette.concurrency import run_in_threadpool

from campusmatch.api.account_links import issue_link
from campusmatch.api.credentials import (
    authenticate,
    browser_account,
    change_password,
    logout,
    password_from,
    read_credentials,
    read_password_payload,
)
from campusmatch.api.session import find_owner, protect
from campusmatch.db.core import write_transaction, epoch, utc
from campusmatch.db.schema import (
    channel_identities,
    conversations,
    profiles,
    telegram_links,
)


def install_accounts(app, engine, settings, telegram):
    async def credentials(request, response, *, register):
        protect(settings, request)
        username, password = await read_credentials(request)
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
        return await credentials(request, response, register=True)

    @app.post("/v1/account/login")
    async def login(request: Request, response: Response):
        return await credentials(request, response, register=False)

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
                    select(profiles.c.preferences, profiles.c.digest_enabled).where(
                        profiles.c.owner == owner
                    )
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
                "username": account["username"],
                "preferences": profile["preferences"] if profile else None,
                "digest_enabled": profile["digest_enabled"] if profile else False,
                "telegram": {
                    "available": telegram.mode != "off",
                    "linked": identity is not None,
                    "blocked": identity is not None and identity["state"] == "blocked",
                },
                "conversations": [
                    {
                        "id": row["id"],
                        "label": row["state"].get("query") or "Internship search",
                        "created_at": utc(row["created_at"]),
                    }
                    for row in recent
                ],
            }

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
                    telegram_links.c.username == account["username"]
                )
            )
            connection.execute(
                delete(channel_identities).where(
                    channel_identities.c.owner_id == account["owner"]
                )
            )
