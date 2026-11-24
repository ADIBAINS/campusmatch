import csv
from pathlib import Path

import pytest

from evals.pilot import FIELDS, read_observations, summarize


def test_no_pilot_metrics_for_the_blank_public_template():
    template = Path(__file__).resolve().parents[2] / "docs/pilot/observations.csv"
    assert read_observations(template) == []
    report = summarize([])
    assert report["status"].startswith("PENDING:")
    assert report["participant_count"] == 0 and "cohorts" not in report


def test_pilot_metrics_keep_modes_separate_and_exclude_failed_find_times(tmp_path):
    path = tmp_path / "observations.csv"
    rows = []
    for index in range(5):
        row = dict.fromkeys(FIELDS, "")
        row.update(
            participant_id=f"MSIT-{index + 1:02d}", observed_on="2026-11-24",
            data_mode="fixture" if index < 3 else "live", agent_mode="fixture",
            time_to_first_useful_seconds=str(index * 10),
            found_useful="yes", refined_search="yes", inspected_evidence="yes",
            explained_rejection="yes",
        )
        rows.append(row)
    rows[2].update(found_useful="no", find_failure="source_coverage", time_to_first_useful_seconds="")
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    fixture, live = summarize(read_observations(path))["cohorts"]
    assert fixture["median_seconds_to_useful_result"] == 5
    assert fixture["completion_rate"] == 2 / 3
    assert fixture["failure_causes"]["source_coverage"] == 1
    assert live["median_seconds_to_useful_result"] == 35
    with path.open("a", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=FIELDS).writerow(rows[0])
    with pytest.raises(ValueError, match="one row per participant"):
        read_observations(path)
