from dataclasses import replace
import logging
from uuid import uuid4

from fastapi import HTTPException
from pydantic import Field
from sqlalchemy import insert, select, update

from campusmatch.agent.contracts import SearchAction
from campusmatch.agent.openai import ProviderUnavailable
from campusmatch.agent.service import (
    MissingReference,
    conversation_history,
    recheck_result,
    run_tool,
)
from campusmatch.db.core import epoch
from campusmatch.db.schema import conversations, profiles, turns
from campusmatch.ingest.store import digest
from campusmatch.search.contracts import Criteria, Input
from campusmatch.search.diagnostics import THIN_RESULTS, search_suggestions

logger = logging.getLogger("campusmatch.turn")


class TurnRequest(Input):
    client_request_id: str = Field(min_length=1, max_length=80)
    expected_version: int = Field(ge=0)
    message: str = Field(min_length=1, max_length=2000)
    criteria: Criteria | None = None


def owned(connection, owner, conversation_id, lock=False):
    query = select(conversations).where(
        conversations.c.id == conversation_id, conversations.c.owner == owner
    )
    row = (
        connection.execute(query.with_for_update() if lock else query)
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "Conversation not found")
    return row


def conversation_defaults(*, early_career=False, global_jobs=False):
    if early_career:
        return Criteria(career_stage="all", placement="accessible")
    return Criteria(career_stage="any") if global_jobs else Criteria()


def start_conversation(connection, owner, *, early_career=False, global_jobs=False):
    identifier = str(uuid4())
    profile = connection.scalar(
        select(profiles.c.preferences).where(profiles.c.owner == owner)
    )
    state = profile or conversation_defaults(early_career=early_career, global_jobs=global_jobs).model_dump()
    connection.execute(
        insert(conversations).values(
            id=identifier, owner=owner, version=0, state=state, created_at=epoch(),
        )
    )
    return {"id": identifier, "state_version": 0, "filter_chips": state}


