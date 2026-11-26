from hmac import compare_digest
import logging
import os
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, text, update
from sqlalchemy.exc import SQLAlchemyError

from campusmatch.agent.fixture import FixtureAgent
from campusmatch.agent.openai import OpenAIAgent
from campusmatch.agent.provider import AgentProvider
from campusmatch.api.account_routes import install_accounts
from campusmatch.api.accounts import delete_owner, save_profile, set_feedback
from campusmatch.api.conversation import TurnRequest, owned, start_conversation, submit
from campusmatch.api.credentials import browser_account
from campusmatch.api.email import email_provider_from_settings
from campusmatch.api.session import (
    clear_session_cookie,
    find_owner,
    protect,
    session_id,
    signature,
    start_session,
)
from campusmatch.channels.telegram import TelegramConfig
from campusmatch.channels.webhook import install_webhook
from campusmatch.db.core import epoch, make_engine, write_transaction
from campusmatch.db.schema import feedback, profiles, turns
from campusmatch.ingest.diagnostics import service_diagnostics
from campusmatch.ingest.store import digest
from campusmatch.logging import configure_logging
from campusmatch.search.contracts import Criteria, Input, SearchRequest
from campusmatch.search.daily_digest import inbox
from campusmatch.search.diagnostics import explain_eligibility, search_suggestions
from campusmatch.search.encoder import local_encoder
from campusmatch.search.repository import card, eligible, job_details, keyword_query
from campusmatch.search.service import search
from campusmatch.settings import ROOT, Settings

CSP = (
    "default-src 'self'; base-uri 'self'; object-src 'none'; "
    "frame-ancestors 'none'; form-action 'self'; "
    "script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; font-src 'self'; connect-src 'self'; "
    "upgrade-insecure-requests"
)


class Feedback(Input):
    state: Literal["saved", "hidden", "clear"]
    reason: Literal["too_senior", "location", "pay", "other"] | None = None


class Profile(Input):
    consent: Literal[True]
    preferences: Criteria


class DigestSubscription(Input):
    enabled: bool


