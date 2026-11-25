"""Generate one private, evidence-backed inbox digest per profile and UTC day."""

from datetime import UTC, datetime
import html
import hashlib
import hmac
import logging
from urllib.parse import quote

from sqlalchemy import delete, insert, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from campusmatch.db.core import epoch
from campusmatch.api.email import EmailDeliveryError, EmailMessage
from campusmatch.db.schema import (
    auth_accounts,
    auth_tokens,
    digests,
    email_digest_deliveries,
    profiles,
    sessions,
)
from campusmatch.search.contracts import Criteria
from campusmatch.search.repository import job_details
from campusmatch.search.service import search

DAILY_LIMIT = 5
UNSUBSCRIBE_AGE = 90 * 24 * 3600
REASON_FIELDS = {"skills": "Skills", "location": "Location", "pay": "Compensation", "eligibility": "Eligibility"}
logger = logging.getLogger("campusmatch.email")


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
            .where(
                or_(profiles.c.digest_enabled.is_(True), profiles.c.digest_email.is_(True)),
                sessions.c.expires_at > now,
            )
        ).all()
    added = 0
    for owner in owners:
        with engine.begin() as connection:
            preferences = connection.scalar(
                select(profiles.c.preferences)
                .where(
                    profiles.c.owner == owner,
                    or_(
                        profiles.c.digest_enabled.is_(True),
                        profiles.c.digest_email.is_(True),
                    ),
                )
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


def email_unsubscribe_token(settings, account_id, day, mode):
    message = f"digest-unsubscribe:{account_id}:{day}:{mode}".encode()
    return hmac.new(settings.secret.encode(), message, hashlib.sha256).hexdigest()


def email_digest_message(cards, settings, unsubscribe):
    entries = []
    text_entries = []
    for card in cards:
        role_url = (
            f"{settings.origin.rstrip('/')}/search/?job={quote(card['id'], safe='')}"
        )
        plain_title = " ".join(card["title"].split())
        plain_company = " ".join(card["company"].split())
        title = html.escape(plain_title)
        company = html.escape(plain_company)
        safe_role_url = html.escape(role_url, quote=True)
        entries.append(f'<li><a href="{safe_role_url}">{title}</a> — {company}</li>')
        text_entries.append(
            f"- {plain_title} — {plain_company}\n  View role details: {role_url}"
        )
    notice = (
        "<p><strong>Fixture demo:</strong> these listings are fictional.</p>"
        if settings.data_mode == "fixture"
        else ""
    )
    safe_unsubscribe = html.escape(unsubscribe, quote=True)
    text_notice = (
        "Fixture demo: these listings are fictional.\n\n"
        if settings.data_mode == "fixture"
        else ""
    )
    return EmailMessage(
        subject="New roles match your CampusMatch search",
        text=(
            f"{text_notice}New roles match your saved search:\n\n"
            + "\n\n".join(text_entries)
            + f"\n\nTurn off email alerts: {unsubscribe}"
        ),
        html=(
            f"{notice}<p>New roles match your saved search:</p>"
            f"<ul>{''.join(entries)}</ul>"
            f'<p><a href="{safe_unsubscribe}">Turn off email alerts</a></p>'
        ),
        link=unsubscribe,
    )


def send_email_digests(engine, settings, provider):
    if not provider.available:
        return 0
    now = epoch()
    day = datetime.fromtimestamp(now, UTC).date()
    with engine.connect() as connection:
        recipients = connection.execute(
            select(
                profiles.c.owner,
                auth_accounts.c.account_id,
                auth_accounts.c.email,
                digests.c.day,
                digests.c.matches,
            )
            .join(auth_accounts, auth_accounts.c.owner == profiles.c.owner)
            .join(digests, digests.c.owner == profiles.c.owner)
            .where(
                profiles.c.digest_email.is_(True),
                auth_accounts.c.email_verified_at.is_not(None),
                digests.c.day == day,
                digests.c.mode == settings.data_mode,
            )
        ).mappings().all()
    delivered = 0
    for recipient in recipients:
        identity = {
            "owner": recipient["owner"],
            "day": day,
            "mode": settings.data_mode,
        }
        unsubscribe = email_unsubscribe_token(
            settings, recipient["account_id"], day, settings.data_mode
        )
        token_hash = hashlib.sha256(
            (settings.secret + unsubscribe).encode()
        ).hexdigest()
        idempotency_key = hashlib.sha256(
            f"daily-digest:{recipient['owner']}:{day}:{settings.data_mode}".encode()
        ).hexdigest()
        with engine.begin() as connection:
            insert_for = (
                pg_insert(email_digest_deliveries)
                if connection.dialect.name == "postgresql"
                else sqlite_insert(email_digest_deliveries)
            )
            connection.execute(
                insert_for
                .values(**identity, status="pending", sent_at=None)
                .on_conflict_do_nothing()
            )
            status = connection.scalar(
                select(email_digest_deliveries.c.status).filter_by(**identity)
            )
            if status in {"sent", "skipped"}:
                continue
            connection.execute(
                (
                    pg_insert(auth_tokens)
                    if connection.dialect.name == "postgresql"
                    else sqlite_insert(auth_tokens)
                )
                .values(
                    token_hash=token_hash,
                    account_id=recipient["account_id"],
                    purpose="digest_unsubscribe",
                    expires_at=now + UNSUBSCRIBE_AGE,
                )
                .on_conflict_do_nothing()
            )
        with engine.connect() as connection:
            preferences = connection.scalar(
                select(profiles.c.preferences).where(
                    profiles.c.owner == recipient["owner"]
                )
            )
            graduation_year = (preferences or {}).get("graduation_year")
            cards = []
            for reference in recipient["matches"]:
                card = job_details(
                    connection,
                    settings,
                    recipient["owner"],
                    reference["id"],
                    graduation_year,
                )
                if (
                    card is not None
                    and card["revision"] == reference["revision"]
                    and card["status"] == "open"
                    and card["feedback"] != "hidden"
                ):
                    cards.append(card)
        if not cards:
            with engine.begin() as connection:
                connection.execute(
                    update(email_digest_deliveries)
                    .where(
                        email_digest_deliveries.c.owner == recipient["owner"],
                        email_digest_deliveries.c.day == day,
                        email_digest_deliveries.c.mode == settings.data_mode,
                    )
                    .values(status="skipped", sent_at=None)
                )
            continue
        link = f"{settings.origin}/unsubscribe/?token={unsubscribe}"
        try:
            provider.send(
                recipient["email"],
                email_digest_message(cards, settings, link),
                idempotency_key,
            )
        except EmailDeliveryError:
            logger.error(
                "email_digest_delivery_failed",
                extra={"delivery_key": idempotency_key[:16]},
            )
            continue
        with engine.begin() as connection:
            connection.execute(
                update(email_digest_deliveries)
                .where(
                    email_digest_deliveries.c.owner == recipient["owner"],
                    email_digest_deliveries.c.day == day,
                    email_digest_deliveries.c.mode == settings.data_mode,
                )
                .values(status="sent", sent_at=now)
            )
        delivered += 1
    return delivered


def inbox(connection, settings, owner):
    if not connection.scalar(
        select(profiles.c.digest_enabled).where(profiles.c.owner == owner)
    ):
        return {"day": None, "matches": []}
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
