"""P2 retrieval comparison and blinded review pool."""

import csv
import json
from random import Random

from sqlalchemy import select

from campusmatch.db.schema import embeddings, jobs, revisions, sources
from campusmatch.ingest.store import digest
from campusmatch.settings import ROOT
from evals.ranking import compare, pooled_ids
from evals.review import read_judgments, write_csv

GOLD = ROOT / "evals/gold/intents.json"


def spreadsheet_text(value):
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def evaluate(engine, settings, args, encoder, model_key, encoder_mode, meta, variants):
    queries = json.loads(GOLD.read_text())
    # Include eligibility-changing state in the snapshot fingerprint.
    with engine.connect() as connection:
        postings = {
            row.job_id: row._mapping
            for row in connection.execute(
                select(
                    revisions.c.job_id, revisions.c.revision, revisions.c.title,
                    revisions.c.company, revisions.c.text, revisions.c.hash,
                    revisions.c.job_type, jobs.c.active, jobs.c.last_seen,
                    sources.c.provider, embeddings.c.model,
                ).join(
                    jobs,
                    (jobs.c.id == revisions.c.job_id)
                    & (jobs.c.current_revision == revisions.c.revision),
                ).join(sources, jobs.c.source_id == sources.c.id)
                .outerjoin(
                    embeddings,
                    (embeddings.c.job_id == revisions.c.job_id)
                    & (embeddings.c.revision == revisions.c.revision)
                    & (embeddings.c.model == model_key),
                )
                .where(sources.c.enabled.is_(True), sources.c.mode == settings.data_mode)
                .order_by(jobs.c.id)
            )
        }
    corpus_hash = digest([
        (row.job_id, row.revision, row.hash, row.active, row.last_seen, row.provider, row.model)
        for row in postings.values()
    ])
    meta["corpus"] = "p2-" + args.corpus
    meta["corpus_hash"] = corpus_hash
    meta["intent_hash"] = digest(queries)
    meta["configuration"]["variants"] = variants
    meta["configuration"]["pool_depth"] = 10
    meta["configuration"]["data_mode"] = settings.data_mode
    search_as_of = settings.search_time().isoformat()
    meta["configuration"]["search_as_of"] = search_as_of
    fingerprint = digest([
        corpus_hash, meta["intent_hash"], model_key, variants, settings.fusion_weight,
        settings.freshness_hours, search_as_of, meta["database"],
    ])
    human = (
        read_judgments(args.judgments, fingerprint=fingerprint)
        if args.judgments else {}
    )
    ranking = compare(
        engine, settings, [dict(intent, expect_empty=False) for intent in queries],
        variants, encoder, model_key, human=human, seed=meta["seed"],
        require_complete_pool=True,
    )

    rng = Random(meta["seed"])
    rows = []
    review_counts = dict.fromkeys(("development", "heldout"), 0)
    complete = review_counts.copy()
    for query in queries:
        query_id = query["id"]
        pool = pooled_ids(ranking["per_query"][query_id])
        grades = human.get(query_id, {})
        if set(grades) - pool:
            raise ValueError(f"Judgments differ from the current pool for {query_id}")
        if pool:
            review_counts[query["split"]] += 1
            complete[query["split"]] += set(grades) == pool
        candidate_ids = sorted(pool)
        rng.shuffle(candidate_ids)
        for job_id in candidate_ids:
            posting = postings[job_id]
            rows.append({
                "query_id": query_id,
                "split": query["split"],
                "criteria": json.dumps(query["criteria"], ensure_ascii=False),
                "job_id": job_id,
                "revision": posting.revision,
                "posting_provenance": (
                    "synthetic" if posting.provider == "synthetic"
                    else settings.data_mode
                ),
                "title": spreadsheet_text(posting.title),
                "company": spreadsheet_text(posting.company),
                "employer_text": spreadsheet_text(posting.text),
                "pool_fingerprint": fingerprint,
                "search_as_of": search_as_of,
                "grade": grades.get(job_id, ""),
                "judgment_provenance": "human" if job_id in grades else "",
            })
    if human.keys() - ranking["per_query"].keys():
        raise ValueError("Judgments contain unknown query IDs")
    args.output.mkdir(parents=True, exist_ok=True)
    fields = [
        "query_id", "split", "criteria", "job_id", "revision",
        "posting_provenance", "title", "company", "employer_text",
        "pool_fingerprint", "search_as_of", "grade", "judgment_provenance",
    ]
    output = args.output / "relevance-pool.csv"
    # The pool can become a working annotation file between export runs.
    if output.exists():
        with output.open(newline="", encoding="utf-8") as current:
            if any(row.get("grade", "").strip() for row in csv.DictReader(current)):
                output = args.output / f"relevance-pool-{meta['run_id']}.csv"
    write_csv(output, fields, rows)

    pending = []
    for split in review_counts:
        if review_counts[split] == 0 or complete[split] < review_counts[split]:
            pending.append(
                f"PENDING: {split} human judgments "
                f"({complete[split]}/{review_counts[split]} nonempty pools complete)"
            )
    if args.corpus == "fixture":
        pending.append("PENDING: live corpus and real-encoder retrieval quality")
    else:
        active_internships = [
            posting for posting in postings.values()
            if posting.active and posting.job_type == "internship"
        ]
        missing_embeddings = sum(posting.model is None for posting in active_internships)
        if not active_internships or missing_embeddings:
            pending.append(
                f"PENDING: real embeddings for {missing_embeddings}/{len(active_internships)} active internships"
                if active_internships else "PENDING: import live internships before measuring retrieval quality"
            )
    return {
        "metadata": meta,
        "ranking": ranking,
        "encoder_mode": encoder_mode,
        "judgment_mode": "human" if human else "pending human labels",
        "review_pool_file": output.name,
        "pending": pending,
        "failures": [],
    }
