"""Explain a posting's verification signal without changing eligibility."""

from sqlalchemy import func, or_, select

from campusmatch.db.schema import jobs, link_checks, revisions, sources

DAY = 86_400
VERIFIED_MAX_SCORE = 15


def assess(row, now, *, recent_edits, duplicate, link, freshness_hours, threshold):
    score = 0
    reasons = []

    def flag(condition, points, message):
        nonlocal score
        if condition:
            score += points
            reasons.append(message)

    stale = now - row["last_seen"] > freshness_hours * 3600
    flag(stale, 30, "Source verification is overdue.")
    flag(now - row["first_seen"] >= 30 * DAY, 10, "First observed at least 30 days ago.")
    flag(recent_edits >= 2, 15, "At least two revisions appeared in the last seven days.")
    flag(row["pay_status"] == "unknown", 8, "Pay is unspecified.")
    flag(len(row["text"].split()) < 60, 12, "The listing has fewer than 60 words.")
    flag(duplicate, 12, "The same listing URL or text appears on another source.")
    flag(link == "dead", 60, "The public employer link returned 404 or 410.")
    if link not in {"reachable", "dead"}:
        reasons.append("No conclusive link check in the last seven days.")
    if score >= threshold:
        status = "suspect"
    elif link == "reachable" and not stale and score <= VERIFIED_MAX_SCORE:
        status = "verified"
        reasons.append("The source is current and the public employer link responded.")
    else:
        status = "unverified"
    return {
        "verification_status": status,
        "verification_score": min(score, 100),
        "verification_reasons": reasons,
    }


def evaluate(connection, row, now, *, freshness_hours, threshold):
    edits = connection.scalar(
        select(func.count()).select_from(revisions).where(
            revisions.c.job_id == row["id"], revisions.c.revision > 1,
            revisions.c.created_at.between(now - 7 * DAY, now),
        )
    )
    link = connection.scalar(
        select(link_checks.c.status).where(
            link_checks.c.job_id == row["id"], link_checks.c.revision == row["revision"],
            link_checks.c.checked_at.between(now - 7 * DAY, now),
        )
    )
    duplicate = connection.scalar(
        select(
            select(jobs.c.id)
            .select_from(jobs.join(
                revisions,
                (jobs.c.id == revisions.c.job_id) & (jobs.c.current_revision == revisions.c.revision),
            ).join(sources, sources.c.id == jobs.c.source_id))
            .where(
                jobs.c.source_id != row["source_id"], jobs.c.active.is_(True),
                sources.c.enabled.is_(True), sources.c.mode == row["source_mode"],
                or_(revisions.c.url == row["url"], revisions.c.text == row["text"]),
            ).exists()
        )
    )
    return assess(
        row, now, recent_edits=edits, duplicate=duplicate, link=link,
        freshness_hours=freshness_hours, threshold=threshold,
    )
