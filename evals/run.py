from argparse import ArgumentParser
from contextlib import ExitStack
from dataclasses import replace
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import sys
from time import perf_counter

from fastapi.testclient import TestClient
from sqlalchemy import insert
from sqlalchemy.exc import SQLAlchemyError

from campusmatch.db.core import make_engine
from campusmatch.agent.openai import OpenAIAgent, ProviderUnavailable
from campusmatch.api.main import create_app
from campusmatch.db.core import epoch
from campusmatch.db.schema import eval_runs
from campusmatch.ingest.fixtures import seed
from campusmatch.ingest.store import MODEL_KEY
from campusmatch.search.encoder import local_encoder
from campusmatch.search.reranker import MODEL_KEY as CROSS_MODEL, local_reranker
from campusmatch.settings import ROOT, Settings
from evals.behavior import HEADERS, run_behavior
from evals.corpus import index_corpus, read, seed_ranking
from evals.fixture_vectors import KEY as FIXTURE_KEY, FixtureEncoder
from evals.p2 import evaluate as evaluate_p2
from evals.ranking import compare, percentiles
from evals.reporting import SEED, metadata, render
from evals.review import agreement, export_review, grounding_review, read_judgments
from evals.support import isolated_database, local_asyncio_wakeup

VARIANTS = ["keyword", "vector", "hybrid", "personalized"]
DEFAULT_MODEL = "gpt-4.1-mini-2025-04-14"


class Budget:
    def __init__(self, settings):
        self.calls = 0
        self.spent_upper = 0.0
        self.max_calls = int(os.getenv("LIVE_EVAL_MAX_CALLS", "10"))
        self.max_usd = float(os.getenv("LIVE_EVAL_MAX_USD", ".10"))
        default_input, default_output = (
            ("0.4", "1.6") if settings.model == DEFAULT_MODEL else ("0", "0")
        )
        self.input_price = float(os.getenv("LIVE_EVAL_INPUT_PER_MTOK", default_input))
        self.output_price = float(
            os.getenv("LIVE_EVAL_OUTPUT_PER_MTOK", default_output)
        )
        if not (
            0 < self.max_calls <= 100
            and 0 < self.max_usd <= 100
            and self.input_price > 0
            and self.output_price > 0
        ):
            raise ValueError(
                "Configure positive call and spending ceilings and verified model rates"
            )

    def reserve(self, body):
        # UTF-8 byte count with protocol allowance is a conservative input token bound.
        tokens = len(json.dumps(body, ensure_ascii=False).encode()) + 1024
        upper = (
            tokens * self.input_price
            + body["max_completion_tokens"] * self.output_price
        ) / 1e6
        if self.calls + 1 > self.max_calls or self.spent_upper + upper > self.max_usd:
            raise ProviderUnavailable("Live evaluation budget exhausted")
        self.calls += 1
        self.spent_upper += upper


def direct_baseline(engine, settings):
    samples = []
    with TestClient(create_app(settings, engine), headers=HEADERS) as client:
        client.post("/v1/search", json={"criteria": {"query": "backend"}})
        for _ in range(35):
            start = perf_counter()
            response = client.post(
                "/v1/search",
                json={"criteria": {"query": "backend", "graduation_year": 2028}},
            )
            assert response.status_code == 200, response.text
            samples.append((perf_counter() - start) * 1000)
    return percentiles(samples)


def persist(engine, args, report):
    args.output.mkdir(parents=True, exist_ok=True)
    filename = {"offline": "offline", "live": "live-model", "demo": "demo"}[args.mode]
    if args.judgments or args.grounding_judgments:
        filename = "human-reviewed"
    if args.p2:
        filename = "p2"
    meta = report["metadata"]
    serialized = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    (args.output / f"{filename}.json").write_text(serialized)
    (args.output / f"{filename}.md").write_text(render(report))
    (args.output / f"{filename}.failures.json").write_text(
        json.dumps(report["failures"], indent=2) + "\n"
    )
    run_dir = args.output / "runs"
    run_dir.mkdir(exist_ok=True)
    (run_dir / f"{meta['run_id']}.json").write_text(serialized)
    with engine.begin() as connection:
        connection.execute(
            insert(eval_runs).values(
                id=meta["run_id"],
                mode=meta["mode"],
                created_at=epoch(),
                config=meta,
                metrics={
                    "failure_count": len(report["failures"]),
                    "ranking": report.get("ranking", {}).get("heldout"),
                },
            )
        )


