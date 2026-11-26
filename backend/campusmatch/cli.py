from argparse import ArgumentParser
import csv
import json
from pathlib import Path
import sys

from alembic import command
from alembic.config import Config
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from campusmatch.db.core import epoch, make_engine
from campusmatch.db.schema import jobs
from campusmatch.ingest.board_config import BUNDLED_CATALOG, BOARD_SETTINGS, discover_sources
from campusmatch.ingest.corpus import corpus_counts, fetch_corpus, import_csv
from campusmatch.ingest.diagnostics import service_diagnostics
from campusmatch.ingest.fixtures import FIXTURE_SOURCE, close_fixture_e, seed
from campusmatch.ingest.greenhouse import SourceReadError, SyncBusy, run_sync
from campusmatch.ingest.link_checks import observe
from campusmatch.ingest.reparse import reparse_current
from campusmatch.ingest.worker import embed_once, replay, work
from campusmatch.search.contracts import Criteria
from campusmatch.api.email import email_provider_from_settings
from campusmatch.search.daily_digest import generate, send_email_digests
from campusmatch.search.encoder import SentenceEncoder, local_encoder
from campusmatch.search.repository import eligible, keyword_query
from campusmatch.search.reranker import CrossReranker, MODEL_KEY as CROSS_MODEL
from campusmatch.logging import configure_logging
from campusmatch.settings import (
    DIMENSIONS,
    EMBEDDING_MODEL,
    EMBEDDING_REVISION,
    ROOT,
    Settings,
)


