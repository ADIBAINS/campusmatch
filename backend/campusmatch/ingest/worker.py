import logging
from random import uniform
from time import sleep
from uuid import uuid4

from sqlalchemy import and_, insert, or_, select, text, update

from campusmatch.db.core import epoch
from campusmatch.db.schema import embeddings, jobs, revisions, skills, tasks
from campusmatch.ingest.greenhouse import SourceReadError, SyncBusy, run_sync, source_network_enabled
from campusmatch.ingest.store import MODEL_KEY
from campusmatch.search.encoder import (
    EncoderUnavailable,
    checked,
    local_encoder,
    passage,
)
from campusmatch.search.daily_digest import generate
from campusmatch.settings import DIMENSIONS

LEASE_SECONDS = 120
MAX_ATTEMPTS = 5
logger = logging.getLogger("campusmatch.worker")


def claim(engine, now=None):
    now = epoch() if now is None else now
    queued = and_(tasks.c.state == "pending", tasks.c.next_attempt <= now)
    expired = and_(tasks.c.state == "running", tasks.c.lease_until <= now)
    with engine.begin() as connection:
        if connection.dialect.name == "sqlite":
            connection.execute(text("BEGIN IMMEDIATE"))
        connection.execute(
            update(tasks)
            .where(expired, tasks.c.attempts >= MAX_ATTEMPTS)
            .values(
                state="quarantined",
                lease_until=None,
                owner_token=None,
                error="lease_exhausted",
            )
        )
        task = (
            connection.execute(
                select(tasks)
                .where(or_(queued, expired), tasks.c.attempts < MAX_ATTEMPTS)
                .order_by(tasks.c.next_attempt, tasks.c.id)
                .limit(1)
                .with_for_update(skip_locked=True)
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
            "embedding_failed",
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


def work(engine, settings, once=False):
    next_nightly_poll = 0
    digest_day = None
    while True:
        now = epoch()
        if settings.data_mode == "live" and source_network_enabled() and now >= next_nightly_poll:
            for provider, boards in (("greenhouse", settings.boards), ("lever", settings.lever_boards)):
                for board in dict.fromkeys(boards):
                    try:
                        run_sync(engine, settings, board, nightly=True, provider_name=provider)
                    except (SourceReadError, SyncBusy):
                        continue
            next_nightly_poll = now + 900
        if digest_day != now // 86400:
            count = generate(engine, settings)
            digest_day = now // 86400
            logger.info("daily_digest", extra={"result_count": count})
        encoder = (
            local_encoder(settings.model_cache)
            if settings.embedding_mode == "local"
            else None
        )
        did_work = embed_once(engine, encoder) if encoder else False
        if once:
            return
        if not did_work:
            sleep(5)
