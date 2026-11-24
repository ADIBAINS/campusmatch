"""Compare the deterministic fixture evaluation with the PR base measurement."""

from argparse import ArgumentParser
import json
from math import isfinite
from pathlib import Path

RANKERS = ("keyword", "vector", "hybrid")


def verify(baseline, candidate, margin):
    if not isfinite(margin) or not 0 <= margin <= 1:
        raise ValueError("CI_NDCG_MARGIN must be between zero and one.")
    if candidate["failures"] or candidate["behavior"]["failures"]:
        raise ValueError("The candidate failed a deterministic evaluation case.")
    if baseline["failures"] or baseline["behavior"]["failures"]:
        raise ValueError("The baseline has evaluation failures and cannot be compared.")
    for field in ("corpus_hash", "model_revision", "database", "seed"):
        if baseline["metadata"][field] != candidate["metadata"][field]:
            raise ValueError(f"Evaluation baseline and candidate differ in {field}.")
    for key in ("encoder_mode", "judgment_mode"):
        if baseline[key] != candidate[key]:
            raise ValueError(f"Evaluation baseline and candidate differ in {key}.")
    previous, current = (report["ranking"]["heldout"] for report in (baseline, candidate))
    failures = []
    for ranker in RANKERS:
        old, new = previous[ranker], current[ranker]
        old_score, new_score = old["ndcg_at_5"], new["ndcg_at_5"]
        if (
            old_score is None or new_score is None or not isfinite(old_score)
            or not isfinite(new_score) or not old["heldout_scored"]
            or old["heldout_scored"] != new["heldout_scored"]
        ):
            raise ValueError(f"{ranker}: absent scores or different held-out coverage.")
        print(f"{ranker}: baseline {old_score:.4f}, candidate {new_score:.4f}, margin {margin:.4f}")
        if new_score < old_score - margin - 1e-12:
            failures.append(ranker)
    if failures:
        raise ValueError("Held-out nDCG@5 regressed beyond the margin: " + ", ".join(failures))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--margin", type=float, required=True)
    args = parser.parse_args()
    try:
        verify(json.loads(args.baseline.read_text()), json.loads(args.candidate.read_text()), args.margin)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"CI evaluation gate failed: {error}\n")


if __name__ == "__main__":
    main()
