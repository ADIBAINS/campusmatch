from dataclasses import dataclass
import logging
from math import ceil
from time import sleep, time
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import delete, func, insert, select, update

from campusmatch.agent.contracts import Reference, SearchAction
from campusmatch.agent.fixture import FixtureAgent
from campusmatch.agent.openai import OpenAIAgent
from campusmatch.api.account_links import attach_telegram, eligible_account
from campusmatch.api.accounts import delete_owner, save_profile, set_feedback
from campusmatch.api.conversation import TurnRequest, owned, start_conversation, submit
from campusmatch.db.core import write_transaction
from campusmatch.db.schema import (
    auth_accounts,
    channel_callbacks,
    channel_identities,
    channel_updates,
    conversations,
    feedback,
    profiles,
    tasks,
    turns,
)
from campusmatch.ingest.worker import claim, fail, owned_task
from campusmatch.search.contracts import Criteria
from campusmatch.search.repository import job_details, safe_url

from .messages import (
    MAX_RESULTS,
    detail_text,
    filter_entries,
    filter_text,
    parts,
    results_text,
)
from .store import command_of, receive, save_reply
from .telegram import TelegramError
from .transport import ChatTransport

logger = logging.getLogger("campusmatch.telegram")
DAY = 86400
CONSENT = (
    "CampusMatch stores your Telegram ID, search messages and filters, and the jobs you save or hide. "
    "If a live assistant is enabled, your search may be sent to its model provider. "
    "Use /delete_me to remove your CampusMatch data. Tap Accept to start."
)
HELP = (
    "Describe an internship you want to find.\n\n"
    "/start — consent and privacy\n"
    "/new — start a new search\n"
    "/filters — see or clear filters\n"
    "/profile — view your saved filters\n"
    "/remember — use current filters for new searches on both channels\n"
    "/saved — view saved jobs\n"
    "/link — connect using a code from the web account page\n"
    "/delete_me — delete your data"
)


@dataclass(frozen=True)
class Deleted:
    chat_id: int
    send_after_ms: int
    event: dict


