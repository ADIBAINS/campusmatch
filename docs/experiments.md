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

The 10k and 100k local exact baseline uses 384-dimensional normalized Gaussian vectors and 20 serial queries per filter selectivity, with one OpenBLAS thread. The measured NumPy curves describe the exact-search computational baseline. The P5 PostgreSQL run below measures index build cost, approximate recall and underfill separately. [Scale report](../evals/reports/scale-numpy.md)

```bash
uv pip install -r backend/requirements-benchmark.txt
OPENBLAS_NUM_THREADS=1 make benchmark BENCHMARK_ARGS='--engine numpy'
make benchmark BENCHMARK_ARGS='--engine pgvector --sizes 10000 100000 --queries 20'
```

The pgvector runner uses 100%, 10% and 1% filter selectivity. It checks plans, then compares exact results with HNSW ef_search values 40, 100 and 200 and a strict iterative scan. It records recall@10, p95, underfilled query count, index bytes and build time. Compare underfilled configurations with higher scan effort and the exact pass over the same filtered pool. [pgvector filtering guidance](https://github.com/pgvector/pgvector#filtering)

## P5 promotion criteria

Approved before the P5 reranker measurements. A candidate must improve held-out nDCG@5 by at least 0.02, preserve pooled Recall@10, pass every mandatory eligibility case, and keep p95 latency within 1.5 times its baseline. Cross-encoder reranking uses hybrid as its baseline. Feedback reranking uses the same explicit preferences with the reason flag disabled. Ratings from the same human pool support quality conclusions. Synthetic cases can expose a failure without establishing live quality. The serving configuration changes only when the relevant measurements meet every criterion.

## P5 observed results

### Human-judged cross-encoder

On the frozen P2 live corpus, hybrid scored 0.755 nDCG@5 and 0.871 pooled recall@10. Reranking its top 20 with the pinned local cross-encoder scored 0.662 and 0.676 on the same judgments. End-to-end retrieval p95 was 817 ms for hybrid and 1,926 ms for the cross-encoder on the shared local CPU with two inference threads. The reranker introduced no new eligible candidate IDs. Fourteen cross-encoder top-ten entries across eight intents fell outside the original judgment pool. Their relevance is unknown.

On the fully judged analytics-in-Pune intent, the cross-encoder moved an HR internship ahead of a customer operations analyst internship that the human reviewer graded 2. nDCG@5 fell from 1.000 to 0.920. The measured latency and pooled quality failed the promotion criteria. Keyword remains the serving default. The [local cross-encoder report](../.state/p5-cross/cross-encoder.json) includes the per-intent results, pinned revisions and configuration.

### Feedback with synthetic judgments

The reason flag increased mean nDCG@5 from 0.819 to 0.832 with the same explicit preferences. Pooled recall@10 was 1.000 for both variants. The advanced-task intent lost 0.470 nDCG@5 because the retained prior objection lowered the position of a higher-responsibility match. The measured gain was below 0.02 and the experiment used synthetic judgments, so the reason flag remains off. [Feedback report](../evals/reports/p5/feedback-synthetic.md)

### Synthetic PostgreSQL scale

With 100,000 synthetic vectors and a 1% filter, exact search returned all ten results for each of 20 queries at 41.6 ms p95. HNSW with ef_search 40 underfilled all 20 queries and recalled 2.5% at 4.4 ms p95. Raising ef_search to 200 increased recall to 12% and still underfilled all 20. Strict iterative scan filled all 20 result sets at 47.8 ms p95, with 9% recall. The 100,000-row HNSW index occupied 204,808,192 bytes and took 70.3 seconds to build. The measured workload supports retaining exact search for this selective filter. [Full synthetic benchmark for both sizes](../evals/reports/p5/scale-pgvector.md)

### Fixture service efficiency

The PostgreSQL CI run used a single serial in-process client on an Intel Core i5-12450HX. Direct search over nine fixture postings measured 22.9 ms p50 and 38.1 ms p95 across 35 requests. The scripted chat measured 33.6 ms p50 and 92.7 ms p95 across 38 turns. The fixture run used zero paid tokens. These timings include application and database work through ASGI. [Local evaluation report](../.state/ci-eval/offline.md)
