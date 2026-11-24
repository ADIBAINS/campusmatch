from fastapi import HTTPException
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from campusmatch.db.core import epoch
from campusmatch.db.schema import feedback, profiles, sessions
from campusmatch.search.repository import job_details


def upsert(connection, table):
    return (pg_insert if connection.dialect.name == "postgresql" else sqlite_insert)(
        table
    )


def set_feedback(connection, settings, owner, job_id, state, reason=None):
    if job_details(connection, settings, owner, job_id) is None:
        raise HTTPException(404, "Job not found")
    if state == "clear":
        connection.execute(
            delete(feedback).where(
                feedback.c.job_id == job_id, feedback.c.owner == owner
            )
        )
        return
    values = {"state": state, "reason": reason if state == "hidden" else None}
    connection.execute(
        upsert(connection, feedback)
        .values(owner=owner, job_id=job_id, created_at=epoch(), **values)
        .on_conflict_do_update(
            index_elements=[feedback.c.owner, feedback.c.job_id], set_=values
        )
    )


def save_profile(connection, owner, preferences):
    values = {"preferences": preferences.model_dump(), "consented_at": epoch()}
    connection.execute(
        upsert(connection, profiles)
        .values(owner=owner, **values)
        .on_conflict_do_update(index_elements=[profiles.c.owner], set_=values)
    )


def delete_owner(connection, owner):
    connection.execute(delete(sessions).where(sessions.c.id == owner))
