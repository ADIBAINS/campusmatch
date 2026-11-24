"""Load authored fixture scenarios and separately labeled synthetic ranking jobs."""

import json
from pathlib import Path

from sqlalchemy import insert, select, update

from campusmatch.db.core import epoch
from campusmatch.db.schema import embeddings, jobs, revisions, skills, sources
from campusmatch.ingest.fixtures import seed
from campusmatch.ingest.greenhouse import AMOUNT
from campusmatch.ingest.store import upsert_job
from campusmatch.search.encoder import checked, passage
from campusmatch.settings import DIMENSIONS, FIXTURE_TIME

CORPORA = Path(__file__).parent / "corpora"


def read(name):
    return json.loads((CORPORA / f"{name}.json").read_text())


def add_synthetic(engine, *, count=None):
    now = epoch(FIXTURE_TIME)
    source = "ranking-synthetic-v1"
    templates = read("benchmark-postings")
    synthetic = templates
    if count is not None:
        source = "p2-synthetic-topup"
        synthetic = [
            dict(
                templates[index % len(templates)],
                id=f"p2-synthetic-{index + 1:04d}",
                company=f"Synthetic employer {index + 1:04d}",
            )
            for index in range(count)
        ]
    with engine.begin() as connection:
        if connection.scalar(select(sources.c.id).where(sources.c.id == source)) is None:
            connection.execute(
                insert(sources).values(
                    id=source,
                    provider="synthetic",
                    board=source,
                    mode="fixture",
                    created_at=now,
                    last_complete_at=now,
                )
            )
        for item in synthetic:
            mode, place = item["location"]
            location = (
                f"Work from our {place} office."
                if mode == "office"
                else {
                    "IN": "Remote within India.",
                    "US": "Remote within the US only.",
                    "WORLD": "Work remotely worldwide.",
                }[place]
            )
            pay = item["pay"]
            grad = (
                f"Students graduating in {', '.join(map(str, item['years']))} can apply."
                if item["years"]
                else ""
            )
            tech = "Skills used " + ", ".join(item["skills"]) + "."
            text = " ".join(
                filter(None, (item["responsibilities"], location, pay, grad, tech))
            )
            pay_amount = AMOUNT.search(pay)
            amounts = {}
            if pay_amount:
                amount = int(pay_amount["min"].replace(",", ""))
                amounts = {
                    "pay_min": amount,
                    "pay_max": amount,
                    "currency": pay_amount["currency"],
                    "period": pay_amount["period"],
                }
            upsert_job(
                connection,
                source,
                {
                    "id": item["id"],
                    "title": item["title"],
                    "company": item["company"],
                    "text": text,
                    "url": f"https://example.org/campusmatch-evaluation/{item['id']}",
                    "role": item["role"],
                    "location": [mode, place],
                    "years": item["years"],
                    "skills": item["skills"],
                    "seniority": item.get("seniority", "intern"),
                    "pay_status": "unpaid"
                    if pay.startswith("Unpaid")
                    else "paid"
                    if pay
                    else "unknown",
                    **amounts,
                    "evidence": {
                        field: span
                        for field, span in (
                            ("location", location),
                            ("pay", pay),
                            ("eligibility", grad),
                            ("skills", tech),
                        )
                        if span
                    },
                },
                now,
                enqueue=False,
            )
        if count is not None:
            connection.execute(
                update(jobs)
                .where(jobs.c.source_id == source, jobs.c.id.not_in([item["id"] for item in synthetic]))
                .values(active=False)
            )
    return len(synthetic)


def index_corpus(engine, encoder, model_key):
    with engine.begin() as connection:
        rows = (
            connection.execute(
                select(revisions).join(
                    jobs,
                    (jobs.c.id == revisions.c.job_id)
                    & (jobs.c.current_revision == revisions.c.revision),
                )
            )
            .mappings()
            .all()
        )
        for row in rows:
            labels = connection.scalars(
                select(skills.c.skill)
                .where(
                    skills.c.job_id == row["job_id"],
                    skills.c.revision == row["revision"],
                )
                .order_by(skills.c.skill)
            ).all()
            vector = checked(encoder.encode(passage(row["title"], row["text"], labels)))
            connection.execute(
                insert(embeddings).values(
                    job_id=row["job_id"],
                    revision=row["revision"],
                    model=model_key,
                    dimensions=DIMENSIONS,
                    vector=vector,
                )
            )
    return len(rows)


def seed_ranking(engine):
    return seed(engine) + add_synthetic(engine)
