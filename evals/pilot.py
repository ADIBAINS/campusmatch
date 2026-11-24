"""Validate and summarize private CampusMatch pilot observations."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from datetime import date
import json
from math import isfinite
from pathlib import Path
import re
from statistics import median

TASKS = {
    "found_useful": "find_failure",
    "refined_search": "refine_failure",
    "inspected_evidence": "evidence_failure",
    "explained_rejection": "rejection_failure",
}
CAUSES = (
    "source_coverage", "retrieval", "conversation_state", "bad_evidence", "undetermined"
)
FIELDS = (
    "participant_id", "observed_on", "data_mode", "agent_mode",
    "time_to_first_useful_seconds", *TASKS, *TASKS.values(),
)
MINIMUM_PARTICIPANTS = 5
TIME_LIMIT_SECONDS = 300
DEFAULT_OBSERVATIONS = Path(".state/pilot/observations.csv")
OPTIONAL_COUNTS = (
    "initial_results", "search_turns", "empty_turns", "recovered_empty_turns",
    "relaxation_uses", "employer_clicks",
)


def read_observations(path):
    records = []
    participants = set()
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not set(FIELDS).issubset(reader.fieldnames or ()):
            raise ValueError("Use the columns in the pilot observation CSV.")
        for row in reader:
            values = {field: (row.get(field) or "").strip() for field in FIELDS}
            if not any(values.values()):
                continue
            try:
                participant = values["participant_id"]
                if not re.fullmatch(r"MSIT-[0-9]{2,4}", participant):
                    raise ValueError("Use an anonymous ID such as MSIT-01.")
                if participant in participants:
                    raise ValueError("Use one row per participant.")
                date.fromisoformat(values["observed_on"])
                mode = values["data_mode"], values["agent_mode"]
                if mode[0] not in {"fixture", "live"} or mode[1] not in {"fixture", "openai"}:
                    raise ValueError("Enter the data and agent modes shown during the session.")
                for task, failure in TASKS.items():
                    outcome = values[task]
                    cause = values[failure]
                    if outcome == "yes" and not cause:
                        continue
                    if outcome != "no" or cause not in CAUSES:
                        raise ValueError(f"{task} needs yes with no cause, or no with a failure cause.")
                elapsed = values["time_to_first_useful_seconds"]
                if values["found_useful"] == "yes":
                    seconds = float(elapsed)
                    if not isfinite(seconds) or not 0 <= seconds <= TIME_LIMIT_SECONDS:
                        raise ValueError("Successful find time must be between 0 and 300 seconds.")
                elif elapsed:
                    raise ValueError("Leave the time blank when no useful result was found.")
                for name in OPTIONAL_COUNTS:
                    number = (row.get(name) or "").strip()
                    if number and not re.fullmatch(r"[0-9]{1,5}", number):
                        raise ValueError(f"{name} must be a nonnegative whole number.")
                    values[name] = int(number) if number else None
                searches, empty, recovered, relaxations = (
                    values[name] for name in ("search_turns", "empty_turns", "recovered_empty_turns", "relaxation_uses")
                )
                if any(
                    low is not None and high is not None and low > high
                    for low, high in ((empty, searches), (recovered, empty), (relaxations, searches))
                ):
                    raise ValueError("Search, empty-turn, recovery and relaxation counts are inconsistent.")
                records.append(values)
                participants.add(participant)
            except ValueError as error:
                raise ValueError(f"CSV line {reader.line_num}: {error}") from error
    return records


def summarize(observations):
    result = {"participant_count": len(observations), "provenance": "human"}
    if len(observations) < MINIMUM_PARTICIPANTS:
        return {"status": "PENDING: five real student observations", **result}

    cohorts = defaultdict(list)
    for row in observations:
        cohorts[(row["data_mode"], row["agent_mode"])].append(row)
    groups = []
    for (data_mode, agent_mode), rows in sorted(cohorts.items()):
        completion = {
            task: sum(row[task] == "yes" for row in rows) for task in TASKS
        }
        full = sum(all(row[task] == "yes" for task in TASKS) for row in rows)
        times = [
            float(row["time_to_first_useful_seconds"]) for row in rows
            if row["found_useful"] == "yes"
        ]
        failures = Counter(row[column] for row in rows for column in TASKS.values() if row[column])
        initial = [row["initial_results"] for row in rows if row.get("initial_results") is not None]
        recovery = [row for row in rows if row.get("empty_turns") is not None
                    and row.get("recovered_empty_turns") is not None]
        empty_total = sum(row["empty_turns"] for row in recovery)
        measurements = {
            "initial_result_samples": len(initial),
            "initial_searches_showing_three_or_more": sum(count >= 3 for count in initial),
            "empty_turns_observed_for_recovery": empty_total,
            "empty_turns_recovered_within_two_searches": sum(row["recovered_empty_turns"] for row in recovery),
        }
        for field in ("search_turns", "relaxation_uses", "employer_clicks"):
            counts = [row[field] for row in rows if row.get(field) is not None]
            measurements[field] = {"observed_sessions": len(counts), "total": sum(counts)}
        groups.append({
            "data_mode": data_mode, "agent_mode": agent_mode,
            "participant_count": len(rows), "completed_all": full,
            "completion_rate": full / len(rows), "task_completions": completion,
            "timed_results": len(times),
            "median_seconds_to_useful_result": median(times) if times else None,
            "failure_causes": {cause: failures[cause] for cause in CAUSES},
            "search_measurements": measurements,
        })
    return {"status": "measured", **result, "cohorts": groups}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--observations", type=Path)
    parser.add_argument("--output", type=Path, default=Path(".state/p6-gate/pilot.json"))
    args = parser.parse_args()
    try:
        observations = args.observations
        if observations is None and DEFAULT_OBSERVATIONS.is_file():
            observations = DEFAULT_OBSERVATIONS
        rows = read_observations(observations) if observations is not None else []
        report = summarize(rows)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n")
    except (ValueError, OSError) as error:
        parser.exit(1, f"Pilot reporting failed: {error}\n")
    print(report["status"])
    print(args.output)


if __name__ == "__main__":
    main()
