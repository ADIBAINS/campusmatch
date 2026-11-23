"""Synthetic scale benchmark. PostgreSQL is the default; NumPy is an exact-only reference."""

from argparse import ArgumentParser
import json
from pathlib import Path
import os
import sys
from time import perf_counter

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from campusmatch.db.core import make_engine
from campusmatch.settings import DIMENSIONS, ROOT, Settings
from evals.ranking import percentiles
from evals.reporting import SEED, metadata

FILTERS = (1.0, 0.10, 0.01)
CONFIGURATIONS = [(40, "off"), (100, "off"), (200, "off"), (100, "strict_order")]
TOP = 10
BUCKETS = 10_000


def summarize(timings, truth, results):
    recall = [
        len(set(wanted) & set(found)) / len(wanted)
        for wanted, found in zip(truth, results, strict=True)
        if wanted
    ]
    return {
        "latency_ms": percentiles(timings),
        "recall_at_10": sum(recall) / len(recall) if recall else None,
        "underfilled": sum(
            len(found) < len(wanted)
            for wanted, found in zip(truth, results, strict=True)
        ),
        "queries": len(results),
    }


def generate(np, size, queries):
    generator = np.random.default_rng(SEED)
    corpus = generator.standard_normal((size, DIMENSIONS), dtype=np.float32)
    corpus /= np.linalg.norm(corpus, axis=1, keepdims=True)
    probe = generator.standard_normal((queries, DIMENSIONS), dtype=np.float32)
    probe /= np.linalg.norm(probe, axis=1, keepdims=True)
    buckets = generator.permutation(np.arange(size, dtype=np.int32) % BUCKETS)
    return corpus, probe, buckets


def numpy_scale(np, corpus, probes, buckets):
    rows = []
    for selectivity in FILTERS:
        subset = np.flatnonzero(buckets < int(BUCKETS * selectivity))
        eligible = np.ascontiguousarray(corpus[subset])
        timings, ids = [], []
        for query in probes:
            start = perf_counter()
            scores = eligible @ query
            best = np.lexsort((subset, -scores))[:TOP]
            result = subset[best].tolist()
            timings.append((perf_counter() - start) * 1000)
            ids.append(result)
        rows.append(
            {
                "method": "numpy-exact",
                "selectivity": selectivity,
                "eligible": len(subset),
                "index_bytes": None,
                "index_build_ms": None,
                **summarize(timings, ids, ids),
                "sample_result_ids": ids[0],
            }
        )
    return rows


def pg_insert_corpus(connection, corpus, buckets):
    connection.execute(
        text(
            f"CREATE TEMP TABLE bench (id integer PRIMARY KEY, bucket integer NOT NULL, embedding vector({DIMENSIONS}) NOT NULL)"
        )
    )
    raw = connection.connection.driver_connection
    with raw.cursor().copy("COPY bench (id, bucket, embedding) FROM STDIN") as copy:
        for index, vector in enumerate(corpus):
            serialized = (
                "[" + ",".join(format(float(value), ".8g") for value in vector) + "]"
            )
            copy.write_row((index, int(buckets[index]), serialized))
    connection.execute(text("ANALYZE bench"))


QUERY = """
SELECT id FROM bench WHERE bucket < :threshold
ORDER BY embedding <=> CAST(:query AS vector) LIMIT 10
"""


def query_pg(connection, probe, selectivity, configuration):
    method, ef, iterative = configuration
    with connection.begin():
        if method == "hnsw":
            connection.execute(text("SET LOCAL enable_seqscan = off"))
            connection.execute(
                text("SELECT set_config('hnsw.ef_search', :ef, true)"), {"ef": str(ef)}
            )
            connection.execute(
                text("SELECT set_config('hnsw.iterative_scan', :scan, true)"),
                {"scan": iterative},
            )
        else:
            connection.execute(text("SET LOCAL enable_indexscan = off"))
            connection.execute(text("SET LOCAL enable_bitmapscan = off"))
        threshold = int(BUCKETS * selectivity)
        formatted = [
            "[" + ",".join(format(float(value), ".8g") for value in vector) + "]"
            for vector in probe
        ]
        parameters = [{"query": query, "threshold": threshold} for query in formatted]
        plan = "\n".join(
            connection.execute(text("EXPLAIN " + QUERY), parameters[0]).scalars()
        )
        if ("bench_hnsw" in plan) != (method == "hnsw"):
            raise RuntimeError(f"Unexpected {method} query plan")
        # One unmeasured warmup per combination.
        connection.execute(text(QUERY), parameters[0]).all()
        times, ids = [], []
        for attrs in parameters:
            start = perf_counter()
            ids.append(list(connection.execute(text(QUERY), attrs).scalars()))
            times.append((perf_counter() - start) * 1000)
        return times, ids, plan


