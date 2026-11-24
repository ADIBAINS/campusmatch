"""Import curated listings and summarize active postings by source."""

import csv
import os
import re

import httpx2
from sqlalchemy import case, func, insert, select, update

from campusmatch.db.core import epoch
from campusmatch.db.schema import jobs, revisions, sources
from campusmatch.ingest.greenhouse import Greenhouse, normalize_job, SourceReadError
from campusmatch.ingest.lever import Lever
from campusmatch.ingest.store import upsert_job

IDENTIFIER = re.compile(r"[A-Za-z0-9_.-]{1,64}")
CSV_FIELDS = {"id", "title", "company", "description", "location", "url"}


def import_csv(engine, board, path):
    if not IDENTIFIER.fullmatch(board):
        raise ValueError("Use a stable CSV collection name of up to 64 letters, digits, dots, underscores or hyphens.")
    source = f"csv:{board}"
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not CSV_FIELDS.issubset(reader.fieldnames or ()):
            raise ValueError("Required CSV columns: " + ", ".join(sorted(CSV_FIELDS)))
        items = []
        seen = set()
        for row in reader:
            external = (row["id"] or "").strip()
            if not IDENTIFIER.fullmatch(external) or external in seen:
                raise ValueError(f"Invalid or duplicate posting ID at CSV row {reader.line_num}")
            seen.add(external)
            item = normalize_job(board, {
                "id": external,
                "title": row["title"] or "",
                "company_name": row["company"],
                "content": row["description"],
                "location": {"name": row["location"] or ""},
                "absolute_url": row["url"] or "",
            })
            item["id"] = f"{source}:{external}"
            item["source_reference"] = {"url": item["url"], "collection": board, "id": external}
            items.append(item)
    return import_postings(engine, "csv", source, board, items)


def import_postings(engine, provider, source, board, items):
    now = epoch()
    with engine.begin() as connection:
        existing = connection.execute(
            select(sources.c.enabled).where(sources.c.id == source).with_for_update()
        ).one_or_none()
        if existing is None:
            connection.execute(insert(sources).values(
                id=source, provider=provider, board=board, mode="live", created_at=now,
            ))
        elif not existing.enabled:
            raise ValueError("Source is disabled")
        for item in items:
            upsert_job(connection, source, item, now)
        connection.execute(
            update(sources).where(sources.c.id == source).values(last_complete_at=now)
        )
    return len(items)


def fetch_corpus(engine, settings):
    if (
        os.getenv("CAMPUSMATCH_PUBLIC_SOURCE_NETWORK") != "1"
        or os.getenv("CAMPUSMATCH_PUBLIC_SOURCE_MAX_USD") != "0"
    ):
        raise ValueError("Set CAMPUSMATCH_PUBLIC_SOURCE_NETWORK=1 and CAMPUSMATCH_PUBLIC_SOURCE_MAX_USD=0 for public downloads.")
    if not (settings.boards or settings.lever_boards):
        raise ValueError("Set GREENHOUSE_BOARDS or LEVER_BOARDS before fetching.")
    errors = []
    with httpx2.Client(trust_env=False, follow_redirects=False) as client:
        for provider, prefix, boards, adapter in (
            ("greenhouse", "gh", settings.boards, Greenhouse(settings, client)),
            ("lever", "lever", settings.lever_boards, Lever(settings, client)),
        ):
            for board in dict.fromkeys(boards):
                try:
                    snapshot = adapter.fetch(board)
                    count = import_postings(engine, provider, f"{prefix}:{board}", board, snapshot.jobs)
                    print(f"Imported {count} live postings from {provider}/{board}.")
                except SourceReadError as error:
                    errors.append(f"{provider}/{board}: {error}")
    return errors


def corpus_counts(engine):
    early = (revisions.c.job_type == "internship") | revisions.c.seniority.in_(("intern", "junior"))
    with engine.connect() as connection:
        rows = connection.execute(
            select(
                sources.c.id, sources.c.provider, sources.c.mode,
                func.count(jobs.c.id).label("active"),
                func.sum(case((early, 1), else_=0)).label("early_career"),
            ).select_from(
                sources.outerjoin(
                    jobs, (jobs.c.source_id == sources.c.id) & jobs.c.active.is_(True)
                ).outerjoin(
                    revisions, (revisions.c.job_id == jobs.c.id)
                    & (revisions.c.revision == jobs.c.current_revision),
                )
            ).where(sources.c.enabled.is_(True))
            .group_by(sources.c.id, sources.c.provider, sources.c.mode)
            .order_by(sources.c.id)
        ).all()
    by_source = []
    totals = {name: {"active": 0, "early_career": 0} for name in ("fixture", "live", "synthetic")}
    for row in rows:
        provenance = "synthetic" if row.provider == "synthetic" else row.mode
        by_source.append({
            "source": row.id, "provenance": provenance,
            "active": row.active, "early_career": row.early_career,
        })
        totals[provenance]["active"] += row.active
        totals[provenance]["early_career"] += row.early_career
    return {
        "sources": by_source, "totals": totals,
        "live_shortfall": {
            "active": max(0, 2000 - totals["live"]["active"]),
            "early_career": max(0, 300 - totals["live"]["early_career"]),
        },
    }
