from collections import defaultdict
from dataclasses import replace
from random import Random
from math import log2
from statistics import mean
from time import perf_counter

from campusmatch.search.contracts import Criteria
from campusmatch.search.service import search


def ndcg(grades, ranked, k=5):
    def dcg(values):
        return sum(
            (2**grade - 1) / log2(index + 2) for index, grade in enumerate(values)
        )

    ideal = dcg(sorted(grades.values(), reverse=True)[:k])
    return dcg([grades.get(key, 0) for key in ranked[:k]]) / ideal if ideal else None


def recall(grades, ranked, k=5):
    relevant = {key for key, grade in grades.items() if grade > 0}
    return len(relevant.intersection(ranked[:k])) / len(relevant) if relevant else None


def compare(
    engine, settings, queries, variants, encoder=None, model_key=None, human=None
):
    overall = {}
    per_query = defaultdict(dict)
    for variant in variants:
        config = replace(settings, ranker=variant)
        with engine.connect() as connection:
            for case in queries:
                criteria = Criteria.model_validate(case["criteria"])
                start = perf_counter()
                query_vector = (
                    encoder.encode(criteria.query)
                    if encoder and variant != "keyword"
                    else None
                )
                options = {"model_key": model_key} if model_key else {}
                cards, trace, warnings = search(
                    connection, config, None, criteria, query_vector, **options
                )
                count_ms = (perf_counter() - start) * 1000
                row_ids = [card["id"] for card in cards]
                grades = (
                    case.get("grades", {})
                    if human is None
                    else human.get(case["id"], {})
                )
                per_query[case["id"]][variant] = {
                    "ids": row_ids,
                    "ndcg_at_5": ndcg(grades, row_ids),
                    "recall_at_5": recall(grades, row_ids),
                    "recall_at_10": recall(grades, row_ids, 10),
                    "reciprocal_rank": next(
                        (
                            1 / i
                            for i, key in enumerate(row_ids, 1)
                            if grades.get(key, 0) > 0
                        ),
                        0,
                    )
                    if any(grades.values())
                    else None,
                    "elapsed_ms": round(count_ms, 3),
                    "fallback": bool(warnings),
                    "expected_empty": case.get("expect_empty", False),
                    "returned_empty": not row_ids,
                    "trace": trace,
                }
    for variant in variants:
        rows = [
            per_query[case["id"]][variant]
            for case in queries
            if case["split"] == "heldout"
        ]
        scored = [row for row in rows if row["ndcg_at_5"] is not None]
        pairs = (
            [
                (
                    per_query[case["id"]][variant]["ndcg_at_5"],
                    per_query[case["id"]]["keyword"]["ndcg_at_5"],
                )
                for case in queries
                if case["split"] == "heldout"
            ]
            if "keyword" in variants
            else []
        )
        deltas = [a - b for a, b in pairs if a is not None and b is not None]
        # Sample paraphrase families together to preserve their dependence.
        groups = defaultdict(list)
        for case in queries:
            value = per_query[case["id"]][variant]["ndcg_at_5"]
            if case["split"] == "heldout" and value is not None:
                groups[case["group"]].append(value)
        families = list(groups.values())
        rng = Random(12345)
        draws = (
            sorted(
                mean(
                    v
                    for family in rng.choices(families, k=len(families))
                    for v in family
                )
                for _ in range(1000)
            )
            if families
            else []
        )
        overall[variant] = {
            "ndcg_at_5_ci95": [draws[24], draws[974]] if draws else None,
            "recall_at_10": mean(row["recall_at_10"] for row in scored)
            if scored
            else None,
            "mrr": mean(row["reciprocal_rank"] for row in scored) if scored else None,
            "heldout_scored": len(scored),
            "ndcg_at_5": mean(row["ndcg_at_5"] for row in scored) if scored else None,
            "recall_at_5": mean(row["recall_at_5"] for row in scored)
            if scored
            else None,
            "expected_empty_pass": sum(
                row["expected_empty"] and row["returned_empty"] for row in rows
            ),
            "expected_empty_total": sum(row["expected_empty"] for row in rows),
            "fallback_queries": sum(row["fallback"] for row in rows),
            "gains_vs_keyword": sum(delta > 1e-9 for delta in deltas),
            "regressions_vs_keyword": sum(delta < -1e-9 for delta in deltas),
            "ties_vs_keyword": sum(abs(delta) <= 1e-9 for delta in deltas),
            "latency_ms": percentiles([row["elapsed_ms"] for row in rows]),
        }
    return {"heldout": overall, "per_query": dict(per_query)}


def percentiles(values):
    if not values:
        return {"n": 0, "p50": None, "p95": None}
    from math import ceil

    sorted_values = sorted(values)
    return {
        "n": len(values),
        "p50": round(sorted_values[ceil(len(values) * 0.5) - 1], 3),
        "p95": round(sorted_values[ceil(len(values) * 0.95) - 1], 3),
    }