def pg_scale(engine, corpus, probe, buckets):
    with engine.connect() as connection:
        # Psycopg can reuse a generic prepared plan across the exact and HNSW
        # transactions even though their planner switches differ.
        connection.connection.driver_connection.prepare_threshold = None
        with connection.begin():
            pg_insert_corpus(connection, corpus, buckets)
        with connection.begin():
            connection.execute(text("SET LOCAL maintenance_work_mem = '256MB'"))
            connection.execute(text("SET LOCAL max_parallel_maintenance_workers = 0"))
            start = perf_counter()
            connection.execute(
                text(
                    "CREATE INDEX bench_hnsw ON bench USING hnsw (embedding vector_cosine_ops) WITH (m=16, ef_construction=64)"
                )
            )
            build = (perf_counter() - start) * 1000
            size = connection.scalar(
                text("SELECT pg_relation_size('pg_temp.bench_hnsw')")
            )
        rows = []
        for selectivity in FILTERS:
            eligible = int((buckets < int(BUCKETS * selectivity)).sum())
            times, truth, plan = query_pg(
                connection, probe, selectivity, ("exact", None, None)
            )
            if any(len(result) != min(TOP, eligible) for result in truth):
                raise RuntimeError("Exact retrieval returned an incomplete reference set")
            rows.append(
                {
                    "method": "pgvector-exact",
                    "selectivity": selectivity,
                    "eligible": eligible,
                    "query_plan": plan,
                    "index_bytes": None,
                    "index_build_ms": None,
                    **summarize(times, truth, truth),
                }
            )
            for ef, iterative in CONFIGURATIONS:
                times, ids, plan = query_pg(
                    connection, probe, selectivity, ("hnsw", ef, iterative)
                )
                rows.append(
                    {
                        "method": "pgvector-hnsw",
                        "ef_search": ef,
                        "iterative_scan": iterative,
                        "eligible": eligible,
                        "selectivity": selectivity,
                        "index_bytes": size,
                        "index_build_ms": round(build, 3),
                        "query_plan": plan,
                        **summarize(times, truth, ids),
                    }
                )
        with connection.begin():
            connection.execute(text("DROP TABLE bench"))
    return rows


def write_report(output, report):
    output.mkdir(parents=True, exist_ok=True)
    engine = report["engine"]
    name = f"scale-{engine}"
    (output / f"{name}.json").write_text(json.dumps(report, indent=2) + "\n")
    lines = [
        f"# CampusMatch synthetic scale benchmark · {engine}",
        "",
        "Unit-normalized Gaussian vectors and a synthetic geography bucket. Each query uses cosine top 10 over the selected subset.",
        "Defaults use seed 12345, 384 dimensions and one serial client.",
        "",
    ]
    if engine == "numpy":
        lines.append(
            "NumPy exact timings are a local reference. PostgreSQL and HNSW latency, recall and index costs require the PostgreSQL run."
        )
    else:
        lines.append("Database timings include client execution and fetching.")
    lines.extend(
        [
            "",
            "| Postings | Method | Selectivity | Hits short | Recall@10 | p95 ms | Build ms | Index bytes |",
            "|---:|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for size, measurements in report["measurements"].items():
        for row in measurements:
            settings = (
                f" ef={row['ef_search']} {row['iterative_scan']}"
                if "ef_search" in row
                else ""
            )
            lines.append(
                f"| {size} | {row['method']}{settings} | {row['selectivity']:.0%} | {row['underfilled']} | {row['recall_at_10']:.3f} | {row['latency_ms']['p95']} | {row['index_build_ms'] or '—'} | {row['index_bytes'] or '—'} |"
            )
    lines.extend(
        [
            "",
            "Use the exact measurements at the same selectivity as the baseline when approximate search underfills the result set.",
            "Choose an index for a serving workload using its observed recall, latency and selectivity.",
        ]
    )
    (output / f"{name}.md").write_text("\n".join(lines) + "\n")
    print(output / f"{name}.md")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--engine", choices=("pgvector", "numpy"), default="pgvector")
    parser.add_argument("--sizes", type=int, nargs="+", default=[10_000, 100_000])
    parser.add_argument("--queries", type=int, default=20)
    parser.add_argument("--output", type=Path, default=ROOT / "evals/reports")
    args = parser.parse_args()
    if (
        any(not 1000 <= size <= 100_000 for size in args.sizes)
        or not 1 <= args.queries <= 100
    ):
        sys.exit("Choose 1,000 to 100,000 synthetic postings and 1 to 100 queries.")
    settings = Settings()
    if args.engine == "pgvector" and not settings.database_url.startswith("postgresql"):
        sys.exit(
            "A PostgreSQL DATABASE_URL with pgvector is required for HNSW measurements."
        )
    try:
        import numpy as np
    except ImportError:
        sys.exit(
            "Install the benchmark dependency with uv pip install -r backend/requirements-benchmark.txt."
        )
    database = make_engine(settings.database_url)
    if args.engine == "pgvector":
        try:
            with database.connect() as connection:
                version = connection.scalar(
                    text("SELECT extversion FROM pg_extension WHERE extname='vector'")
                )
                postgres = connection.scalar(text("SHOW server_version"))
        except SQLAlchemyError:
            sys.exit(
                "PostgreSQL is unreachable. Start the database and apply migrations before benchmarking."
            )
        if not version or tuple(map(int, version.split(".")[:2])) < (0, 8):
            sys.exit("The filtered HNSW comparison requires pgvector 0.8 or newer.")
    else:
        version = postgres = None
    report = {
        "metadata": metadata(database, settings, "synthetic-scale", "gaussian-float32"),
        "engine": args.engine,
        "pgvector_version": version,
        "postgres_version": postgres,
        "numpy_version": np.__version__,
        "blas_threads": os.getenv("OPENBLAS_NUM_THREADS"),
        "dimensions": DIMENSIONS,
        "samples_per_configuration": args.queries,
        "hnsw_construction": {"m": 16, "ef_construction": 64},
        "measurements": {},
    }
    try:
        for size in args.sizes:
            config = generate(np, size, args.queries)
            print(
                f"Benchmarking {size:,} synthetic postings via {args.engine}",
                flush=True,
            )
            report["measurements"][size] = (
                pg_scale(database, *config)
                if args.engine == "pgvector"
                else numpy_scale(np, *config)
            )
    finally:
        database.dispose()
    write_report(args.output, report)


if __name__ == "__main__":
    main()
