from dataclasses import replace
import json
from pathlib import Path
from statistics import mean
from time import perf_counter
from uuid import uuid4

from sqlalchemy import insert

from campusmatch.db.core import epoch
from campusmatch.db.schema import feedback, sessions
from campusmatch.search.contracts import Criteria
from campusmatch.search.service import search
from campusmatch.settings import ROOT, Settings
from evals.corpus import index_corpus, read, seed_ranking
from evals.fixture_vectors import KEY, FixtureEncoder
from evals.ranking import ndcg, percentiles, recall
from evals.reporting import metadata
from evals.support import isolated_database


def run(engine, settings):
    encoder = FixtureEncoder()
    seed_ranking(engine)
    index_corpus(engine, encoder, KEY)
    owner = uuid4().hex
    now = epoch()
    with engine.begin() as connection:
        connection.execute(
            insert(sessions).values(id=owner, expires_at=now + 600, rate_window=now)
        )
        connection.execute(
            insert(feedback).values(
                owner=owner,
                job_id="S13",
                state="hidden",
                reason="too_senior",
                created_at=now,
            )
        )
    outcomes = []
    for case in read("feedback-intents"):
        criteria = Criteria(
            query=case["query"],
            role="backend",
            locations=[{"mode": "remote", "country": "IN"}],
            preferred_skills=case["prefer"],
            pay_policy="confirmed_paid",
        )
        row = {"case": case["id"], "judgments": case["grades"], "variants": {}}
        for reason in (False, True):
            config = replace(settings, ranker="personalized", reason_rerank=reason)
            start = perf_counter()
            with engine.connect() as connection:
                cards, ranking, _ = search(
                    connection,
                    config,
                    owner,
                    criteria,
                    encoder.encode(case["query"]),
                    model_key=KEY,
                )
            ids = [card["id"] for card in cards]
            assert "S13" not in ids
            row["variants"]["reason" if reason else "explicit"] = {
                "ids": ids,
                "ndcg_at_5": ndcg(case["grades"], ids),
                "recall_at_10": recall(case["grades"], ids, k=10),
                "latency_ms": (perf_counter() - start) * 1000,
                "ranking": ranking,
            }
        row["delta_ndcg_at_5"] = (
            row["variants"]["reason"]["ndcg_at_5"]
            - row["variants"]["explicit"]["ndcg_at_5"]
        )
        outcomes.append(row)
    return outcomes


def main():
    from argparse import ArgumentParser

    parser = ArgumentParser()
    parser.add_argument("--output", default=ROOT / ".state/feedback", type=Path)
    parser.add_argument(
        "--database", choices=["configured", "sqlite"], default="configured"
    )
    args = parser.parse_args()
    settings = replace(Settings(), data_mode="fixture")
    with isolated_database(
        "sqlite:///:memory:" if args.database == "sqlite" else settings.database_url
    ) as engine:
        rows = run(engine, settings)
        meta = metadata(engine, settings, "synthetic-feedback", KEY)
        meta["configuration"].update(
            ranker="personalized",
            reason_bonus=0.08,
            criteria="identical across variants",
        )
    averages = {
        name: {
            "ndcg_at_5": mean(r["variants"][name]["ndcg_at_5"] for r in rows),
            "recall_at_10": mean(r["variants"][name]["recall_at_10"] for r in rows),
            "latency_ms": percentiles(
                [r["variants"][name]["latency_ms"] for r in rows]
            ),
        }
        for name in ("explicit", "reason")
    }
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "feedback-synthetic.json").write_text(
        json.dumps({"metadata": meta, "summary": averages, "cases": rows}, indent=2)
        + "\n"
    )
    lines = [
        "# Feedback reranking · synthetic judgments",
        "",
        "Both variants exclude the same hidden posting. Only the reason-based variant uses the user-confirmed reason.",
        "",
        "| Case | Explicit nDCG@5 | With reason | Delta |",
        "|---|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| {row['case']} | {row['variants']['explicit']['ndcg_at_5']:.3f} | {row['variants']['reason']['ndcg_at_5']:.3f} | {row['delta_ndcg_at_5']:+.3f} |"
        )
    lines.extend(
        [
            "",
            f"Mean nDCG@5 {averages['explicit']['ndcg_at_5']:.3f} with explicit preferences and {averages['reason']['ndcg_at_5']:.3f} with the reason flag.",
            f"Observed p95 {averages['explicit']['latency_ms']['p95']} ms and {averages['reason']['latency_ms']['p95']} ms, respectively.",
            f"Pooled recall@10 {averages['explicit']['recall_at_10']:.3f} and {averages['reason']['recall_at_10']:.3f}, respectively.",
            "A prior seniority objection can conflict with the next query’s intent. The advanced-task case preserves that regression for review.",
            "Serving default stays keyword and the reason flag stays off. This experiment uses fixture vectors, authored synthetic relevance and no participant judgments.",
        ]
    )
    (args.output / "feedback-synthetic.md").write_text("\n".join(lines) + "\n")
    print(args.output / "feedback-synthetic.md")


if __name__ == "__main__":
    main()
