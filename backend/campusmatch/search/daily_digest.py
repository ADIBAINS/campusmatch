"""Generate one private, evidence-backed inbox digest per profile and UTC day."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from campusmatch.db.core import epoch
from campusmatch.db.schema import digests, profiles, sessions
from campusmatch.search.contracts import Criteria
from campusmatch.search.repository import job_details
from campusmatch.search.service import search

DAILY_LIMIT = 5
REASON_FIELDS = {"skills": "Skills", "location": "Location", "pay": "Compensation", "eligibility": "Eligibility"}


def reason(card):
    spans = card["evidence"]
    for field, label in REASON_FIELDS.items():
        quote = next((span["quote"] for span in spans if span["field"] == field), None)
        if quote:
            return f"{label} · {quote}"
    return "Matches your saved search filters."


def generate(engine, settings):
    now = epoch()
    day = datetime.fromtimestamp(now, UTC).date()
    with engine.connect() as connection:
        owners = connection.scalars(
            select(profiles.c.owner).join(sessions, sessions.c.id == profiles.c.owner)
            .where(profiles.c.digest_enabled.is_(True), sessions.c.expires_at > now)
        ).all()
    added = 0
    for owner in owners:
        with engine.begin() as connection:
            preferences = connection.scalar(
                select(profiles.c.preferences)
                .where(profiles.c.owner == owner, profiles.c.digest_enabled.is_(True))
                .with_for_update()
            )
            if preferences is None:
                continue
            identity = {"owner": owner, "day": day, "mode": settings.data_mode}
            if connection.scalar(select(digests.c.owner).filter_by(**identity)):
                continue
            criteria = Criteria.model_validate(preferences)
            cards, _, _ = search(connection, settings, owner, criteria)
            if cards:
                insert = pg_insert if connection.dialect.name == "postgresql" else sqlite_insert
                created = connection.scalar(
                    insert(digests).values(
                        **identity,
                        matches=[
                            {"id": card["id"], "revision": card["revision"]}
                            for card in cards[:DAILY_LIMIT]
                        ],
                    ).on_conflict_do_nothing().returning(digests.c.owner)
                )
                added += created is not None
    return added


def inbox(connection, settings, owner):
    row = connection.execute(
        select(digests.c.day, digests.c.matches)
        .where(digests.c.owner == owner, digests.c.mode == settings.data_mode)
        .order_by(digests.c.day.desc()).limit(1)
    ).one_or_none()
    if row is None:
        return {"day": None, "matches": []}
    preferences = connection.scalar(
        select(profiles.c.preferences).where(profiles.c.owner == owner)
    )
    graduation_year = (preferences or {}).get("graduation_year")
    matches = []
    for ref in row.matches:
        card = job_details(connection, settings, owner, ref["id"], graduation_year)
        if (
            card is not None and card["revision"] == ref["revision"]
            and card["status"] == "open" and card["feedback"] != "hidden"
        ):
            matches.append({"card": card, "reason": reason(card)})
    return {"day": row.day, "matches": matches}