def offline_report(
    stack, engine, settings, args, report, encoder, model, encoder_mode, variants
):
    fixture_count = seed(engine)
    direct = direct_baseline(engine, settings)
    ranking_db = stack.enter_context(isolated_database(settings.database_url))
    count = seed_ranking(ranking_db)
    if encoder:
        index_corpus(ranking_db, encoder, model)
    queries = read("search-intents")
    human = read_judgments(args.judgments) if args.judgments else None
    ranking = compare(
        ranking_db, settings, queries, variants, encoder, model, human=human
    )
    behavior = report["behavior"]
    report.update(
        ranking=ranking,
        encoder_mode=encoder_mode,
        judgment_mode="human grades"
        if human
        else "authored synthetic relevance assumptions",
        efficiency={
            "direct": direct,
            "chat": percentiles(behavior["latencies_ms"]),
            "concurrency": 1,
            "fixture_postings": fixture_count,
            "ranking_postings": count,
            "fixture_tokens": 0,
        },
    )
    report["metadata"]["configuration"]["variants"] = variants
    if args.second_reviewer:
        report["reviewer_agreement"] = agreement(
            human, read_judgments(args.second_reviewer)
        )
    review_dir = args.output / "review"
    review_dir.mkdir(parents=True, exist_ok=True)
    export_review(
        ranking_db, review_dir, queries, ranking, behavior["review_claims"], SEED
    )
    for case in queries:
        for name, outcome in ranking["per_query"][case["id"]].items():
            baseline = (
                ranking["per_query"][case["id"]].get("keyword", {}).get("ndcg_at_5")
            )
            actual = outcome["ndcg_at_5"]
            outcome["ndcg_delta_vs_keyword"] = (
                actual - baseline
                if baseline is not None and actual is not None
                else None
            )
            if case["expect_empty"] and not outcome["returned_empty"]:
                report["failures"].append(
                    {"query": case["id"], "ranker": name, "issue": "expected empty"}
                )


