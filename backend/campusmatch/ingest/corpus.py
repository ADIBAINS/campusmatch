"""Import allowlisted public posting APIs and operator-supplied CSV snapshots."""

import csv
import json
import os
from pathlib import Path
from time import monotonic

import httpx2
from sqlalchemy import and_, func, insert, select

from campusmatch.db.core import epoch, make_engine
from campusmatch.db.schema import jobs, revisions, sources
from campusmatch.ingest.greenhouse import (
    MAX_PAGES,
    TOKEN,
    SourceReadError,
    board_lock,
    normalize_job,
    run_sync,
)
from campusmatch.ingest.store import upsert_job
from campusmatch.settings import Settings


def posting(
    provider, board, identifier, title, location, description, url, company=None
):
    if not identifier or len(identifier) > 80 or not TOKEN.fullmatch(board):
        raise ValueError("Invalid source identifier or board")
    row = normalize_job(
        board,
        dict(
            id=identifier,
            title=title,
            content=description,
            location={"name": location},
            absolute_url=url,
            company_name=company,
        ),
    )
    row["id"] = f"{provider}:{board}:{identifier}"
    row["source_reference"] = {
        "provider": provider,
        "board": board,
        "id": identifier,
        "url": url,
    }
    return row


def lever(client, board, allowed, timeout):
    if board not in allowed or not TOKEN.fullmatch(board):
        raise SourceReadError("Board is outside LEVER_BOARDS")
    endpoint = f"https://api.lever.co/v0/postings/{board}"
    seen = set()
    deadline = monotonic() + timeout
    for page in range(MAX_PAGES):
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise SourceReadError("Lever snapshot timed out")
        response = client.get(
            endpoint,
            params={"mode": "json", "limit": 100, "skip": 100 * page},
            timeout=remaining,
        )
        response.raise_for_status()
        rows = response.json()
        if not isinstance(rows, list) or len(rows) > 100:
            raise SourceReadError("Invalid Lever page")
        for row in rows:
            identifier = row["id"]
            if identifier in seen:
                raise SourceReadError("Duplicate Lever posting")
            seen.add(identifier)
            body = [
                row.get("description", ""),
                *(x["content"] for x in row.get("lists", [])),
                row.get("additional", ""),
            ]
            yield posting(
                "lever",
                board,
                identifier,
                row["text"],
                row["categories"].get("location", ""),
                "<br>".join(filter(None, body)),
                row["hostedUrl"],
            )
        if len(rows) < 100:
            return
    raise SourceReadError("Incomplete Lever snapshot")


def import_rows(engine, provider, board, rows):
    source = f"{provider}:{board}"
    now = epoch()
    with board_lock(engine, source), engine.begin() as conn:
        if not conn.scalar(select(sources.c.id).where(sources.c.id == source)):
            conn.execute(
                insert(sources).values(
                    id=source,
                    provider=provider,
                    board=board,
                    mode="live",
                    created_at=now,
                )
            )
        for row in rows:
            upsert_job(conn, source, row, now)


def main():
    settings = Settings()
    engine = make_engine(settings.database_url)
    for board in settings.boards:
        run_sync(engine, settings, board)
    boards = tuple(
        filter(None, (x.strip() for x in os.getenv("LEVER_BOARDS", "").split(",")))
    )
    if not settings.boards and not boards:
        print("PENDING: confirmed board allowlist for live sync")
    with httpx2.Client(follow_redirects=False) as client:
        for board in boards:
            rows = list(lever(client, board, boards, settings.source_timeout))
            import_rows(engine, "lever", board, rows)
    if path := os.getenv("CORPUS_CSV"):
        with Path(path).open(newline="", encoding="utf-8-sig") as handle:
            rows = (
                posting(
                    "csv",
                    "manual",
                    r["id"],
                    r["title"],
                    r["location"],
                    r["description"],
                    r["url"],
                    r["company"],
                )
                for r in csv.DictReader(handle)
            )
            import_rows(engine, "csv", "manual", rows)
    with engine.connect() as conn:
        query = (
            select(
                sources.c.id,
                sources.c.provider,
                sources.c.mode,
                func.count(jobs.c.id),
                func.count(jobs.c.id).filter(revisions.c.job_type == "internship"),
            )
            .select_from(sources)
            .outerjoin(jobs, and_(jobs.c.source_id == sources.c.id, jobs.c.active))
            .outerjoin(
                revisions,
                and_(
                    revisions.c.job_id == jobs.c.id,
                    revisions.c.revision == jobs.c.current_revision,
                ),
            )
            .group_by(sources.c.id, sources.c.provider, sources.c.mode)
            .order_by(sources.c.id)
        )
        live = internships = 0
        for source, provider, mode, total, interns in conn.execute(query):
            provenance = "synthetic" if provider == "synthetic" else mode
            if provenance == "live":
                live += total
                internships += interns
            print(
                json.dumps(
                    dict(
                        source=source,
                        provenance=provenance,
                        active=total,
                        internships=interns,
                    )
                )
            )
        print(
            f"Live active {live}/2000, internships {internships}/300 (early-career coverage lower bound)."
        )


if __name__ == "__main__":
    main()
