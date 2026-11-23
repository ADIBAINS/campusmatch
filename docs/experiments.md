# Ranking and scale experiments

**Serving default: keyword.** No advanced ranker passed a promotion gate in this checkout. Exact semantic retrieval, reciprocal rank fusion, explicit preference reranking and the cross-encoder are available as selectable variants. The reason flag defaults to off.

## Retrieval quality

The held-out ranking comparison has 22 scored queries and four deliberately empty ones. It uses 21 fictional postings and synthetic relevance assumptions. Hash vectors allow the four retrieval variants to run in a credential-free test, including exact eligibility and revision checks. Their nDCG and recall describe mechanics on this small corpus. The local MiniLM encoder, human relevance studies and production PostgreSQL timings remain separate gates.

One lexical failure is the held-out query “relational database queries” for the two PostgreSQL listings. Neither job used all those words in the canonical text. The hard SQL filters correctly limited the candidate pool, but keyword retrieval lost both candidates. The hash-vector branch retrieved them in the tiny eligible pool. A real encoder and blinded labels should determine whether that behavior transfers. See per-query IDs and branch ranks in the [offline JSON](../evals/reports/offline.json).

```bash
make fetch-model
make eval EVAL_ARGS='--encoder local --output .state/real-encoder'
make fetch-cross-encoder
make eval EVAL_ARGS='--encoder local --ranker keyword --ranker hybrid --ranker cross_encoder --output .state/cross-encoder'
```

The cross-encoder executes over the first 20 hybrid candidates. The rest keep their relative order. Exact model and benchmark revisions are in the code and output files. Evaluate quality and p95 on the same judged held-out pool. Require gains over hybrid, no regression on mandatory eligibility cases, and a serving latency acceptable on the target host before promotion.

## Feedback

The four authored synthetic cases compare explicit preferences with the same preferences plus a confirmed “too senior” reason. Both variants exclude the same hidden posting. The flag improved three cases and regressed on the query that asked for reliability work at a greater level of responsibility. Mean nDCG@5 went from about 0.743 to 0.864. The sample is too small for promotion, and the contradictory intent exposes a failure mode for carrying prior reasons forward. [Feedback results](../evals/reports/feedback-synthetic.md)

```bash
PYTHONPATH=backend:. uv run --frozen python -m evals.feedback_experiment --database sqlite
```

## Synthetic scale

The 10k and 100k local exact baseline uses 384-dimensional normalized Gaussian vectors and 20 serial queries per filter selectivity, with one OpenBLAS thread. The measured NumPy curves describe the exact-search computational baseline. PostgreSQL client overhead, index build time, index size, approximate recall and underfill remain unmeasured. [Scale report](../evals/reports/scale-numpy.md)

```bash
uv pip install -r backend/requirements-benchmark.txt
OPENBLAS_NUM_THREADS=1 make benchmark BENCHMARK_ARGS='--engine numpy'
make benchmark BENCHMARK_ARGS='--engine pgvector --sizes 10000 100000 --queries 20'
```

The pgvector runner uses 100%, 10% and 1% filter selectivity. It checks plans, then compares exact results with HNSW ef_search values 40, 100 and 200 and a strict iterative scan. It records recall@10, p95, underfilled query count, index bytes and build time. Compare underfilled configurations with higher scan effort and the exact pass over the same filtered pool. [pgvector filtering guidance](https://github.com/pgvector/pgvector#filtering)

## v2 experiment decision criteria

Evaluate cross-encoder and feedback candidates against the same corpus, eligible jobs, local encoder, and held-out queries. Promotion requires improved human-judged nDCG@5, no mandatory-case regressions, and p95 within the serving host's agreed latency budget. A synthetic gain is recorded as an experiment. Human approval of promotion criteria and serving latency budget is PENDING.

The PostgreSQL run with the pinned real encoder and independently loaded cross-encoder measured synthetic held-out nDCG@5 of 0.973 for hybrid and 0.981 after reranking. Observed p95 rose from 55.4 to 117.7 ms on this host. On remote-go-2, the reranker moved S13 (synthetic grade 2) behind S14 (grade 1). These measurements do not satisfy the human promotion criteria. The default remains keyword. [Measured report](../evals/reports/v2/offline.md) · [Per-query results](../evals/reports/v2/offline.json)

The repeated feedback experiment keeps diversification fixed across conditions. The four synthetic intents include a query for advanced work after a prior seniority objection. [PostgreSQL feedback measurements](../evals/reports/v2/feedback-synthetic.md)

The failure-injection suite removes one dependency at a time. A provider timeout leaves the last committed conversation recoverable and direct search available. Missing vectors route eligible queries to keyword ranking. A partial or timed-out source import preserves the previous snapshot and miss counters. Database unavailability produces a 503 readiness response while process liveness stays available. There is no read replica configured.

CI evaluates main and the candidate revision with the same SQLite fixture-vector suite and compares each held-out nDCG@5. NDCG_MARGIN defaults to 0.02 absolute. The full PostgreSQL tests remain a separate gate. Human-labeled quality, a hosted deployment, and production latency targets are PENDING.

The full PostgreSQL 16 / pgvector 0.8.1 benchmark ran at 10,000 and 100,000 synthetic rows, 384 dimensions, 20 probes per configuration and one serial client. The disposable database used memory-backed storage on this host. Treat index build and latency as environment-specific. Compare the 1% selectivity rows to see the effect of iterative scanning and exact search over the same eligible set. [Measured table](../evals/reports/v2/scale-pgvector.md) · [Plans and metadata](../evals/reports/v2/scale-pgvector.json)

The published rerun disables psycopg automatic prepared plans across planner settings and checks that each exact probe returns the full eligible top ten. At 100k rows and 1% selectivity, HNSW ef_search=40 underfilled all 20 probes (recall@10 0.040, p95 3.91 ms). Strict iterative scanning at ef_search=100 filled every probe but recovered only 0.100 of the exact top ten, at p95 41.48 ms. Exact p95 was 44.35 ms. Returning ten rows alone would have missed this quality loss.
