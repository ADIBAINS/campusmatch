from collections import Counter

from sqlalchemy import and_, select

from campusmatch.db.schema import eligibility, jobs, locations, revisions, skills, sources
from campusmatch.ingest.board_config import BOARD_SETTINGS
from campusmatch.ingest.store import revision_hash, upsert_job
from campusmatch.ingest.version import NORMALIZER_VERSION


def normalize_source(provider, board, source_fields):
    if not isinstance(source_fields, dict):
        raise ValueError("missing_source_fields")
    if provider == "greenhouse":
        from campusmatch.ingest.greenhouse import normalize_job

        return normalize_job(board, source_fields)
    if provider in {"lever", "lever_eu"}:
        from campusmatch.ingest.lever import normalize_lever

        return normalize_lever(board, source_fields, provider)
    if provider == "ashby":
        from campusmatch.ingest.ashby import normalize_ashby

        return normalize_ashby(board, source_fields)
    raise ValueError("unsupported_provider")


def _load_current_facts(engine, rows):
    facts = {
        (row["id"], row["current_revision"]): {
            "locations": [],
            "eligible_years": [],
            "denied_years": [],
            "skills": [],
        }
        for row in rows
    }
    job_ids = list(dict.fromkeys(row["id"] for row in rows))
    with engine.connect() as connection:
        for offset in range(0, len(job_ids), 500):
            batch = job_ids[offset : offset + 500]
            for record in connection.execute(
                select(
                    locations.c.job_id,
                    locations.c.revision,
                    locations.c.mode,
                    locations.c.place,
                ).where(locations.c.job_id.in_(batch))
            ).mappings():
                key = (record["job_id"], record["revision"])
                if key in facts:
                    facts[key]["locations"].append(
                        {"mode": record["mode"], "place": record["place"]}
                    )
            for record in connection.execute(
                select(
                    eligibility.c.job_id,
                    eligibility.c.revision,
                    eligibility.c.year,
                    eligibility.c.allowed,
                ).where(eligibility.c.job_id.in_(batch))
            ).mappings():
                key = (record["job_id"], record["revision"])
                if key in facts:
                    key_name = "eligible_years" if record["allowed"] else "denied_years"
                    facts[key][key_name].append(record["year"])
            for record in connection.execute(
                select(
                    skills.c.job_id,
                    skills.c.revision,
                    skills.c.skill,
                ).where(skills.c.job_id.in_(batch))
            ).mappings():
                key = (record["job_id"], record["revision"])
                if key in facts:
                    facts[key]["skills"].append(record["skill"])
    for item in facts.values():
        item["locations"].sort(key=lambda value: (value["mode"], value["place"]))
        item["eligible_years"].sort()
        item["denied_years"].sort()
        item["skills"].sort()
    return facts


def _snapshot(values, revision, normalizer_version, facts=None):
    return {
        "revision": revision,
        "normalizer_version": normalizer_version,
        "title": values.get("title"),
        "company": values.get("company"),
        "classification": {
            "role": values.get("role"),
            "seniority": values.get("seniority"),
            "technical_status": values.get("technical_status"),
            "job_type": values.get("job_type"),
        },
        "pay": {
            "status": values.get("pay_status"),
            "minimum": values.get("pay_min"),
            "maximum": values.get("pay_max"),
            "currency": values.get("currency"),
            "period": values.get("period"),
        },
        "board_fields": values.get("board_fields"),
        "source_created_at": values.get("source_created_at"),
        "locations": (
            facts["locations"]
            if facts is not None
            else [
                {"mode": mode, "place": place}
                for mode, place in values.get("locations", [])
            ]
        ),
        "eligible_years": (
            facts["eligible_years"] if facts is not None else values.get("years", [])
        ),
        "denied_years": (
            facts["denied_years"]
            if facts is not None
            else values.get("denied_years", [])
        ),
        "skills": facts["skills"] if facts is not None else values.get("skills", []),
    }


