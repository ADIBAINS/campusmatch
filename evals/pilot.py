"""Aggregate anonymous, observed student tasks without pooling dataset modes."""

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
from statistics import median

TASKS = ("found", "refined", "evidence", "rejection")
CAUSES = {"source_coverage", "retrieval", "conversation_state", "bad_evidence"}


def summarize(path):
    modes = defaultdict(list)
    ids = set()
    with path.open(newline="") as handle:
        for row in csv.DictReader(handle):
            identifier, mode = row["participant_id"].strip(), row["dataset_mode"]
            if (
                not identifier
                or identifier in ids
                or mode not in {"fixture", "live", "synthetic"}
            ):
                raise ValueError(
                    "Expected one anonymous participant per row and a known dataset mode"
                )
            ids.add(identifier)
            if any(row[t] not in {"0", "1"} for t in TASKS):
                raise ValueError("Observed tasks must use 1 or 0")
            values = {t: int(row[t]) for t in TASKS}
            cause = row["failure_cause"]
            if (all(values.values()) and cause) or (
                not all(values.values()) and cause not in CAUSES
            ):
                raise ValueError(
                    "Record one primary cause for an unsuccessful task session"
                )
            seconds = row["seconds_to_first_useful"]
            if bool(seconds) != bool(values["found"]) or (
                seconds and not seconds.isdecimal()
            ):
                raise ValueError(
                    "Record whole nonnegative seconds only when a useful result was found"
                )
            modes[mode].append(
                dict(values, cause=cause, seconds=int(seconds) if seconds else None)
            )
    result = {
        "provenance": "human",
        "participants": len(ids),
        "by_dataset": {},
        "status": "observed"
        if len(ids) >= 5
        else "PENDING: five or more campus participants with observations",
    }
    for mode, rows in modes.items():
        times = [r["seconds"] for r in rows if r["found"]]
        result["by_dataset"][mode] = {
            "participants": len(rows),
            "tasks": {
                t: {
                    "completed": sum(r[t] for r in rows),
                    "rate": sum(r[t] for r in rows) / len(rows),
                }
                for t in TASKS
            },
            "median_seconds_to_first_useful": median(times) if times else None,
            "failure_causes": dict(Counter(r["cause"] for r in rows if r["cause"])),
        }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(args.observations), indent=2))
