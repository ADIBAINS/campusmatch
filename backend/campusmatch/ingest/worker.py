from concurrent.futures import ThreadPoolExecutor
import logging
from random import uniform
from time import sleep
from uuid import uuid4

import httpx2
from sqlalchemy import and_, insert, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from campusmatch.api.email import email_provider_from_settings
from campusmatch.db.core import epoch
from campusmatch.db.schema import (
    channel_updates,
    embeddings,
    jobs,
    revisions,
    skills,
    tasks,
    worker_heartbeats,
)
from campusmatch.ingest.board_config import BOARD_SETTINGS, public_boards
from campusmatch.ingest.greenhouse import SourceReadError, SyncBusy, run_sync, source_network_enabled
from campusmatch.ingest.store import MODEL_KEY
from campusmatch.ingest.version import NORMALIZER_VERSION
from campusmatch.search.encoder import (
    EncoderUnavailable,
    checked,
    local_encoder,
    passage,
)
from campusmatch.search.daily_digest import generate, send_email_digests
from campusmatch.settings import DIMENSIONS

LEASE_SECONDS = 120
MAX_ATTEMPTS = 5
logger = logging.getLogger("campusmatch.worker")


def write_heartbeat(engine, settings, started_at, now=None):
    now = epoch() if now is None else now
    values = {
        "service": "ingest",
        "build_revision": settings.build_revision,
        "normalizer_version": NORMALIZER_VERSION,
        "started_at": started_at,
        "heartbeat_at": now,
    }
    with engine.begin() as connection:
        insert_statement = (
            pg_insert if connection.dialect.name == "postgresql" else sqlite_insert
        )(worker_heartbeats)
        connection.execute(
            insert_statement.values(**values).on_conflict_do_update(
                index_elements=[worker_heartbeats.c.service],
                set_={key: value for key, value in values.items() if key != "service"},
            )
        )


def claim(engine, now=None, *, telegram=False):
    now = epoch() if now is None else now
    queued = and_(tasks.c.state == "pending", tasks.c.next_attempt <= now)
    expired = and_(tasks.c.state == "running", tasks.c.lease_until <= now)
    kind = tasks.c.telegram_update_id.is_not(None) if telegram else tasks.c.telegram_update_id.is_(None)
    candidates = select(tasks).where(kind, or_(queued, expired), tasks.c.attempts < MAX_ATTEMPTS)
    if telegram:
        current = channel_updates.alias("current_update")
        peer = channel_updates.alias("peer_update")
        prior = tasks.alias("peer_task")
        # A chat has at most one active turn or delivery across worker processes.
        # A delayed reply keeps later updates in the same chat ordered.
        preceding = select(prior.c.id).join(peer, peer.c.id == prior.c.telegram_update_id).where(
            peer.c.owner_id == current.c.owner_id,
            peer.c.id != current.c.id,
            or_(
                and_(peer.c.id < current.c.id, prior.c.state.in_(("pending", "running"))),
                and_(prior.c.state == "running", prior.c.lease_until > now),
            ),
        ).correlate(current).exists()
        candidates = candidates.join(current, current.c.id == tasks.c.telegram_update_id).where(~preceding)
    with engine.begin() as connection:
        if connection.dialect.name == "sqlite":
            connection.execute(text("BEGIN IMMEDIATE"))
        connection.execute(
            update(tasks)
            .where(kind, expired, tasks.c.attempts >= MAX_ATTEMPTS)
            .values(
                state="quarantined",
                lease_until=None,
                owner_token=None,
                error="lease_exhausted",
            )
        )
        task = (
            connection.execute(
                candidates
                .order_by(tasks.c.next_attempt, tasks.c.id)
                .limit(1)
                .with_for_update(of=tasks, skip_locked=True)
            )
            .mappings()
            .first()
        )
        if not task:
            return None
        values = {
            "state": "running",
            "attempts": task["attempts"] + 1,
            "owner_token": uuid4().hex,
            "lease_until": now + LEASE_SECONDS,
        }
        connection.execute(
            update(tasks).where(tasks.c.id == task["id"]).values(**values)
        )
        return dict(task) | values


def owned_task(connection, task, now):
    return (
        connection.execute(
            select(tasks)
            .where(
                tasks.c.id == task["id"],
                tasks.c.owner_token == task["owner_token"],
                tasks.c.state == "running",
                tasks.c.lease_until > now,
            )
            .with_for_update()
        )
        .mappings()
        .one_or_none()
    )


def complete(engine, task, vector, now=None):
    now = epoch() if now is None else now
    values = checked(vector)
    with engine.begin() as connection:
        # Keep the lock order job -> task consistent with importer transactions.
        if connection.dialect.name == "sqlite":
            connection.execute(text("BEGIN IMMEDIATE"))
        current = connection.scalar(
            select(jobs.c.current_revision)
            .where(jobs.c.id == task["job_id"])
            .with_for_update()
        )
        locked = owned_task(connection, task, now)
        if not locked:
            return False
        status = "superseded"
        if current == locked["revision"]:
            connection.execute(
                insert(embeddings).values(
                    job_id=locked["job_id"],
                    revision=locked["revision"],
                    model=locked["model"],
                    dimensions=DIMENSIONS,
                    vector=values,
                )
            )
            status = "done"
        connection.execute(
            update(tasks)
            .where(tasks.c.id == locked["id"])
            .values(
                state=status,
                owner_token=None,
                lease_until=None,
                error=None,
            )
        )
        return status == "done"


