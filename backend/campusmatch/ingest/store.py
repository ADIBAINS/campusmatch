import hashlib
import json

from sqlalchemy import and_, func, insert, literal_column, select, update

from campusmatch.search.contracts import SKILL_TOKENS
from campusmatch.db.schema import (
    eligibility,
    evidence,
    jobs,
    locations,
    revisions,
    skills,
    tasks,
)
from campusmatch.ingest.version import NORMALIZER_VERSION
from campusmatch.settings import EMBEDDING_MODEL, EMBEDDING_REVISION, ROOT

MODEL_KEY = f"{EMBEDDING_MODEL}@{EMBEDDING_REVISION}"
FIXTURES = ROOT / "evals/fixtures/listings.json"


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def revision_hash(job, normalizer_version=NORMALIZER_VERSION):
    content = {
        k: v for k, v in job.items() if k not in {"closed", "source_reference"}
    }
    return digest(content | {"normalizer_version": normalizer_version})


def upsert_snapshot(connection, source, postings, observed_at):
    """Touch unchanged jobs in batches while retaining normal revision writes."""
    current = dict(connection.execute(
        select(jobs.c.id, revisions.c.hash)
        .join(revisions, and_(
            revisions.c.job_id == jobs.c.id,
            revisions.c.revision == jobs.c.current_revision,
        ))
        .where(jobs.c.source_id == source)
        .order_by(jobs.c.id)
        .with_for_update(of=jobs)
    ).tuples().all())
    unchanged = {True: [], False: []}
    for posting in postings:
        if current.get(posting["id"]) == revision_hash(posting):
            unchanged[not posting.get("closed", False)].append(posting["id"])
        else:
            upsert_job(connection, source, posting, observed_at)
    for active, ids in unchanged.items():
        for start in range(0, len(ids), 500):
            connection.execute(update(jobs).where(
                jobs.c.id.in_(ids[start:start + 500]),
            ).values(active=active, last_seen=observed_at, misses=0))


def upsert_job(
    connection,
    source,
    job,
    now,
    *,
    enqueue=True,
    queued_at=None,
    preserve_observation=False,
):
    job_id = job["id"]
    current = (
        connection.execute(select(jobs).where(jobs.c.id == job_id).with_for_update())
        .mappings()
        .one_or_none()
    )
    if current is None:
        connection.execute(
            insert(jobs).values(
                id=job_id,
                source_id=source,
                external_id=job.get("external_id", job_id),
                active=True,
                first_seen=now,
                last_seen=now,
                misses=0,
            )
        )
    elif current["source_id"] != source:
        raise ValueError("Job identity belongs to a different source")

    previous = current["current_revision"] if current else None
    content_hash = revision_hash(job)
    old_hash = (
        connection.scalar(
            select(revisions.c.hash).where(
                revisions.c.job_id == job_id,
                revisions.c.revision == previous,
            )
        )
        if previous
        else None
    )
    revision = previous
    if content_hash != old_hash:
        revision = (previous or 0) + 1
        alias = " ".join(
            job["skills"]
            + [SKILL_TOKENS[item] for item in job["skills"] if item in SKILL_TOKENS]
        )
        if "go" in job["skills"]:
            alias += " golang"
        fts = None
        if connection.dialect.name == "postgresql":

            def weighted(value, weight):
                return func.setweight(
                    func.to_tsvector(literal_column("'english'::regconfig"), value),
                    literal_column(f"'{weight}'::\"char\""),
                )

            fts = (
                weighted(job["title"], "A")
                .op("||")(weighted(f"{job['role']} {alias}", "B"))
                .op("||")(weighted(job["text"], "D"))
            )
        ref = {"job_id": job_id, "revision": revision}
        connection.execute(
            insert(revisions).values(
                **ref,
                hash=content_hash,
                normalizer_version=NORMALIZER_VERSION,
                text=job["text"],
                created_at=now,
                title=job["title"],
                company=job["company"],
                url=job["url"],
                role=job["role"],
                job_type=job.get("job_type", "internship"),
                pay_status=job["pay_status"],
                pay_min=job.get("pay_min"),
                pay_max=job.get("pay_max"),
                currency=job.get("currency"),
                period=job.get("period"),
                seniority=job.get("seniority", "intern"),
                source_fields=job.get("source_fields"),
                board_fields=job.get("board_fields"),
                technical_status=job.get(
                    "technical_status",
                    "technical" if "discipline" in job.get("evidence", {}) else "uncertain",
                ),
                source_created_at=job.get("source_created_at"),
                search_aliases=alias.strip(),
                search_vector=fts,
                source_reference=job.get("source_reference", {"url": job["url"]}),
            )
        )
        for mode, place in job.get(
            "locations", [job["location"]] if job.get("location") else []
        ):
            connection.execute(insert(locations).values(**ref, mode=mode, place=place))
        for skill in job["skills"]:
            connection.execute(insert(skills).values(**ref, skill=skill))
        for year in job["years"]:
            connection.execute(
                insert(eligibility).values(**ref, year=year, allowed=True)
            )
        for year in job.get("denied_years", []):
            connection.execute(
                insert(eligibility).values(**ref, year=year, allowed=False)
            )
        for field, spans in job["evidence"].items():
            quotes_by_start = {}
            for quote in [spans] if isinstance(spans, str) else spans:
                start = job["text"].index(quote)
                if len(quote) > len(quotes_by_start.get(start, "")):
                    # Multiple matches can share a prefix, and the start is the key.
                    quotes_by_start[start] = quote
            for start, quote in quotes_by_start.items():
                connection.execute(
                    insert(evidence).values(
                        **ref,
                        field=field,
                        start=start,
                        end=start + len(quote),
                        quote=quote,
                        source_kind="employer_quote",
                    )
                )
        if enqueue and job.get("job_type", "internship") == "internship":
            connection.execute(
                insert(tasks).values(
                    id=f"{job_id}:{revision}",
                    **ref,
                    model=MODEL_KEY,
                    state="pending",
                    attempts=0,
                    next_attempt=now if queued_at is None else queued_at,
                )
            )
    values = {"current_revision": revision}
    if not preserve_observation:
        values.update(
            active=not job.get("closed", False),
            last_seen=now,
            misses=0,
        )
    connection.execute(update(jobs).where(jobs.c.id == job_id).values(**values))
    return revision