def reparse_current(engine, *, apply=False, now):
    with engine.connect() as connection:
        rows = connection.execute(
            select(
                jobs.c.id,
                jobs.c.source_id,
                jobs.c.current_revision,
                revisions.c.hash,
                revisions.c.normalizer_version,
                revisions.c.title,
                revisions.c.company,
                revisions.c.role,
                revisions.c.job_type,
                revisions.c.pay_status,
                revisions.c.pay_min,
                revisions.c.pay_max,
                revisions.c.currency,
                revisions.c.period,
                revisions.c.seniority,
                revisions.c.technical_status,
                revisions.c.source_created_at,
                revisions.c.board_fields,
                revisions.c.source_fields,
                sources.c.provider,
                sources.c.board,
            )
            .join(
                revisions,
                and_(
                    revisions.c.job_id == jobs.c.id,
                    revisions.c.revision == jobs.c.current_revision,
                ),
            )
            .join(sources, sources.c.id == jobs.c.source_id)
            .order_by(jobs.c.id)
        ).mappings().all()

    stale_rows = [
        row for row in rows if row["normalizer_version"] != NORMALIZER_VERSION
    ]
    current_facts = _load_current_facts(engine, stale_rows)
    skipped = Counter()
    errors = []
    items = []
    would_reparse = reparsed = 0
    for row in stale_rows:
        before = _snapshot(
            row,
            row["current_revision"],
            row["normalizer_version"],
            current_facts[(row["id"], row["current_revision"])],
        )
        if row["source_fields"] is None:
            skipped["missing_source_fields"] += 1
            items.append(
                {
                    "job_id": row["id"],
                    "provider": row["provider"],
                    "board": row["board"],
                    "status": "skipped",
                    "reason": "missing_source_fields",
                    "before": before,
                    "after": None,
                }
            )
            continue
        if row["provider"] not in BOARD_SETTINGS:
            skipped["unsupported_provider"] += 1
            items.append(
                {
                    "job_id": row["id"],
                    "provider": row["provider"],
                    "board": row["board"],
                    "status": "skipped",
                    "reason": "unsupported_provider",
                    "before": before,
                    "after": None,
                }
            )
            continue
        try:
            job = normalize_source(
                row["provider"], row["board"], row["source_fields"]
            )
            if job["id"] != row["id"]:
                raise ValueError("source_identity_changed")
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            errors.append({"job_id": row["id"], "error_type": type(error).__name__})
            items.append(
                {
                    "job_id": row["id"],
                    "provider": row["provider"],
                    "board": row["board"],
                    "status": "error",
                    "error_type": type(error).__name__,
                    "before": before,
                    "after": None,
                }
            )
            continue

        would_reparse += 1
        after_revision = row["current_revision"] + (
            revision_hash(job) != row["hash"]
        )
        after = _snapshot(
            job,
            after_revision,
            NORMALIZER_VERSION,
        )
        item = {
            "job_id": row["id"],
            "provider": row["provider"],
            "board": row["board"],
            "status": "would_reparse" if not apply else "reparsed",
            "before": before,
            "after": after,
        }
        if not apply:
            items.append(item)
            continue

        with engine.begin() as connection:
            current = connection.execute(
                select(jobs.c.current_revision)
                .where(jobs.c.id == row["id"])
                .with_for_update()
            ).scalar_one_or_none()
            if current != row["current_revision"]:
                skipped["changed_during_reparse"] += 1
                item["status"] = "skipped"
                item["reason"] = "changed_during_reparse"
                item["after"] = None
                items.append(item)
                continue
            # Reprocessing stored fields is not a new employer observation.
            revision = upsert_job(
                connection,
                row["source_id"],
                job,
                now,
                preserve_observation=True,
            )
        item["after"]["revision"] = revision
        items.append(item)
        reparsed += 1

    return {
        "mode": "apply" if apply else "dry-run",
        "normalizer_version": NORMALIZER_VERSION,
        "scanned": len(rows),
        "stale": len(stale_rows),
        "already_current": len(rows) - len(stale_rows),
        "would_reparse": would_reparse,
        "reparsed": reparsed,
        "skipped": dict(sorted(skipped.items())),
        "errors": errors,
        "items": items,
    }
