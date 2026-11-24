"""Export a live verification sample and score submitted human labels."""

from argparse import ArgumentParser
import csv
import json
from pathlib import Path
from random import Random

from sqlalchemy import select

from campusmatch.db.core import epoch, make_engine
from campusmatch.search.repository import columns, current_jobs, j, s
from campusmatch.search.verification import evaluate
from campusmatch.settings import Settings
from evals.review import write_csv

FIELDS = (
    "job_id", "revision", "provenance", "sample_segment", "title", "company", "employer_url",
    "verification_score", "verification_status", "verification_reasons",
    "threshold", "label", "judgment_provenance",
)
REVIEW_FIELDS = (
    "job_id", "revision", "provenance", "sample_segment", "title", "company", "employer_url",
    "label", "judgment_provenance",
)


def export_sample(engine, settings, output, count):
    with engine.connect() as connection:
        rows = connection.execute(
            select(*columns).select_from(current_jobs)
            .where(s.mode == "live", s.enabled.is_(True), j.active.is_(True))
            .order_by(j.id)
        ).mappings().all()
        if len(rows) < count:
            raise ValueError(f"Live corpus contains only {len(rows)} active postings. Need {count} for calibration.")
        seed = Random(12345)
        now = epoch(settings.search_time())
        sample = []
        segments = {"internship": [], "early_career": [], "other": []}
        for row in rows:
            segment = (
                "internship" if row["job_type"] == "internship"
                else "early_career" if row["seniority"] == "junior"
                else "other"
            )
            segments[segment].append(row)
        selected = []
        for segment, postings in segments.items():
            selected.extend(
                (segment, row)
                for row in seed.sample(postings, min(count - len(selected), len(postings)))
            )
        seed.shuffle(selected)
        for segment, row in selected:
            risk = evaluate(
                connection, row, now, freshness_hours=settings.freshness_hours,
                threshold=settings.verification_threshold,
            )
            sample.append({
                "job_id": row["id"], "revision": row["revision"], "provenance": "live",
                "sample_segment": segment,
                "title": "'" + row["title"] if row["title"].lstrip().startswith(("=", "+", "-", "@")) else row["title"],
                "company": "'" + row["company"] if row["company"].lstrip().startswith(("=", "+", "-", "@")) else row["company"],
                "employer_url": row["url"],
                "verification_score": risk["verification_score"],
                "verification_status": risk["verification_status"],
                "verification_reasons": " | ".join(risk["verification_reasons"]),
                "threshold": settings.verification_threshold,
                "label": "", "judgment_provenance": "",
            })
    output.parent.mkdir(parents=True, exist_ok=True)
    review = output.with_name(f"{output.stem}-review{output.suffix}")
    if output.exists() or review.exists():
        raise ValueError("Choose a new path for the exported sample and review sheet.")
    write_csv(output, FIELDS, sample)
    write_csv(review, REVIEW_FIELDS, [{key: row[key] for key in REVIEW_FIELDS} for row in sample])
    print(f"Exported {count} live postings for human verification review to {review}")


def measure(rows, threshold):
    pairs = [(int(row["verification_score"]) >= threshold, row["label"] == "unreliable") for row in rows]
    tp = sum(predicted and actual for predicted, actual in pairs)
    fp = sum(predicted and not actual for predicted, actual in pairs)
    fn = sum(not predicted and actual for predicted, actual in pairs)
    tn = len(pairs) - tp - fp - fn
    return {
        "sample_size": len(pairs), "threshold": threshold,
        "true_positive": tp, "false_positive": fp, "false_negative": fn, "true_negative": tn,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
    }


def report(sample, judgments, output, threshold):
    result = {"status": "PENDING: hand labels", "threshold": threshold}
    if judgments:
        def read(path):
            with path.open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
            indexed = {(row["job_id"], row["revision"]): row for row in rows}
            if len(rows) != len(indexed):
                raise ValueError("Duplicate verification judgment or sample row.")
            return indexed

        original, reviewed = read(sample), read(judgments)
        filled = []
        for key, row in reviewed.items():
            if key not in original or any(
                row[field] != original[key][field]
                for field in ("provenance", "sample_segment", "employer_url")
            ):
                raise ValueError("Judgment differs from the original live sample.")
            if (
                row["provenance"] != "live" or original[key]["threshold"] != str(threshold)
                or row["label"].strip() and (
                    row["label"] not in {"legitimate", "unreliable"}
                    or row["judgment_provenance"] != "human"
                )
            ):
                raise ValueError("Use the exported threshold and human legitimate/unreliable labels.")
            if row["label"].strip():
                filled.append({
                    "label": row["label"],
                    "verification_score": original[key]["verification_score"],
                    "sample_segment": row["sample_segment"],
                })
        if 100 <= len(filled) <= 200:
            segments = ("internship", "early_career", "other")
            result = {
                "status": "measured", "posting_provenance": "live", "judgment_provenance": "human",
                "by_segment": {
                    segment: measure([row for row in filled if row["sample_segment"] == segment], threshold)
                    for segment in segments
                },
                **measure(filled, threshold),
            }
        else:
            result["completed_labels"] = len(filled)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(result["status"])
    print(output)


def main():
    parser = ArgumentParser()
    parser.add_argument("--export", type=Path)
    parser.add_argument("--sample", type=Path)
    parser.add_argument("--judgments", type=Path)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--output", type=Path, default=Path(".state/p4-gate/verification.json"))
    args = parser.parse_args()
    settings = Settings()
    if args.export:
        if settings.data_mode != "live" or not 100 <= args.count <= 200:
            parser.error("Export requires DATA_MODE=live and a sample of 100 to 200.")
        engine = make_engine(settings.database_url)
        try:
            export_sample(engine, settings, args.export, args.count)
        finally:
            engine.dispose()
    else:
        if args.judgments and not args.sample:
            parser.error("Provide the original sample with --sample.")
        report(args.sample, args.judgments, args.output, settings.verification_threshold)


if __name__ == "__main__":
    main()
