from collections import defaultdict
from dataclasses import replace
from math import ceil, log2
from random import Random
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


def reciprocal_rank(grades, ranked):
    if not any(grade > 0 for grade in grades.values()):
        return None
    return next(
        (1 / rank for rank, key in enumerate(ranked, 1) if grades.get(key, 0) > 0),
        0.0,
    )


def bootstrap_mean(groups, seed, samples=2_000):
    """Resample intent groups so paraphrases are not treated as independent."""
    values = list(groups.values())
    if not values:
        return None
    rng = Random(seed)
    estimates = sorted(
        mean(value for group in rng.choices(values, k=len(values)) for value in group)
        for _ in range(samples)
    )
    return [estimates[ceil(samples * fraction) - 1] for fraction in (0.025, 0.975)]


def compare(
    engine, settings, queries, variants, encoder=None, model_key=None, human=None,
    *, seed=12345, require_complete_pool=False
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
                per_query[case["id"]][variant] = {
                    "ids": row_ids,
                    "elapsed_ms": round(count_ms, 3),
                    "fallback": bool(warnings),
                    "expected_empty": case["expect_empty"],
                    "returned_empty": not row_ids,
                    "trace": trace,
                }
    for case in queries:
        outcomes = per_query[case["id"]]
        grades = case.get("grades", {}) if human is None else human.get(case["id"], {})
        if require_complete_pool and set(grades) != pooled_ids(outcomes):
            grades = {}
        for outcome in outcomes.values():
            ranked = outcome["ids"]
            outcome.update(
                ndcg_at_5=ndcg(grades, ranked),
                recall_at_5=recall(grades, ranked),
                recall_at_10=recall(grades, ranked, k=10),
                mrr=reciprocal_rank(grades, ranked),
            )
        baseline = outcomes.get("keyword", {}).get("ndcg_at_5")
        for outcome in outcomes.values():
            actual = outcome["ndcg_at_5"]
            outcome["ndcg_delta_vs_keyword"] = (
                actual - baseline if baseline is not None and actual is not None else None
            )
    for variant in variants:
        heldout = [case for case in queries if case["split"] == "heldout"]
        rows = [
            per_query[case["id"]][variant]
            for case in heldout
        ]
        scored = [row for row in rows if row["ndcg_at_5"] is not None]
        deltas = [
            row["ndcg_delta_vs_keyword"] for row in rows
            if row["ndcg_delta_vs_keyword"] is not None
        ]
        metrics = {}
        paired_deltas = defaultdict(list)
        for case, row in zip(heldout, rows, strict=True):
            if row["ndcg_delta_vs_keyword"] is not None:
                paired_deltas[case.get("group", case["id"])].append(row["ndcg_delta_vs_keyword"])
        for metric in ("ndcg_at_5", "recall_at_5", "recall_at_10", "mrr"):
            metrics[metric] = mean(row[metric] for row in scored) if scored else None
            if metric != "recall_at_5":
                groups = defaultdict(list)
                for case, row in zip(heldout, rows, strict=True):
                    if row[metric] is not None:
                        groups[case.get("group", case["id"])].append(row[metric])
                metrics[f"{metric}_ci95"] = bootstrap_mean(groups, seed)
        overall[variant] = {
            "heldout_scored": len(scored),
            "paired_ndcg_at_5_delta_ci95_vs_keyword": bootstrap_mean(paired_deltas, seed),
            **metrics,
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


def pooled_ids(outcomes):
    return {job_id for result in outcomes.values() for job_id in result["ids"][:10]}


def percentiles(values):
    if not values:
        return {"n": 0, "p50": None, "p95": None}
    sorted_values = sorted(values)
    return {
        "n": len(values),
        "p50": round(sorted_values[ceil(len(values) * 0.5) - 1], 3),
        "p95": round(sorted_values[ceil(len(values) * 0.95) - 1], 3),
    }