def fail(engine, task, error, now=None, jitter=uniform):
    now = epoch() if now is None else now
    with engine.begin() as connection:
        if connection.dialect.name == "sqlite":
            connection.execute(text("BEGIN IMMEDIATE"))
        locked = owned_task(connection, task, now)
        if not locked:
            return False
        attempts = locked["attempts"]
        delay = min(900, 5 * 2 ** (attempts - 1))
        connection.execute(
            update(tasks)
            .where(tasks.c.id == locked["id"])
            .values(
                state="quarantined" if attempts >= MAX_ATTEMPTS else "pending",
                owner_token=None,
                lease_until=None,
                next_attempt=now + delay + int(jitter(0, delay / 2)),
                error=type(error).__name__,
            )
        )
        logger.warning(
            "telegram_task_failed" if task["telegram_update_id"] is not None else "embedding_failed",
            extra={"trace_id": locked["id"], "error_type": type(error).__name__},
        )
        return True


def replay(engine, job, reason):
    if not 1 <= len(reason.strip()) <= 250:
        raise ValueError("Provide a reason of 1–250 characters")
    with engine.begin() as connection:
        count = connection.execute(
            update(tasks)
            .where(
                tasks.c.job_id == job,
                tasks.c.state == "quarantined",
            )
            .values(
                state="pending",
                attempts=0,
                owner_token=None,
                lease_until=None,
                next_attempt=epoch(),
                replay_reason=reason.strip(),
            )
        ).rowcount
    return count


def embed_once(engine, encoder, now=None):
    task = claim(engine, now)
    if task is None:
        return False
    try:
        if task["model"] != MODEL_KEY:
            raise EncoderUnavailable("Task model revision is unavailable")
        ref = [
            revisions.c.job_id == task["job_id"],
            revisions.c.revision == task["revision"],
        ]
        with engine.connect() as connection:
            row = connection.execute(
                select(revisions.c.title, revisions.c.text).where(*ref)
            ).one()
            normalized_skills = connection.scalars(
                select(skills.c.skill)
                .where(
                    skills.c.job_id == task["job_id"],
                    skills.c.revision == task["revision"],
                )
                .order_by(skills.c.skill)
            ).all()
        generated = encoder.encode(passage(row.title, row.text, normalized_skills))
        complete(engine, task, generated, now)
    except Exception as error:
        fail(engine, task, error, now)
    return True


def refresh_provider(engine, settings, provider, boards):
    with httpx2.Client(trust_env=False, follow_redirects=False) as client:
        for board in dict.fromkeys(boards):
            try:
                run_sync(engine, settings, board, scheduled=True, provider_name=provider, client=client)
            except (SourceReadError, SyncBusy):
                continue


def refresh_boards(engine, settings):
    # One request stream per provider keeps a slow host from blocking other feeds.
    with ThreadPoolExecutor(max_workers=len(BOARD_SETTINGS), thread_name_prefix="ats") as executor:
        pending = [
            executor.submit(refresh_provider, engine, settings, provider, boards)
            for provider, boards in public_boards(settings) if boards
        ]
        for task in pending:
            task.result()


def work(engine, settings, once=False):
    from campusmatch.channels.bot import TelegramBot
    from campusmatch.channels.telegram import TelegramConfig, TelegramTransport

    telegram = TelegramConfig()
    bot = (
        TelegramBot(engine, settings, telegram, TelegramTransport(telegram.token))
        if telegram.mode in {"polling", "webhook"} else None
    )
    next_source_poll = 0
    digest_day = None
    started_at = epoch()
    email_provider = email_provider_from_settings(settings)
    refresh = None
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="source-refresh") as executor:
        while True:
            now = epoch()
            write_heartbeat(engine, settings, started_at, now)
            if refresh is not None and refresh.done():
                refresh.result()
                refresh = None
            if (
                refresh is None and now >= next_source_poll
                and settings.data_mode == "live" and source_network_enabled()
            ):
                if once:
                    refresh_boards(engine, settings)
                else:
                    refresh = executor.submit(refresh_boards, engine, settings)
                next_source_poll = now + 900
            if refresh is None and digest_day != now // 86400:
                count = generate(engine, settings)
                send_email_digests(engine, settings, email_provider)
                digest_day = now // 86400
                logger.info("daily_digest", extra={"result_count": count})
            encoder = (
                local_encoder(settings.model_cache)
                if settings.embedding_mode == "local"
                else None
            )
            did_work = embed_once(engine, encoder) if encoder else False
            if bot:
                did_work = bot.work_once() or did_work
            if once:
                return
            if not did_work:
                sleep(1 if bot else 5)
