"""Compare the local cross-encoder against the frozen P2 judgment pool."""

from argparse import ArgumentParser
from dataclasses import replace
from datetime import datetime
import json
from pathlib import Path

from campusmatch.db.core import make_engine
from campusmatch.ingest.store import MODEL_KEY
from campusmatch.search.encoder import local_encoder
from campusmatch.search.reranker import MODEL_KEY as CROSS_MODEL, local_reranker
from campusmatch.settings import Settings
from evals.p2 import GOLD, evaluate
from evals.ranking import compare, pooled_ids
from evals.reporting import metadata
from evals.review import read_judgments


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--judgments", type=Path, required=True)
    parser.add_argument("--as-of", type=datetime.fromisoformat, required=True)
    parser.add_argument("--output", type=Path, default=Path(".state/p5-cross"))
    args = parser.parse_args()
    if args.as_of.utcoffset() is None:
        parser.error("--as-of needs a timezone")
    args.corpus = "live"
    settings = replace(
        Settings(), data_mode="live", search_as_of=args.as_of,
        reason_rerank=False, embedding_mode="off",
    )
    encoder = local_encoder(settings.model_cache)
    if encoder is None or local_reranker(settings.model_cache) is None:
        parser.error("The pinned sentence encoder and cross-encoder must be cached locally.")

    engine = make_engine(settings.database_url)
    try:
        meta = metadata(engine, settings, "p5-human-judged-cross-encoder", MODEL_KEY)
        baseline = evaluate(
            engine, settings, args, encoder, MODEL_KEY, "real-local", meta,
            ["keyword", "vector", "hybrid"],
        )
        if baseline["ranking"]["heldout"]["hybrid"]["heldout_scored"] != 10:
            parser.error("Complete human judgments are required for all ten held-out intents.")
        grades = read_judgments(args.judgments)
        intents = [
            dict(row, expect_empty=False)
            for row in json.loads(GOLD.read_text()) if row["split"] == "heldout"
        ]
        variants = ["keyword", "hybrid", "cross_encoder"]
        results = compare(engine, settings, intents, variants, encoder, MODEL_KEY, human=grades)
        eligibility_additions = 0
        unjudged = {}
        regressions = []
        for key, outcomes in results["per_query"].items():
            original = baseline["ranking"]["per_query"][key]
            if set(grades[key]) != pooled_ids(original):
                parser.error(f"Human judgments no longer match the P2 pool for {key}.")
            if any(outcomes[ranker]["ids"] != original[ranker]["ids"] for ranker in ("keyword", "hybrid")):
                parser.error(f"The ranking baseline changed during the experiment for {key}.")
            cross, hybrid = outcomes["cross_encoder"], outcomes["hybrid"]
            eligibility_additions += len(set(cross["ids"]) - set(hybrid["ids"]))
            count = len(set(cross["ids"][:10]) - set(grades[key]))
            if count:
                unjudged[key] = count
            delta = cross["ndcg_at_5"] - hybrid["ndcg_at_5"]
            if delta < 0:
                regressions.append({"query_id": key, "ndcg_at_5_delta": delta})
        scores = results["heldout"]
        cross, hybrid = scores["cross_encoder"], scores["hybrid"]
        delta = cross["ndcg_at_5"] - hybrid["ndcg_at_5"]
        p95_ratio = cross["latency_ms"]["p95"] / hybrid["latency_ms"]["p95"]
        gates = {
            "ndcg_gain_at_least_0_02": delta >= 0.02,
            "pooled_recall_preserved": cross["recall_at_10"] >= hybrid["recall_at_10"],
            "all_top_ten_judged": not unjudged,
            "no_eligibility_additions_or_fallbacks": not eligibility_additions and not cross["fallback_queries"],
            "p95_within_1_5x": p95_ratio <= 1.5,
        }
        meta["cross_encoder_revision"] = CROSS_MODEL
        meta["configuration"]["experiment_rankers"] = variants
        report = {
            "metadata": meta, "posting_provenance": "live", "judgment_provenance": "human",
            "ranking": results, "promotion_checks": gates,
            "cross_minus_hybrid_ndcg_at_5": delta, "p95_ratio": p95_ratio,
            "cross_top_ten_outside_judgment_pool": unjudged, "regressions": regressions,
            "decision": "eligible for promotion" if all(gates.values()) else "retain current default",
        }
        output = args.output / "cross-encoder.json"
        output.write_text(json.dumps(report, indent=2) + "\n")
        print(output)
        print(json.dumps({
            "scores": scores, "checks": gates, "unjudged": unjudged, "regressions": regressions,
        }, indent=2))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
