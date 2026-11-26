"""Observe public hosted posting links for explicitly allowlisted boards."""

import re
from urllib.parse import urlsplit

import httpx2
from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from campusmatch.db.core import epoch
from campusmatch.db.schema import jobs, link_checks, revisions, sources
from campusmatch.ingest.board_config import public_boards
from campusmatch.ingest.greenhouse import TOKEN, source_network_enabled
from campusmatch.search.verification import DAY


def probe_target(posting):
    stored = urlsplit(posting.url)
    if stored.scheme != "https" or not TOKEN.fullmatch(posting.board):
        return None
    if posting.provider == "greenhouse" and re.fullmatch(r"[0-9]+", posting.external_id):
        hosts = {"boards.greenhouse.io", "job-boards.greenhouse.io"}
        path = f"/{posting.board}/jobs/{posting.external_id}"
    elif posting.provider in {"lever", "lever_eu"} and TOKEN.fullmatch(posting.external_id):
        hosts = {"jobs.eu.lever.co" if posting.provider == "lever_eu" else "jobs.lever.co"}
        path = f"/{posting.board}/{posting.external_id}"
    elif posting.provider == "ashby" and TOKEN.fullmatch(posting.external_id):
        hosts = {"jobs.ashbyhq.com"}
        path = f"/{posting.board}/{posting.external_id}"
    else:
        return None
    if stored.netloc not in hosts or stored.path.rstrip("/") != path:
        return None
    # Reconstruct the URL without any query, fragment, or user-supplied redirect.
    return f"https://{stored.netloc}{path}"


def observe(engine, settings, limit, *, client=None):
    if not 1 <= limit <= 200:
        raise ValueError("Choose a link check limit from 1 to 200.")
    if client is None:
        if settings.data_mode != "live" or not source_network_enabled():
            raise ValueError("Link checks require live mode, public source networking and a zero spending ceiling.")
        with httpx2.Client(trust_env=False, follow_redirects=False) as http:
            return observe(engine, settings, limit, client=http)

    checked_at = epoch()
    with engine.connect() as connection:
        rows = connection.execute(
            select(
                jobs.c.id, jobs.c.external_id, revisions.c.revision, revisions.c.url,
                sources.c.provider, sources.c.board,
            ).select_from(
                jobs.join(revisions, and_(
                    jobs.c.id == revisions.c.job_id, jobs.c.current_revision == revisions.c.revision,
                )).join(sources, sources.c.id == jobs.c.source_id).outerjoin(
                    link_checks, and_(
                        link_checks.c.job_id == revisions.c.job_id,
                        link_checks.c.revision == revisions.c.revision,
                    ),
                )
            ).where(
                jobs.c.active.is_(True), sources.c.enabled.is_(True), sources.c.mode == "live",
                or_(
                    *(
                        and_(sources.c.provider == provider, sources.c.board.in_(boards))
                        for provider, boards in public_boards(settings)
                    ),
                ),
                or_(link_checks.c.checked_at.is_(None), link_checks.c.checked_at <= checked_at - DAY),
            ).order_by(revisions.c.job_type != "internship", jobs.c.id)
        ).all()
    results = dict.fromkeys(("reachable", "dead", "unknown"), 0)
    for row in rows:
        target = probe_target(row)
        if target is None:
            continue
        try:
            response = client.head(target, timeout=min(settings.source_timeout, 5))
        except (httpx2.HTTPError, OSError):
            status = "unknown"
        else:
            status = (
                "reachable" if 200 <= response.status_code < 300
                else "dead" if response.status_code in {404, 410}
                else "unknown"
            )
        with engine.begin() as connection:
            insert = pg_insert if connection.dialect.name == "postgresql" else sqlite_insert
            statement = insert(link_checks).values(
                job_id=row.id, revision=row.revision, status=status, checked_at=checked_at,
            )
            connection.execute(statement.on_conflict_do_update(
                index_elements=[link_checks.c.job_id, link_checks.c.revision],
                set_={"status": statement.excluded.status, "checked_at": statement.excluded.checked_at},
                where=link_checks.c.checked_at < statement.excluded.checked_at,
            ))
        results[status] += 1
        if sum(results.values()) == limit:
            break
    return results
