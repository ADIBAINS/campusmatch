"""Daily inbox, generated only for explicitly subscribed, unexpired sessions."""

from html import escape

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from campusmatch.db.core import epoch
from campusmatch.db.schema import digests, profiles, sessions
from campusmatch.search.contracts import Criteria
from campusmatch.search.service import search


def generate(engine, settings, now=None):
    now = epoch() if now is None else now
    day = now // 86400
    written = 0
    with engine.begin() as conn:
        subscribers = conn.execute(
            select(profiles.c.owner, profiles.c.preferences)
            .join(sessions)
            .where(profiles.c.digest_enabled, sessions.c.expires_at > now)
        ).all()
        builder = pg_insert if conn.dialect.name == "postgresql" else sqlite_insert
        for owner, preferences in subscribers:
            if conn.scalar(
                select(digests.c.owner).where(
                    digests.c.owner == owner, digests.c.day == day
                )
            ):
                continue
            cards, _, _ = search(
                conn, settings, owner, Criteria.model_validate(preferences)
            )
            if cards:
                references = [[card["id"], card["revision"]] for card in cards[:5]]
                inserted = conn.execute(
                    builder(digests)
                    .values(owner=owner, day=day, matches=references)
                    .on_conflict_do_nothing()
                    .returning(digests.c.owner)
                ).scalar_one_or_none()
                written += inserted is not None
    return written


def inbox(engine, settings, owner):
    with engine.connect() as conn:
        entry = conn.execute(
            select(digests.c.matches, profiles.c.preferences)
            .join(profiles, profiles.c.owner == digests.c.owner)
            .where(digests.c.owner == owner, profiles.c.digest_enabled)
            .order_by(digests.c.day.desc())
            .limit(1)
        ).first()
        items = []
        if entry:
            cards, _, _ = search(
                conn, settings, owner, Criteria.model_validate(entry.preferences)
            )
            current = {(c["id"], c["revision"]): c for c in cards}
            for ref in entry.matches:
                card = current.get(tuple(ref))
                if card:
                    quotes = [
                        e["quote"]
                        for e in card["evidence"]
                        if e["field"] in {"pay", "location", "eligibility"}
                    ]
                    quote = quotes[0] if quotes else "Employer evidence unavailable."
                    items.append(
                        f'<li><a href="{escape(card["url"])}">{escape(card["title"])}</a> · {escape(card["company"])}<p>{escape(quote)}</p></li>'
                    )
    content = (
        "<ul>" + "".join(items) + "</ul>" if items else "<p>No current matches.</p>"
    )
    return (
        "<!doctype html><html lang='en'><title>CampusMatch inbox</title><main><h1>Daily matches</h1>"
        + content
        + "</main></html>"
    )
