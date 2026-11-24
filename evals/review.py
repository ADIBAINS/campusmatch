"""Blinded relevance and grounding review imports and exports."""

import csv
from random import Random

from sqlalchemy import select

from campusmatch.db.schema import revisions


def read_judgments(path, *, fingerprint=None):
    judgments = {}
    with path.open(newline="") as handle:
        for row in csv.DictReader(handle):
            grade = row["grade"].strip()
            if not grade:
                continue
            if fingerprint is not None and (
                row.get("pool_fingerprint") != fingerprint
                or row.get("judgment_provenance") != "human"
            ):
                raise ValueError("Use the current pool and set judgment_provenance to human")
            if grade not in {"0", "1", "2"}:
                raise ValueError("Use grades 0, 1 and 2")
            ratings = judgments.setdefault(row["query_id"], {})
            if row["job_id"] in ratings:
                raise ValueError("Duplicate relevance judgment")
            ratings[row["job_id"]] = int(grade)
    if not judgments:
        raise ValueError("No completed human judgments found")
    return judgments


def write_csv(path, fields, rows):
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def export_review(engine, path, queries, comparison, claims, seed):
    with engine.connect() as connection:
        postings = {
            row.job_id: row
            for row in connection.execute(
                select(
                    revisions.c.job_id,
                    revisions.c.title,
                    revisions.c.company,
                    revisions.c.text,
                )
            )
        }
    rng = Random(seed)
    rows = []
    for query in queries:
        variants = comparison["per_query"][query["id"]]
        candidate_ids = sorted(
            set(query["grades"])
            | {key for result in variants.values() for key in result["ids"][:10]}
        )
        rng.shuffle(candidate_ids)
        for job_id in candidate_ids:
            job = postings[job_id]
            rows.append(
                {
                    "query_id": query["id"],
                    "split": query["split"],
                    "query": query["criteria"]["query"],
                    "filters": str(
                        {
                            key: val
                            for key, val in query["criteria"].items()
                            if key != "query"
                        }
                    ),
                    "job_id": job_id,
                    "title": job.title,
                    "company": job.company,
                    "employer_text": job.text,
                    "grade": "",
                    "notes": "",
                }
            )
    names = [
        "query_id",
        "split",
        "query",
        "filters",
        "job_id",
        "title",
        "company",
        "employer_text",
        "grade",
        "notes",
    ]
    write_csv(path / "review-relevance.csv", names, rows)
    write_csv(
        path / "review-relevance-second.csv",
        names,
        rng.sample(rows, min(30, len(rows))),
    )
    names = [
        "job_id",
        "revision",
        "field",
        "shown_fact",
        "canonical_text",
        "quotes",
        "decision",
        "notes",
    ]
    write_csv(
        path / "review-grounding.csv",
        names,
        [dict(claim, decision="", notes="") for claim in claims],
    )


def agreement(primary, second):
    keys = {(q, job) for q, values in primary.items() for job in values} & {
        (q, job) for q, values in second.items() for job in values
    }
    disagreements = [
        {
            "query_id": q,
            "job_id": job,
            "first": primary[q][job],
            "second": second[q][job],
        }
        for q, job in sorted(keys)
        if primary[q][job] != second[q][job]
    ]
    return {
        "overlap": len(keys),
        "exact_agreement": 1 - len(disagreements) / len(keys) if keys else None,
        "disagreements": disagreements,
    }


def grounding_review(path, claims):
    tally = dict.fromkeys(("supported", "unsupported", "contradicted"), 0)
    by_key = {
        (claim["job_id"], str(claim["revision"]), claim["field"]): claim
        for claim in claims
    }
    reviewed = set()
    issues = []
    with path.open(newline="") as handle:
        for row in csv.DictReader(handle):
            decision = row["decision"].strip().lower()
            if not decision:
                continue
            key = row["job_id"], row["revision"], row["field"]
            if decision not in tally or key in reviewed or key not in by_key:
                raise ValueError(
                    "Invalid grounding decision, duplicate or unrecognized claim"
                )
            claim = by_key[key]
            if any(
                row[name] != claim[name]
                for name in ("shown_fact", "canonical_text", "quotes")
            ):
                raise ValueError(
                    "Grounding review evidence differs from the pinned claim"
                )
            reviewed.add(key)
            tally[decision] += 1
            if decision != "supported":
                issues.append({"job": key[0], "field": key[2], "decision": decision})
    if not reviewed:
        raise ValueError("No completed human grounding decisions found")
    return {"tally": tally, "available": len(claims), "issues": issues}