def main():
    parser = ArgumentParser(description="Reproducible CampusMatch evaluation")
    parser.add_argument("mode", choices=["offline", "live", "demo"])
    parser.add_argument(
        "--database", choices=["configured", "sqlite"], default="configured"
    )
    parser.add_argument("--output", default=ROOT / "evals/reports", type=Path)
    parser.add_argument(
        "--encoder", choices=["fixture", "local", "off"], default="fixture"
    )
    parser.add_argument(
        "--ranker", action="append", choices=[*VARIANTS, "cross_encoder"]
    )
    parser.add_argument("--judgments", type=Path)
    parser.add_argument("--second-reviewer", type=Path)
    parser.add_argument("--grounding-judgments", type=Path)
    parser.add_argument("--turn-limit", type=int, default=4)
    parser.add_argument("--p2", action="store_true", help="Run the P2 ranking comparison only")
    parser.add_argument("--corpus", choices=["fixture", "live"], default="fixture")
    parser.add_argument("--as-of", type=datetime.fromisoformat)
    args = parser.parse_args()
    if args.as_of is not None and (
        not args.p2 or args.corpus != "live" or args.as_of.utcoffset() is None
    ):
        parser.error("--as-of requires a timezone-aware timestamp for a live P2 corpus")
    settings = Settings()
    settings = replace(
        settings,
        database_url="sqlite:///:memory:"
        if args.database == "sqlite"
        else settings.database_url,
        data_mode="live" if args.p2 and args.corpus == "live" else "fixture",
        secure_cookie=False,
        trace=True,
        agent_mode="openai" if args.mode == "live" else "fixture",
        ranker="keyword",
        reason_rerank=False,
        embedding_mode="off",
        search_as_of=(
            args.as_of or datetime.now(UTC)
            if args.p2 and args.corpus == "live" else None
        ),
    )
    variants = args.ranker or (["keyword"] if args.encoder == "off" else VARIANTS)
    if args.p2:
        if args.mode != "offline" or args.grounding_judgments or args.second_reviewer:
            sys.exit("--p2 supports offline retrieval evaluation and primary relevance judgments.")
        if args.corpus == "live" and args.encoder != "local":
            sys.exit("Live corpus evaluation requires the pinned local encoder.")
        variants = args.ranker or ["keyword", "vector", "hybrid"]
        if set(variants) != {"keyword", "vector", "hybrid"} or len(variants) != 3:
            sys.exit("P2 pools require keyword, vector and hybrid.")
    if args.mode == "live" and not settings.api_key:
        sys.exit(
            "Live-model evaluation requires OPENAI_API_KEY and an approved spending ceiling."
        )
    if args.second_reviewer and not args.judgments:
        sys.exit("Supply --judgments before --second-reviewer.")
    if args.judgments and args.mode != "offline":
        sys.exit("Human relevance judgments require offline ranking mode.")
    if args.turn_limit < 1:
        sys.exit("--turn-limit must be positive")
    if "cross_encoder" in variants and args.encoder != "local":
        sys.exit("Cross-encoder scoring requires real local model caches.")
    encoder_mode, model, encoder = {
        "fixture": ("fixture-hash", FIXTURE_KEY, FixtureEncoder()),
        "off": ("off", "lexical", None),
        "local": ("real-local", MODEL_KEY, None),
    }[args.encoder]
    if args.mode == "offline" and args.encoder == "local":
        encoder = local_encoder(settings.model_cache)
        if encoder is None:
            sys.exit("Real encoder unavailable. Run make fetch-model first.")
    if "cross_encoder" in variants and local_reranker(settings.model_cache) is None:
        sys.exit("Real reranker unavailable. Run make fetch-cross-encoder first.")
    if args.encoder == "off" and any(name != "keyword" for name in variants):
        sys.exit("Select keyword ranking when the encoder is off.")
    try:
        with ExitStack() as stack:
            stack.enter_context(local_asyncio_wakeup())
            if args.p2 and args.corpus == "live":
                engine = make_engine(settings.database_url)
                stack.callback(engine.dispose)
            else:
                engine = stack.enter_context(isolated_database(settings.database_url))
            if args.p2:
                if args.corpus == "fixture":
                    seed_ranking(engine)
                    index_corpus(engine, encoder, model)
                meta = metadata(engine, settings, "p2-" + args.corpus, model)
                report = evaluate_p2(
                    engine, settings, args, encoder, model, encoder_mode, meta, variants
                )
                persist(engine, args, report)
                print(f"P2 {args.corpus} comparison · {len(report['failures'])} failures · {args.output}")
                for pending in report["pending"]:
                    print(pending)
                return
            budget = Budget(settings) if args.mode == "live" else None
            agent = OpenAIAgent(settings, reserve=budget.reserve) if budget else None
            mode = {
                "offline": "offline-fixture-and-synthetic",
                "live": "live-provider-model-on-fixtures",
                "demo": "scripted-fixture-replay",
            }[args.mode]
            if args.judgments or args.grounding_judgments:
                mode = "human-reviewed"
            meta = metadata(
                engine,
                settings,
                mode,
                settings.model
                if agent
                else model
                if args.mode == "offline"
                else "fixture-grammar-v1",
            )
            if "cross_encoder" in variants:
                meta["cross_encoder_revision"] = CROSS_MODEL
            behavior = run_behavior(
                engine,
                settings,
                agent,
                limit=args.turn_limit if agent else None,
                demo_only=args.mode == "demo",
            )
            report = {
                "metadata": meta,
                "behavior": behavior,
                "failures": behavior["failures"].copy(),
            }
            if (
                behavior["grounding"]["missing_or_invalid_span"]
                or behavior["grounding"]["invented_id"]
            ):
                report["failures"].append({"grounding": behavior["grounding"]})
            if args.mode == "offline":
                offline_report(
                    stack,
                    engine,
                    settings,
                    args,
                    report,
                    encoder,
                    model,
                    encoder_mode,
                    variants,
                )
            if agent:
                report.update(usage=agent.usage, reserved_usd_upper=budget.spent_upper)
            if args.grounding_judgments:
                report["human_grounding"] = grounding_review(
                    args.grounding_judgments, behavior["review_claims"]
                )
                report["failures"].extend(report["human_grounding"]["issues"])
            persist(engine, args, report)
            if args.mode == "demo":
                for turn in behavior["traces"]:
                    print(f"{turn['message']}\n  {turn['text']}  {turn['result_ids']}")
            print(
                f"{meta['mode']} · {len(report['failures'])} failures · {args.output}"
            )
            if report["failures"]:
                sys.exit(1)
    except (SQLAlchemyError, ValueError) as error:
        if isinstance(error, SQLAlchemyError):
            sys.exit(
                "Evaluation database unavailable. Check PostgreSQL and pgvector or use --database sqlite for fixture mechanics."
            )
        sys.exit(str(error))


if __name__ == "__main__":
    main()