def submit(
    engine, settings, agent, owner, conversation_id, request, *,
    trusted_tool=None, keyword_fallback=False, displayed_limit=None,
):
    now = epoch()
    payload = {
        "message": request.message,
        "criteria": request.criteria.request_identity() if request.criteria else None,
    }
    if trusted_tool:
        operation, action = trusted_tool
        payload["tool"] = [operation, action.model_dump(mode="json")]
    payload_hash = digest(payload)
    lease = uuid4().hex
    # PostgreSQL row locking serializes the short reservation. The portable demo serializes
    # writes before reading by issuing a guarded no-op update on that conversation.
    with engine.begin() as connection:
        if connection.dialect.name == "sqlite":
            connection.execute(
                update(conversations)
                .where(
                    conversations.c.id == conversation_id,
                    conversations.c.owner == owner,
                )
                .values(version=conversations.c.version)
            )
        conversation = owned(connection, owner, conversation_id, lock=True)
        existing = (
            connection.execute(
                select(turns).where(
                    turns.c.conversation_id == conversation_id,
                    turns.c.client_request_id == request.client_request_id,
                )
            )
            .mappings()
            .one_or_none()
        )
        if existing and existing["payload_hash"] != payload_hash:
            raise HTTPException(
                409, "Request ID was already used for a different message"
            )
        if existing and existing["response"] is not None:
            return existing["response"]
        if existing and existing["lease_until"] and existing["lease_until"] > now:
            raise HTTPException(
                409, "Matching request is in progress", headers={"Retry-After": "1"}
            )
        version = conversation["version"]
        if request.expected_version != version:
            raise HTTPException(409, "Conversation changed. Reload before retrying.")
        turn_id = existing["id"] if existing else str(uuid4())
        leased = {
            "lease_token": lease,
            "lease_until": now + max(30, int(settings.agent_timeout) + 10),
        }
        if existing:
            connection.execute(
                update(turns).where(turns.c.id == turn_id).values(**leased)
            )
        else:
            connection.execute(
                insert(turns).values(
                    id=turn_id,
                    conversation_id=conversation_id,
                    client_request_id=request.client_request_id,
                    payload_hash=payload_hash,
                    message=request.message,
                    **leased,
                )
            )
        criteria = Criteria.model_validate(conversation["state"])
        history = conversation_history(connection, conversation_id)

    def execute(operation, action):
        return run_tool(engine, settings, owner, history, criteria, operation, action)

    try:
        if trusted_tool:
            result = execute(*trusted_tool)
        elif request.criteria is not None:
            result = run_tool(
                engine,
                settings,
                owner,
                history,
                request.criteria,
                "search_jobs",
                SearchAction(),
            )
        else:
            try:
                result = agent.run(request.message, criteria, history, execute)
            except ProviderUnavailable:
                if not keyword_fallback:
                    raise
                result = run_tool(
                    engine, replace(settings, ranker="keyword"), owner, history,
                    criteria, "search_jobs",
                    SearchAction(query=None if criteria.query or criteria.role else request.message[:200]),
                )
                result.warnings.insert(0, "The assistant is temporarily unavailable. Showing keyword results with your existing filters.")
        suggestions = []
        if result.operation == "search_jobs" and len(result.cards) < THIN_RESULTS:
            with engine.connect() as connection:
                suggestions = search_suggestions(
                    connection, settings, owner, result.state, len(result.cards), criteria,
                )
        with engine.begin() as connection:
            changed = connection.execute(
                update(conversations)
                .where(
                    conversations.c.id == conversation_id,
                    conversations.c.owner == owner,
                    conversations.c.version == version,
                )
                .values(version=version + 1, state=result.state.model_dump())
            )
            if changed.rowcount != 1:
                raise HTTPException(
                    409, "Conversation changed. Reload before retrying."
                )
            recheck_result(connection, settings, owner, result)
            if displayed_limit is not None and result.operation == "search_jobs":
                result.cards = result.cards[:displayed_limit]
            trace = {
                "operation": result.operation,
                "patch": [{"op": p["op"], "field": p["field"]} for p in result.patch],
                "reference": result.reference,
                "ranker": settings.ranker,
                "ranking": result.ranking,
            }
            response = {
                "id": turn_id,
                "state_version": version + 1,
                "text": result.rendered(),
                "filter_chips": result.state.model_dump(),
                "cards": result.cards,
                "warnings": result.warnings,
                "trace_id": turn_id,
                "previous_result_reference": result.reference,
                "operation": result.operation,
                "compared_fields": result.compared_fields,
                "suggestions": suggestions,
            }
            committed = connection.execute(
                update(turns)
                .where(
                    turns.c.id == turn_id,
                    turns.c.lease_token == lease,
                    turns.c.lease_until > epoch(),
                )
                .values(
                    version=version + 1,
                    displayed=[c["id"] for c in result.cards]
                    if result.operation == "search_jobs"
                    else None,
                    trace=trace,
                    response=response,
                    lease_token=None,
                    lease_until=None,
                )
            )
            if committed.rowcount != 1:
                raise HTTPException(
                    409, "Request lease expired", headers={"Retry-After": "1"}
                )
    except Exception as error:
        with engine.begin() as connection:
            connection.execute(
                update(turns)
                .where(
                    turns.c.id == turn_id,
                    turns.c.lease_token == lease,
                )
                .values(lease_token=None, lease_until=None)
            )
        if isinstance(error, ProviderUnavailable):
            logger.info(
                "turn_unavailable",
                extra={"trace_id": turn_id, "mode": settings.agent_mode},
            )
            raise HTTPException(503, str(error), headers={"Retry-After": "2"}) from None
        if isinstance(error, MissingReference):
            raise HTTPException(404, "Result reference not found") from None
        raise
    logger.info(
        "turn_committed",
        extra={
            "trace_id": turn_id,
            "operation": result.operation,
            "mode": settings.agent_mode,
            "result_count": len(result.cards),
        },
    )
    return response
