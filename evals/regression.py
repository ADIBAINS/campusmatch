"""Compare fixture-vector held-out scores from identical offline evaluations."""

from argparse import ArgumentParser
import json
from math import isfinite
from pathlib import Path


def compare(base, candidate, margin):
    if not 0 <= margin <= 1:
        raise ValueError(
            "NDCG_MARGIN must be an absolute difference between zero and one"
        )
    if candidate["failures"] or base["failures"]:
        raise ValueError("Must-pass evaluation cases failed")
    for field in ("corpus_hash", "model_revision", "database", "mode", "seed"):
        if base["metadata"][field] != candidate["metadata"][field]:
            raise ValueError(f"Incomparable reports: {field} differs")
    before, after = base["ranking"]["heldout"], candidate["ranking"]["heldout"]
    if (
        before.keys() != after.keys()
        or not {"keyword", "vector", "hybrid"} <= after.keys()
    ):
        raise ValueError("Expected matching held-out rankers")
    for name, reference in before.items():
        old, new = reference["ndcg_at_5"], after[name]["ndcg_at_5"]
        if not all(isinstance(x, (int, float)) and isfinite(x) for x in (old, new)):
            raise ValueError(f"Missing or invalid nDCG for {name}")
        if after[name]["heldout_scored"] != reference["heldout_scored"]:
            raise ValueError(f"Held-out coverage changed for {name}")
        print(f"{name}: {old:.4f} -> {new:.4f}, allowed decline {margin:g}")
        if new < old - margin:
            raise ValueError(f"Held-out nDCG regression for {name}")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--margin", type=float, default=0.02)
    options = parser.parse_args()
    compare(
        json.loads(options.baseline.read_text()),
        json.loads(options.candidate.read_text()),
        options.margin,
    )