def migrate(engine, target="head", *, version_schema=None):
    config = Config(str(ROOT / "alembic.ini"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        config.attributes["version_schema"] = version_schema
        command.upgrade(config, target)


def explain(engine, settings, output):
    criteria = Criteria.model_validate(
        {
            "query": "backend",
            "role": "backend",
            "graduation_year": 2028,
            "pay_policy": "confirmed_paid",
            "locations": [
                {"mode": "office", "city": "Delhi NCR"},
                {"mode": "remote", "country": "IN"},
            ],
        }
    )
    with engine.connect() as connection:
        dialect = connection.dialect.name
        prefix = (
            "EXPLAIN (ANALYZE, BUFFERS) "
            if dialect == "postgresql"
            else "EXPLAIN QUERY PLAN "
        )
        compiled = keyword_query(
            eligible(settings, None, criteria), criteria, dialect
        ).compile(
            dialect=connection.dialect,
            compile_kwargs={"render_postcompile": True},
        )
        parameters = (
            tuple(compiled.params[k] for k in compiled.positiontup)
            if compiled.positiontup
            else compiled.params
        )
        rows = connection.exec_driver_sql(prefix + str(compiled), parameters).all()
        count = connection.scalar(select(func.count()).select_from(jobs))
    plan = "\n".join(
        str(row[0]) if dialect == "postgresql" else str(row[-1]) for row in rows
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        f"# {dialect} search query plan\n\n"
        f"Corpus rows in database {count}. Data mode `{settings.data_mode}`.\n\n"
        f"```json\n{criteria.model_dump_json(indent=2)}\n```\n\n```text\n{plan}\n```\n"
    )
    print(output)


def main():
    parser = ArgumentParser(description="CampusMatch service commands")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in (
        "migrate",
        "seed",
        "close-fixture-e",
        "fetch-model",
        "fetch-cross-encoder",
    ):
        sub.add_parser(name)
    run = sub.add_parser("sync")
    run.add_argument("board")
    run.add_argument("--provider", choices=BOARD_SETTINGS, default="greenhouse")
    run.add_argument("--output", type=Path)
    discovery = sub.add_parser("discover-sources")
    discovery.add_argument("csv", type=Path)
    discovery.add_argument("--catalog", type=Path, default=BUNDLED_CATALOG)
    discovery.add_argument("--apply", action="store_true")
    retry = sub.add_parser("replay")
    retry.add_argument("job")
    retry.add_argument("--reason", required=True)
    worker = sub.add_parser("worker")
    worker.add_argument("--once", action="store_true")
    optional = sub.add_parser("explain")
    optional.add_argument("--output", type=Path, required=True)
    sub.add_parser("embed")
    sub.add_parser("digest")
    links = sub.add_parser("verify-links")
    links.add_argument("--limit", type=int, default=25)
    reparse = sub.add_parser("reparse")
    reparse_mode = reparse.add_mutually_exclusive_group()
    reparse_mode.add_argument("--apply", action="store_true")
    reparse_mode.add_argument("--dry-run", action="store_true")
    reparse.add_argument("--output", type=Path)
    sub.add_parser("diagnostics")
    corpus = sub.add_parser("corpus")
    corpus.add_argument("--csv", type=Path)
    corpus.add_argument("--collection")
    corpus.add_argument("--fetch", action="store_true")
    corpus.add_argument("--synthetic-count", type=int)
    args = parser.parse_args()
    if args.command == "discover-sources":
        try:
            print(json.dumps(discover_sources(args.csv, args.catalog, apply=args.apply), indent=2))
        except (OSError, ValueError, TypeError, KeyError, csv.Error) as error:
            sys.exit(f"Could not read source discovery inputs ({type(error).__name__}).")
        return
    settings = Settings()
    configure_logging()
    if args.command == "fetch-cross-encoder":
        try:
            CrossReranker(settings.model_cache, fetch=True)
            print(json.dumps({"model": CROSS_MODEL, "cache": settings.model_cache}))
        except (ImportError, OSError, RuntimeError, ValueError) as error:
            sys.exit(
                f"Cross-encoder setup failed ({type(error).__name__}). Install backend/requirements-models.txt and enable model download."
            )
        return
    if args.command == "fetch-model":
        try:
            encoder = SentenceEncoder(settings.model_cache, fetch=True)
            print(
                json.dumps(
                    {
                        "model": EMBEDDING_MODEL,
                        "revision": EMBEDDING_REVISION,
                        "dimensions": len(encoder.encode("CampusMatch")),
                        "cache": settings.model_cache,
                    }
                )
            )
        except (ImportError, OSError, RuntimeError, ValueError) as error:
            sys.exit(
                f"Model setup failed ({type(error).__name__}). Install backend/requirements-models.txt and enable model download."
            )
        return
    engine = make_engine(settings.database_url)
    try:
        if args.command == "migrate":
            migrate(engine)
        elif args.command == "seed":
            if settings.data_mode != "fixture":
                sys.exit("Fixture seed requires DATA_MODE=fixture.")
            seed(engine)
            with engine.connect() as connection:
                count = connection.scalar(
                    select(func.count())
                    .select_from(jobs)
                    .where(jobs.c.source_id == FIXTURE_SOURCE)
                )
            print(f"Fixture postings {count}")
        elif args.command == "close-fixture-e":
            if settings.data_mode != "fixture":
                sys.exit("Fixture closure requires DATA_MODE=fixture.")
            close_fixture_e(engine)
            print("Fixture posting E closed")
        elif args.command == "sync":
            report = run_sync(engine, settings, args.board, provider_name=args.provider)
            output = json.dumps(report, indent=2)
            if args.output:
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(output + "\n")
            print(output)
        elif args.command == "replay":
            count = replay(engine, args.job, args.reason)
            print(f"Requeued {count} tasks")
            if not count:
                sys.exit(1)
        elif args.command == "worker":
            work(engine, settings, once=args.once)
        elif args.command == "embed":
            encoder = local_encoder(settings.model_cache)
            if encoder is None:
                sys.exit(
                    "Local embedding model unavailable. Run make fetch-model first."
                )
            count = 0
            while embed_once(engine, encoder):
                count += 1
            print(f"Processed {count} embedding tasks with {DIMENSIONS} dimensions")
        elif args.command == "explain":
            explain(engine, settings, args.output)
        elif args.command == "digest":
            count = generate(engine, settings)
            send_email_digests(
                engine, settings, email_provider_from_settings(settings)
            )
            print(f"Created {count} daily digests.")
        elif args.command == "verify-links":
            print(json.dumps({"posting_provenance": "live", "links": observe(engine, settings, args.limit)}))
        elif args.command == "reparse":
            report = reparse_current(
                engine, apply=args.apply, now=epoch()
            )
            output = json.dumps(report, indent=2)
            if args.output:
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(output + "\n")
            print(output)
            if report["errors"]:
                sys.exit(1)
        elif args.command == "diagnostics":
            with engine.connect() as connection:
                report = service_diagnostics(connection, settings.build_revision)
            print(json.dumps(report, indent=2))
        elif args.command == "corpus":
            if bool(args.csv) != bool(args.collection):
                sys.exit("Supply both --csv and --collection.")
            if args.csv:
                count = import_csv(engine, args.collection, args.csv)
                print(f"Imported {count} curated postings from collection {args.collection}.")
            errors = fetch_corpus(engine, settings) if args.fetch else []
            if args.synthetic_count is not None:
                if not 1 <= args.synthetic_count <= 10_000:
                    sys.exit("--synthetic-count must be between 1 and 10000.")
                from evals.corpus import add_synthetic

                count = add_synthetic(engine, count=args.synthetic_count)
                print(f"Upserted {count} synthetic internship postings.")
            print(json.dumps(corpus_counts(engine), indent=2))
            if errors:
                sys.exit("\n".join(errors))
    except (SQLAlchemyError, SourceReadError, SyncBusy, ValueError, OSError) as error:
        if isinstance(error, SQLAlchemyError):
            sys.exit(
                "Database command failed. Check database access, pgvector, and migrations."
            )
        sys.exit(str(error))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
