"""Explainable screening signals. An unknown observation is never a failed link."""

from sqlalchemy import select

from campusmatch.db.schema import jobs, link_checks, revisions

SUSPECT_THRESHOLD = 3


def classify(row, now, stale_hours, duplicate, link):
    reasons = []
    if now - row["first_seen"] >= 90 * 86400:
        reasons.append("Listed for at least 90 days")
    if now - row["last_seen"] > stale_hours * 3600:
        reasons.append("Source verification overdue")
    if row["revision"] >= 6:
        reasons.append("At least six content revisions")
    if row["pay_status"] == "unknown":
        reasons.append("Pay unspecified")
    if len(row["text"].split()) < 20:
        reasons.append("Fewer than 20 words of employer text")
    if duplicate:
        reasons.append("Same employer URL on another source")
    score = len(reasons)
    if link == "dead":
        score += SUSPECT_THRESHOLD
        reasons.append("Apply link observed unavailable")
    status = (
        "suspect"
        if score >= SUSPECT_THRESHOLD
        else "unverified"
        if score or link != "live"
        else "verified"
    )
    if link is None:
        reasons.append("No recent apply-link observation")
    return {
        "verification_status": status,
        "verification_reasons": reasons,
        "verification_score": score,
    }


def signals(conn, row, now, stale_hours):
    duplicate = conn.scalar(
        select(jobs.c.id)
        .join(
            revisions,
            (revisions.c.job_id == jobs.c.id)
            & (revisions.c.revision == jobs.c.current_revision),
        )
        .where(
            jobs.c.active,
            jobs.c.source_id != row["source_id"],
            revisions.c.url == row["url"],
        )
        .limit(1)
    )
    link = conn.scalar(
        select(link_checks.c.status).where(
            link_checks.c.job_id == row["id"],
            link_checks.c.revision == row["revision"],
            link_checks.c.checked_at.between(now - stale_hours * 3600, now),
        )
    )
    return classify(row, now, stale_hours, bool(duplicate), link)
