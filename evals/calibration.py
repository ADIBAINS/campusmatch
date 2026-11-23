"""Calibrate the suspect threshold against independent, revision-specific labels."""

import argparse
import csv
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from campusmatch.db.core import epoch, make_engine
from campusmatch.db.schema import link_checks
from campusmatch.search.repository import columns, current_jobs, j, r, s
from campusmatch.search.verification import SUSPECT_THRESHOLD, signals
from campusmatch.settings import Settings


def run(engine, settings, labels):
    report = {
        "threshold": SUSPECT_THRESHOLD,
        "positive_class": "suspect",
        "provenance": "human",
    }
    if labels is None:
        return dict(
            report, status="PENDING: 100–200 hand-labeled posting revisions", reviewed=0
        )
    seen = set()
    tp = fp = fn = 0
    with labels.open(newline="") as handle, engine.connect() as conn:
        for item in csv.DictReader(handle):
            key = item["job_id"], int(item["revision"])
            if (
                item["label"] not in {"verified", "unverified", "suspect"}
                or key in seen
            ):
                raise ValueError("Invalid label or duplicate posting revision")
            seen.add(key)
            row = (
                conn.execute(
                    select(*columns)
                    .select_from(current_jobs)
                    .where(
                        j.id == key[0],
                        r.revision == key[1],
                        s.mode == settings.data_mode,
                    )
                )
                .mappings()
                .one()
            )
            positive = item["label"] == "suspect"
            predicted = (
                signals(
                    conn, row, epoch(settings.search_time()), settings.freshness_hours
                )["verification_status"]
                == "suspect"
            )
            tp += predicted and positive
            fp += predicted and not positive
            fn += not predicted and positive
    if not 100 <= len(seen) <= 200:
        return dict(
            report,
            status="PENDING: calibration requires 100–200 hand labels",
            reviewed=len(seen),
        )
    return dict(
        report,
        reviewed=len(seen),
        tp=tp,
        fp=fp,
        fn=fn,
        precision=tp / (tp + fp) if tp + fp else None,
        recall=tp / (tp + fn) if tp + fn else None,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", type=Path)
    parser.add_argument("--links", type=Path)
    parser.add_argument("--output", type=Path, default=Path(".state/calibration.json"))
    args = parser.parse_args()
    settings = Settings()
    engine = make_engine(settings.database_url)
    if args.links:
        with args.links.open(newline="") as handle, engine.begin() as conn:
            builder = pg_insert if conn.dialect.name == "postgresql" else sqlite_insert
            for row in csv.DictReader(handle):
                checked = int(row["checked_at"])
                if row["status"] not in {"live", "dead"} or not 0 < checked <= epoch():
                    raise ValueError(
                        "Expected observed live/dead link and Unix timestamp"
                    )
                data = dict(status=row["status"], checked_at=checked)
                conn.execute(
                    builder(link_checks)
                    .values(job_id=row["job_id"], revision=int(row["revision"]), **data)
                    .on_conflict_do_update(
                        index_elements=["job_id", "revision"],
                        set_=data,
                        where=link_checks.c.checked_at <= checked,
                    )
                )
    report = run(engine, settings, args.labels)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
