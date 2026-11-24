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

## P5 promotion criteria

Approved before the P5 reranker measurements. A candidate must improve held-out nDCG@5 by at least 0.02, preserve pooled Recall@10, pass every mandatory eligibility case, and keep p95 latency within 1.5 times its baseline. Cross-encoder reranking uses hybrid as its baseline. Feedback reranking uses the same explicit preferences with the reason flag disabled. Ratings from the same human pool support quality conclusions. Synthetic cases can expose a failure without establishing live quality. The serving configuration changes only when the relevant measurements meet every criterion.