class TelegramBot:
    def __init__(
        self,
        engine,
        settings,
        config,
        transport: ChatTransport,
        *,
        agent=None,
        clock=time,
    ):
        self.engine = engine
        self.settings = settings
        self.config = config
        self.transport = transport
        self.clock = clock
        self.agent = (
            agent
            if agent is not None
            else (
                FixtureAgent()
                if config.mode == "fake" or settings.agent_mode == "fixture"
                else OpenAIAgent(settings)
            )
        )

    def enqueue(self, update):
        return receive(self.engine, self.config, update, int(self.clock()))

    def has_pending(self):
        with self.engine.connect() as connection:
            return (
                connection.scalar(
                    select(tasks.c.id)
                    .where(
                        tasks.c.telegram_update_id.is_not(None),
                        tasks.c.state.in_(("pending", "running")),
                    )
                    .limit(1)
                )
                is not None
            )

    def button(self, connection, owner, title, kind, **data):
        token = uuid4().hex
        connection.execute(
            insert(channel_callbacks).values(
                id=token,
                owner_id=owner,
                action={"kind": kind, **data},
                expires_at=int(self.clock()) + DAY,
            )
        )
        return {"text": title, "callback_data": token}

    def reply(self, connection, row, text, buttons=(), *, edit=False, notice=""):
        event = row["event"]
        messages = parts(text, buttons, event.get("edit") if edit else None)
        if event.get("callback"):
            messages.insert(0, {"callback": event["callback"], "notice": notice})
        save_reply(connection, row["id"], messages)

    def listing(
        self,
        connection,
        identity,
        cards,
        *,
        turn_id=None,
        prefix="Matches",
        back="turn",
    ):
        owner = identity["owner_id"]
        buttons = [
            self.button(
                connection,
                owner,
                str(position),
                "detail",
                job_id=card["id"],
                turn_id=turn_id,
                position=position,
                back=back,
            )
            for position, card in enumerate(cards[:MAX_RESULTS], 1)
        ]
        return results_text(cards, prefix), [buttons] if buttons else []

    def saved(self, connection, identity):
        owner = identity["owner_id"]
        ids = connection.scalars(
            select(feedback.c.job_id)
            .where(feedback.c.owner == owner, feedback.c.state == "saved")
            .order_by(feedback.c.created_at.desc(), feedback.c.job_id)
            .limit(MAX_RESULTS)
        )
        cards = [job_details(connection, self.settings, owner, job) for job in ids]
        cards = [card for card in cards if card]
        return self.listing(
            connection,
            identity,
            cards,
            prefix="Saved jobs" if cards else "No saved jobs yet.",
            back="saved",
        )

    def start_conversation(self, connection, identity):
        current = start_conversation(connection, identity["owner_id"])
        values = {"conversation_id": current["id"], "version": 0}
        connection.execute(
            update(channel_identities)
            .where(
                channel_identities.c.owner_id == identity["owner_id"],
            )
            .values(**values)
        )
        return dict(identity) | values

    def current_state(self, connection, identity):
        return (
            owned(connection, identity["owner_id"], identity["conversation_id"])[
                "state"
            ]
            if identity["conversation_id"]
            else Criteria().model_dump()
        )

    def source_turn(self, connection, owner, turn_id):
        if not turn_id:
            return None
        return (
            connection.execute(
                select(turns.c.response, turns.c.displayed, turns.c.conversation_id)
                .join(conversations, turns.c.conversation_id == conversations.c.id)
                .where(turns.c.id == turn_id, conversations.c.owner == owner)
            )
            .mappings()
            .one_or_none()
        )

    def detail(self, connection, identity, card, action, *, prefix=""):
        owner = identity["owner_id"]
        data = {key: action[key] for key in ("job_id", "turn_id", "position", "back")}
        actions = [
            self.button(connection, owner, "Save", "save", **data),
            self.button(connection, owner, "Hide", "hide", **data),
        ]
        if action["turn_id"]:
            actions.append(self.button(connection, owner, "Why here?", "why", **data))
        links = []
        if url := safe_url(card["url"]):
            links.append({"text": "Open", "url": url})
        links.append(self.button(connection, owner, "Back", "back", **data))
        return detail_text(card, self.settings.search_time(), prefix=prefix), [
            actions,
            links,
        ]

    def callback(self, connection, identity, row, action):
        owner = identity["owner_id"]
        kind = action["kind"]
        if kind == "delete":
            delete_owner(connection, owner)
            return Deleted(identity["chat_id"], identity["send_after_ms"], row["event"])
        if kind == "cancel":
            connection.execute(
                delete(channel_callbacks).where(
                    channel_callbacks.c.owner_id == owner,
                    channel_callbacks.c.id == action["confirm_token"],
                )
            )
            self.reply(connection, row, "Deletion cancelled.", edit=True)
            return None
        if kind == "accept" and not identity["consent_at"]:
            now = int(self.clock())
            save_profile(connection, owner, Criteria())
            connection.execute(
                update(channel_identities)
                .where(
                    channel_identities.c.owner_id == owner,
                )
                .values(consent_at=now, state="active")
            )
            self.reply(
                connection,
                row,
                "Accepted. Describe the internship you want to find.",
                edit=True,
            )
            return None
        if kind == "accept" or identity["consent_at"] is None:
            self.reply(connection, row, "", notice="Use /start to check your consent.")
            return None
        if kind == "link":
            linked = attach_telegram(connection, owner, action["code_hash"], int(self.clock()))
            self.reply(
                connection, row,
                "Telegram connected. Saved jobs and preferences now sync with your web account."
                if linked else "This link expired or was used. Generate a new code on the web.",
                edit=True,
            )
            return None
        if kind == "clear":
            field = action["field"]
            state = self.current_state(connection, identity)
            patch = [] if field == "query" else [{"op": "clear", "field": field}]
            if field == "minimum_pay" and state["pay_policy"] == "min_amount":
                patch.append({"op": "clear", "field": "pay_policy"})
            tool = SearchAction(query="" if field == "query" else None, patch=patch)
            return {
                "message": f"Clear {field.replace('_', ' ')}",
                "action": tool.model_dump(),
            }
        if kind == "suggestion":
            current = owned(connection, owner, identity["conversation_id"])
            if (
                action["conversation_id"] != identity["conversation_id"]
                or action["version"] != current["version"]
            ):
                self.reply(
                    connection,
                    row,
                    "",
                    notice="Run a new search for current suggestions.",
                )
                return None
            return {"message": action["label"], "criteria": action["criteria"]}

        source = self.source_turn(connection, owner, action["turn_id"])
        if action["turn_id"] and (
            not source
            or not source["displayed"]
            or action["position"] > len(source["displayed"])
            or source["displayed"][action["position"] - 1] != action["job_id"]
        ):
            self.reply(
                connection, row, "", notice="This result is no longer available."
            )
            return None
        if kind == "why":
            if source["conversation_id"] != identity["conversation_id"]:
                self.reply(
                    connection, row, "", notice="This result is from an earlier search."
                )
                return None
            return {
                "message": "Why here?",
                "reference": {
                    "turn_id": action["turn_id"],
                    "position": action["position"],
                },
                "detail": action,
            }
        if kind == "back":
            if action["back"] == "saved":
                message, buttons = self.saved(connection, identity)
            elif source:
                message, buttons = self.listing(
                    connection,
                    identity,
                    source["response"]["cards"],
                    turn_id=action["turn_id"],
                )
            else:
                message, buttons = "Search again to see matching internships.", []
            self.reply(connection, row, message, buttons, edit=True)
            return None

        card = job_details(
            connection,
            self.settings,
            owner,
            action["job_id"],
            self.current_state(connection, identity)["graduation_year"],
        )
        if not card:
            self.reply(
                connection, row, "", notice="This listing is no longer available."
            )
            return None
        if kind in {"save", "hide"}:
            decision = "saved" if kind == "save" else "hidden"
            set_feedback(connection, self.settings, owner, action["job_id"], decision)
            card["feedback"] = decision
        message, buttons = self.detail(connection, identity, card, action)
        self.reply(connection, row, message, buttons, edit=kind in {"save", "hide"})
        return None

    def prepare(self, connection, identity, row):
        event = row["event"]
        owner = identity["owner_id"]
        if event.get("turn_request"):
            return event["turn_request"]
        if identity["state"] == "blocked":
            save_reply(connection, row["id"], [])
            return None
        if "token" in event:
            action = connection.scalar(
                select(channel_callbacks.c.action).where(
                    channel_callbacks.c.id == event["token"],
                    channel_callbacks.c.owner_id == owner,
                    channel_callbacks.c.expires_at > int(self.clock()),
                )
            )
            if not action:
                self.reply(
                    connection, row, "", notice="This button is no longer available."
                )
                return None
            return self.callback(connection, identity, row, action)
        command = command_of(event)
        if command == "/start":
            if identity["consent_at"] is None:
                button = self.button(connection, owner, "Accept", "accept")
                self.reply(connection, row, CONSENT, [[button]])
            else:
                self.reply(connection, row, "CampusMatch is ready. " + HELP)
        elif command == "/delete_me":
            confirm = self.button(connection, owner, "Delete my data", "delete")
            cancel = self.button(
                connection,
                owner,
                "Cancel",
                "cancel",
                confirm_token=confirm["callback_data"],
            )
            buttons = [confirm, cancel]
            linked = connection.scalar(select(auth_accounts.c.account_id).where(auth_accounts.c.owner == owner))
            self.reply(
                connection,
                row,
                "Delete your linked web account and all CampusMatch data on both channels?"
                if linked else "Delete your CampusMatch conversations, profile and saved or hidden jobs?",
                [buttons],
            )
        elif command == "/help":
            self.reply(connection, row, HELP)
        elif identity["consent_at"] is None:
            self.reply(connection, row, "Use /start and tap Accept before searching.")
        elif command == "/link":
            code_hash = event.get("link_hash", "")
            account = eligible_account(connection, owner, code_hash, int(self.clock()))
            if account:
                button = self.button(connection, owner, "Connect account", "link", code_hash=code_hash)
                identity = account["username"] or account["email"]
                self.reply(connection, row, f"Share your CampusMatch data with web account {identity}?", [[button]])
            else:
                self.reply(connection, row, "Use a fresh link code from your CampusMatch web account. Each Telegram chat can link to one account.")
        elif command == "/new":
            self.start_conversation(connection, identity)
            self.reply(
                connection, row, "New search started. Describe the internship you want."
            )
        elif command == "/filters":
            state = self.current_state(connection, identity)
            buttons = [
                [
                    self.button(
                        connection, owner, f"Clear {label.lower()}", "clear", field=key
                    )
                ]
                for key, label, _ in filter_entries(state)
            ]
            self.reply(connection, row, filter_text(state), buttons)
        elif command == "/saved":
            message, buttons = self.saved(connection, identity)
            self.reply(connection, row, message, buttons)
        elif command == "/profile":
            saved = connection.scalar(select(profiles.c.preferences).where(profiles.c.owner == owner))
            self.reply(connection, row, filter_text(saved) if saved else "No saved preferences yet.")
        elif command == "/remember":
            if identity["conversation_id"]:
                save_profile(connection, owner, Criteria.model_validate(self.current_state(connection, identity)))
                self.reply(connection, row, "Saved. New searches will start with these filters.")
            else:
                self.reply(connection, row, "Start a search before saving its filters.")
        elif command:
            self.reply(connection, row, HELP)
        elif event.get("too_long"):
            self.reply(
                connection, row, "Keep your message to 2,000 characters or fewer."
            )
        elif event.get("text"):
            return {"message": event["text"]}
        else:
            save_reply(connection, row["id"], [])
        return None

    def reserve_turn(self, connection, identity, row, request):
        owner = identity["owner_id"]
        day = int(self.clock()) // DAY
        if row["turn_day"] is None:
            count = connection.scalar(
                select(func.count())
                .select_from(channel_updates)
                .where(
                    channel_updates.c.owner_id == owner,
                    channel_updates.c.turn_day == day,
                )
            )
            if count >= self.config.max_turns:
                self.reply(
                    connection,
                    row,
                    "Daily turn limit reached. You can search again tomorrow.",
                )
                return None
            if not identity["conversation_id"]:
                identity = self.start_conversation(connection, identity)
            connection.execute(
                update(channel_updates)
                .where(
                    channel_updates.c.id == row["id"],
                )
                .values(turn_day=day, event=row["event"] | {"turn_request": request})
            )
        return identity

    def run_turn(self, identity, update_id, request):
        owner, cid = identity["owner_id"], identity["conversation_id"]
        version = identity["version"]
        criteria = (
            Criteria.model_validate(request["criteria"])
            if "criteria" in request
            else None
        )
        tool = None
        if "action" in request:
            tool = ("search_jobs", SearchAction.model_validate(request["action"]))
        if "reference" in request:
            tool = ("get_job_details", Reference.model_validate(request["reference"]))
        for attempt in range(2):
            try:
                return submit(
                    self.engine,
                    self.settings,
                    self.agent,
                    owner,
                    cid,
                    TurnRequest(
                        client_request_id=f"tg:{update_id}",
                        expected_version=version,
                        message=request["message"],
                        criteria=criteria,
                    ),
                    trusted_tool=tool,
                    keyword_fallback=True,
                    displayed_limit=MAX_RESULTS,
                )
            except HTTPException as error:
                if error.status_code != 409 or attempt:
                    raise
                with self.engine.connect() as connection:
                    version = owned(connection, owner, cid)["version"]

    def format_turn(self, connection, identity, row, result, request):
        owner = identity["owner_id"]
        state = result["filter_chips"]
        cards = result["cards"]
        warning = "\n".join(result["warnings"])
        if result["operation"] == "search_jobs":
            if cards:
                message, buttons = self.listing(
                    connection, identity, cards, turn_id=result["id"]
                )
            else:
                message, buttons = (
                    "No internships match these filters.\n\n" + filter_text(state),
                    [],
                )
            for suggestion in result["suggestions"]:
                buttons.append(
                    [
                        self.button(
                            connection,
                            owner,
                            suggestion["label"],
                            "suggestion",
                            conversation_id=identity["conversation_id"],
                            version=result["state_version"],
                            label=suggestion["label"],
                            criteria=suggestion["criteria"],
                        )
                    ]
                )
        elif result["operation"] == "get_job_details" and cards:
            ref = result["previous_result_reference"]
            action = request.get("detail") or {
                "job_id": ref["job_id"],
                "turn_id": ref["turn_id"],
                "position": ref["position"],
                "back": "turn",
            }
            message, buttons = self.detail(
                connection,
                identity,
                cards[0],
                action,
                prefix=f"This was result {ref['position']} in your search. Here are the employer facts.",
            )
        elif result["operation"] == "compare_jobs" and cards:
            message = "\n\n".join(
                detail_text(card, self.settings.search_time()) for card in cards
            )
            buttons = []
        else:
            message, buttons = result["text"], []
        connection.execute(
            update(channel_identities)
            .where(
                channel_identities.c.owner_id == owner,
            )
            .values(version=result["state_version"])
        )
        self.reply(
            connection, row, f"{warning}\n\n{message}" if warning else message, buttons
        )

    def load(self, connection, task):
        if not owned_task(connection, task, int(self.clock())):
            return None, None
        row = (
            connection.execute(
                select(channel_updates).where(
                    channel_updates.c.id == task["telegram_update_id"],
                )
            )
            .mappings()
            .one()
        )
        identity = (
            connection.execute(
                select(channel_identities)
                .where(
                    channel_identities.c.owner_id == row["owner_id"],
                )
                .with_for_update()
            )
            .mappings()
            .one()
        )
        return row, identity

    def transition(self, connection, task, state, **values):
        connection.execute(
            update(tasks)
            .where(
                tasks.c.id == task["id"],
                tasks.c.owner_token == task["owner_token"],
            )
            .values(state=state, owner_token=None, lease_until=None, **values)
        )

    def defer(self, connection, task, until):
        # Pacing and explicit 429 responses are scheduling, not failures.
        self.transition(
            connection,
            task,
            "pending",
            next_attempt=ceil(until),
            attempts=max(0, task["attempts"] - 1),
        )

    def block(self, connection, identity, row, task):
        connection.execute(
            update(channel_identities)
            .where(
                channel_identities.c.owner_id == identity["owner_id"],
            )
            .values(state="blocked")
        )
        save_reply(connection, row["id"], [])
        self.transition(connection, task, "done")

    def deliver(self, task):
        while True:
            with write_transaction(self.engine) as connection:
                row, identity = self.load(connection, task)
                if not row:
                    return
                index = row["next_part"]
                if identity["state"] == "blocked" or index >= len(row["reply"]):
                    self.transition(connection, task, "done")
                    return
                part = row["reply"][index]
                now = int(self.clock() * 1000)
                if self.config.mode != "fake" and now < identity["send_after_ms"]:
                    self.defer(connection, task, identity["send_after_ms"] / 1000)
                    return
                connection.execute(
                    update(channel_updates)
                    .where(
                        channel_updates.c.id == row["id"],
                    )
                    .values(next_part=index + 1)
                )
                if "text" in part and self.config.mode != "fake":
                    connection.execute(
                        update(channel_identities)
                        .where(
                            channel_identities.c.owner_id == identity["owner_id"],
                        )
                        .values(send_after_ms=now + 1000)
                    )
            # Telegram has no send idempotency key. Keep the reservation after an
            # ambiguous network failure rather than risk a duplicate message.
            try:
                if "callback" in part:
                    self.transport.answer(part["callback"], part["notice"])
                else:
                    self.transport.send(identity["chat_id"], part)
            except TelegramError as error:
                with write_transaction(self.engine) as connection:
                    row, identity = self.load(connection, task)
                    if not row:
                        return
                    if error.status == 403:
                        self.block(connection, identity, row, task)
                        return
                    if error.status == 429:
                        until = self.clock() + max(1, error.retry_after)
                        connection.execute(
                            update(channel_updates)
                            .where(
                                channel_updates.c.id == row["id"],
                            )
                            .values(next_part=index)
                        )
                        connection.execute(
                            update(channel_identities)
                            .where(
                                channel_identities.c.owner_id == identity["owner_id"],
                            )
                            .values(send_after_ms=ceil(until * 1000))
                        )
                        self.defer(connection, task, until)
                        return
                logger.warning(
                    "telegram_delivery_unconfirmed",
                    extra={"trace_id": task["id"], "error_type": type(error).__name__},
                )

    def deletion_notice(self, deleted):
        wait = deleted.send_after_ms / 1000 - self.clock()
        if self.config.mode != "fake" and wait > 0:
            sleep(wait)
        try:
            self.transport.answer(deleted.event["callback"])
        except TelegramError as error:
            if error.status == 403:
                return
            if error.status == 429:
                sleep(max(1, error.retry_after))
        for attempt in range(2):
            try:
                self.transport.send(
                    deleted.chat_id,
                    parts(
                        "Your CampusMatch data was deleted. Use /start to begin again.",
                        edit=deleted.event["edit"],
                    )[0],
                )
                return
            except TelegramError as error:
                if error.status != 429 or attempt:
                    return
                sleep(max(1, error.retry_after))

    def process(self, task):
        with write_transaction(self.engine) as connection:
            row, identity = self.load(connection, task)
            if not row:
                return
            if row["reply"] is None:
                request = self.prepare(connection, identity, row)
                if isinstance(request, dict):
                    identity = self.reserve_turn(connection, identity, row, request)
            else:
                request = None
        if isinstance(request, Deleted):
            self.deletion_notice(request)
            return
        if request and identity:
            try:
                self.transport.typing(identity["chat_id"])
            except TelegramError as error:
                if error.status in {403, 429}:
                    with write_transaction(self.engine) as connection:
                        row, identity = self.load(connection, task)
                        if row:
                            if error.status == 403:
                                self.block(connection, identity, row, task)
                            else:
                                self.defer(
                                    connection,
                                    task,
                                    self.clock() + max(1, error.retry_after),
                                )
                    return
            try:
                result = self.run_turn(identity, row["id"], request)
            except HTTPException as error:
                if error.status_code not in {404, 409}:
                    raise
                result = None
                message = (
                    "That result is no longer available. Try searching again."
                    if error.status_code == 404
                    else "Your search changed while I was working. Please try again."
                )
            with write_transaction(self.engine) as connection:
                row, identity = self.load(connection, task)
                if not row:
                    return
                if result:
                    self.format_turn(connection, identity, row, result, request)
                else:
                    self.reply(connection, row, message)
        self.deliver(task)

    def work_once(self):
        task = claim(self.engine, int(self.clock()), telegram=True)
        if task is None:
            return False
        try:
            self.process(task)
        except Exception as error:
            fail(self.engine, task, error, int(self.clock()))
        return True