def create_app(
    settings=None,
    engine=None,
    agent: AgentProvider | None = None,
    *,
    telegram=None,
    email_provider=None,
):
    configure_logging()
    settings = settings or Settings()
    engine = engine or make_engine(settings.database_url)
    agent = agent or (
        OpenAIAgent(settings) if settings.agent_mode == "openai" else FixtureAgent()
    )
    email_provider = email_provider or email_provider_from_settings(settings)
    app = FastAPI(title="CampusMatch", version="0.1.0")
    app.state.engine = engine
    if (
        settings.embedding_mode == "local"
        and local_encoder(settings.model_cache) is None
    ):
        logging.getLogger("campusmatch").warning("embedding_unavailable")

    def owner(request, *, write=False, required=True):
        if write:
            protect(settings, request)
        return find_owner(engine, settings, request, required=required, charge=write)

    @app.middleware("http")
    async def no_client_caching(request, call_next):
        request.state.trace_id = uuid4().hex
        response = await call_next(request)
        response.headers["X-CampusMatch-Trace"] = request.state.trace_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = CSP
        if request.url.path.startswith("/v1/"):
            response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.exception_handler(SQLAlchemyError)
    async def database_unavailable(request, error):
        logging.getLogger("campusmatch").error(
            "database_error",
            extra={"error_type": type(error).__name__, "trace_id": request.state.trace_id},
        )
        return JSONResponse(
            {"detail": "Database temporarily unavailable"},
            status_code=503,
            headers={"Retry-After": "2"},
        )

    @app.exception_handler(Exception)
    async def unexpected_error(request, error):
        logging.getLogger("campusmatch").error(
            "unhandled_error",
            extra={
                "error_type": type(error).__name__,
                "trace_id": request.state.trace_id,
            },
        )
        return JSONResponse(
            {"detail": "Service temporarily unavailable"},
            status_code=500,
            headers={"X-CampusMatch-Trace": request.state.trace_id},
        )

    @app.get("/health/live")
    @app.get("/v1/health/live")
    def live():
        return {"status": "ok"}

    @app.get("/health/ready")
    @app.get("/v1/health/ready")
    def ready():
        try:
            with engine.connect() as connection:
                revision = connection.scalar(
                    text("SELECT version_num FROM alembic_version")
                )
                if revision != "0009":
                    raise HTTPException(503, "Database migrations pending")
                connection.execute(text("SELECT id FROM sources LIMIT 1"))
                if connection.dialect.name == "postgresql":
                    connection.execute(text("SELECT '[1]'::vector"))
                diagnostics = service_diagnostics(
                    connection, settings.build_revision
                )
        except SQLAlchemyError:
            raise HTTPException(
                503, "Database unavailable or migrations pending"
            ) from None
        return {
            "status": "ready",
            "database": engine.dialect.name,
            "data_mode": settings.data_mode,
            "agent_mode": settings.agent_mode,
            "email_available": email_provider.available,
            "trace": settings.trace,
            **diagnostics,
        }

    @app.post("/v1/sessions", status_code=201)
    def sessions_route(request: Request, response: Response):
        start_session(engine, settings, request, response)
        return {
            "data_mode": settings.data_mode,
            "agent_mode": settings.agent_mode,
            "trace": settings.trace,
        }

    @app.post("/v1/conversations", status_code=201)
    def create_conversation(request: Request, early_career: bool = False):
        session = owner(request, write=True)
        with engine.begin() as connection:
            return start_conversation(
                connection, session, early_career=early_career and settings.data_mode == "live",
                global_jobs=settings.data_mode == "live",
            )

    @app.get("/v1/conversations/{conversation_id}")
    def get_conversation(conversation_id: str, request: Request):
        session = owner(request)
        with engine.connect() as connection:
            row = owned(connection, session, conversation_id)
            committed = connection.execute(
                select(turns.c.message, turns.c.response)
                .where(
                    turns.c.conversation_id == conversation_id,
                    turns.c.version.is_not(None),
                )
                .order_by(turns.c.version)
            ).mappings()
            return {
                "id": conversation_id,
                "state_version": row["version"],
                "filter_chips": row["state"],
                "turns": [dict(turn) for turn in committed],
            }

    @app.post("/v1/conversations/{conversation_id}/turns")
    def create_turn(conversation_id: str, payload: TurnRequest, request: Request):
        return submit(
            engine,
            settings,
            agent,
            owner(request, write=True),
            conversation_id,
            payload,
        )

    @app.get("/v1/conversations/{conversation_id}/traces/{trace_id}")
    def trace(conversation_id: str, trace_id: str, request: Request):
        session = owner(request)
        if not settings.trace or settings.data_mode != "fixture" or settings.agent_mode != "fixture":
            raise HTTPException(404, "Trace not available")
        with engine.connect() as connection:
            owned(connection, session, conversation_id)
            data = connection.scalar(
                select(turns.c.trace).where(
                    turns.c.id == trace_id,
                    turns.c.conversation_id == conversation_id,
                    turns.c.version.is_not(None),
                )
            )
        if data is None:
            raise HTTPException(404, "Trace not found")
        return data

    @app.post("/v1/search")
    def direct(payload: SearchRequest, request: Request, browse: bool = False):
        session = owner(request, write=True, required=False)
        offset = 0
        criteria = payload.criteria
        identity_fields = [session, settings.data_mode, settings.ranker, criteria.request_identity()]
        if browse:
            identity_fields.append("browse")
        identity = digest(identity_fields)
        if payload.cursor:
            value, _, tag = payload.cursor.partition(".")
            if (
                not value.isdecimal()
                or not 0 < int(value) <= (2_000_000_000 if browse else 99)
                or not tag.isascii()
                or not compare_digest(
                    tag, signature(settings, f"{identity}:{value}")[:24]
                )
            ):
                raise HTTPException(422, "Invalid search cursor")
            offset = int(value)
        with engine.connect() as connection:
            if browse:
                query = keyword_query(eligible(settings, session, criteria), criteria, connection.dialect.name)
                rows = connection.execute(query.offset(offset).limit(payload.limit + 1)).mappings().all()
                now = epoch(settings.search_time())
                cards = [
                    card(connection, row, session, criteria.graduation_year, now,
                         settings.freshness_hours, settings.verification_threshold,
                         old_posting_warning_days=settings.old_posting_warning_days)
                    for row in rows[:payload.limit]
                ]
                has_more = len(rows) > payload.limit
                warnings = []
                result_count = len(rows)
            else:
                found, _, warnings = search(connection, settings, session, criteria)
                cards = found[offset:offset + payload.limit]
                has_more = offset + payload.limit < len(found)
                result_count = len(found)
            suggestions = (
                search_suggestions(connection, settings, session, criteria, result_count)
                if offset == 0 else []
            )
        end = offset + payload.limit
        cursor = (
            f"{end}.{signature(settings, f'{identity}:{end}')[:24]}"
            if has_more
            else None
        )
        return {
            "cards": cards,
            "applied_filters": payload.criteria.model_dump(),
            "warnings": warnings,
            "next_cursor": cursor,
            "suggestions": suggestions,
        }

    @app.get("/v1/jobs/{job_id}")
    def details(job_id: str, request: Request):
        session = owner(request, required=False)
        with engine.connect() as connection:
            result = job_details(
                connection, settings, session, job_id, include_description=True
            )
        if result is None:
            raise HTTPException(404, "Job not found")
        return result

    @app.get("/v1/jobs/{job_id}/why-not")
    def why_not(job_id: str, conversation_id: str, request: Request):
        session = owner(request)
        with engine.connect() as connection:
            current = owned(connection, session, conversation_id)
            result = explain_eligibility(
                connection, settings, session, Criteria.model_validate(current["state"]), job_id,
            )
        if result is None:
            raise HTTPException(404, "Job not found")
        return result

    @app.get("/v1/me/jobs")
    def decisions(request: Request):
        session = owner(request)
        with engine.connect() as connection:
            ids = connection.scalars(
                select(feedback.c.job_id)
                .where(feedback.c.owner == session)
                .order_by(feedback.c.job_id)
            ).all()
            cards = [
                job_details(connection, settings, session, identifier)
                for identifier in ids
            ]
        return {"cards": [card for card in cards if card]}

    @app.put("/v1/me/jobs/{job_id}/feedback")
    def record_feedback(job_id: str, payload: Feedback, request: Request):
        session = owner(request, write=True)
        with engine.begin() as connection:
            set_feedback(connection, settings, session, job_id, payload.state, payload.reason)
        return {"state": payload.state}

    @app.put("/v1/me/profile")
    def remember(payload: Profile, request: Request):
        session = owner(request, write=True)
        with engine.begin() as connection:
            save_profile(connection, session, payload.preferences)
        return {"saved": True}

    @app.delete("/v1/me", status_code=204)
    def forget(request: Request, response: Response):
        session = owner(request, write=True)
        with write_transaction(engine) as connection:
            if len(session_id(settings, request) or "") == 33:
                # Linking can move the data owner while the browser session stays valid.
                account = browser_account(connection, settings, request, lock=True)
                if not account:
                    raise HTTPException(401, "Sign in first")
                session = account["owner"]
            delete_owner(connection, session)
        clear_session_cookie(settings, response)

    @app.get("/v1/me/digest")
    def read_digest(request: Request):
        session = owner(request)
        with engine.connect() as connection:
            enabled = connection.scalar(
                select(profiles.c.digest_enabled).where(profiles.c.owner == session)
            )
            email_enabled = connection.scalar(
                select(profiles.c.digest_email).where(profiles.c.owner == session)
            )
            return {
                "profile_saved": enabled is not None,
                "enabled": bool(enabled),
                "email_enabled": bool(email_enabled),
                "email_available": email_provider.available,
                **inbox(connection, settings, session),
            }

    @app.put("/v1/me/digest")
    def subscribe(payload: DigestSubscription, request: Request):
        session = owner(request, write=True)
        with engine.begin() as connection:
            changed = connection.execute(
                update(profiles).where(profiles.c.owner == session)
                .values(digest_enabled=payload.enabled)
            )
            if changed.rowcount != 1:
                raise HTTPException(409, "Save search preferences before enabling digests.")
        return {"enabled": payload.enabled}

    telegram = telegram or TelegramConfig()
    app.state.email_provider = email_provider
    install_accounts(app, engine, settings, telegram, email_provider)
    install_webhook(app, engine, telegram)
    site = Path(os.getenv("CAMPUSMATCH_STATIC_DIR", ROOT / "web/out"))
    if (site / "index.html").is_file():
        app.mount("/", StaticFiles(directory=site, html=True), name="web")

    return app
