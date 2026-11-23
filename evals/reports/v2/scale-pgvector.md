# CampusMatch synthetic scale benchmark · pgvector

Unit-normalized Gaussian vectors and a synthetic geography bucket. Each query uses cosine top 10 over the selected subset.
Defaults use seed 12345, 384 dimensions and one serial client.

Database timings include client execution and fetching.

| Postings | Method | Selectivity | Hits short | Recall@10 | p95 ms | Build ms | Index bytes |
|---:|---|---:|---:|---:|---:|---:|---:|
| 10000 | pgvector-exact | 100% | 0 | 1.000 | 5.373 | — | — |
| 10000 | pgvector-hnsw ef=40 off | 100% | 0 | 0.310 | 2.476 | 3763.876 | 20488192 |
| 10000 | pgvector-hnsw ef=100 off | 100% | 0 | 0.535 | 7.894 | 3763.876 | 20488192 |
| 10000 | pgvector-hnsw ef=200 off | 100% | 0 | 0.760 | 7.766 | 3763.876 | 20488192 |
| 10000 | pgvector-hnsw ef=100 strict_order | 100% | 0 | 0.535 | 4.143 | 3763.876 | 20488192 |
| 10000 | pgvector-exact | 10% | 0 | 1.000 | 4.431 | — | — |
| 10000 | pgvector-hnsw ef=40 off | 10% | 20 | 0.265 | 2.49 | 3763.876 | 20488192 |
| 10000 | pgvector-hnsw ef=100 off | 10% | 8 | 0.495 | 4.281 | 3763.876 | 20488192 |
| 10000 | pgvector-hnsw ef=200 off | 10% | 0 | 0.695 | 7.07 | 3763.876 | 20488192 |
| 10000 | pgvector-hnsw ef=100 strict_order | 10% | 0 | 0.495 | 7.195 | 3763.876 | 20488192 |
| 10000 | pgvector-exact | 1% | 0 | 1.000 | 5.576 | — | — |
| 10000 | pgvector-hnsw ef=40 off | 1% | 20 | 0.035 | 2.547 | 3763.876 | 20488192 |
| 10000 | pgvector-hnsw ef=100 off | 1% | 20 | 0.070 | 4.22 | 3763.876 | 20488192 |
| 10000 | pgvector-hnsw ef=200 off | 1% | 20 | 0.190 | 6.834 | 3763.876 | 20488192 |
| 10000 | pgvector-hnsw ef=100 strict_order | 1% | 0 | 0.755 | 21.305 | 3763.876 | 20488192 |
| 100000 | pgvector-exact | 100% | 0 | 1.000 | 53.052 | — | — |
| 100000 | pgvector-hnsw ef=40 off | 100% | 0 | 0.075 | 3.834 | 79108.49 | 204808192 |
| 100000 | pgvector-hnsw ef=100 off | 100% | 0 | 0.105 | 7.156 | 79108.49 | 204808192 |
| 100000 | pgvector-hnsw ef=200 off | 100% | 0 | 0.220 | 12.882 | 79108.49 | 204808192 |
| 100000 | pgvector-hnsw ef=100 strict_order | 100% | 0 | 0.105 | 7.063 | 79108.49 | 204808192 |
| 100000 | pgvector-exact | 10% | 0 | 1.000 | 37.078 | — | — |
| 100000 | pgvector-hnsw ef=40 off | 10% | 19 | 0.065 | 5.954 | 79108.49 | 204808192 |
| 100000 | pgvector-hnsw ef=100 off | 10% | 11 | 0.130 | 8.012 | 79108.49 | 204808192 |
| 100000 | pgvector-hnsw ef=200 off | 10% | 0 | 0.145 | 13.022 | 79108.49 | 204808192 |
| 100000 | pgvector-hnsw ef=100 strict_order | 10% | 0 | 0.130 | 23.489 | 79108.49 | 204808192 |
| 100000 | pgvector-exact | 1% | 0 | 1.000 | 44.348 | — | — |
| 100000 | pgvector-hnsw ef=40 off | 1% | 20 | 0.040 | 3.909 | 79108.49 | 204808192 |
| 100000 | pgvector-hnsw ef=100 off | 1% | 20 | 0.070 | 7.689 | 79108.49 | 204808192 |
| 100000 | pgvector-hnsw ef=200 off | 1% | 20 | 0.145 | 13.525 | 79108.49 | 204808192 |
| 100000 | pgvector-hnsw ef=100 strict_order | 1% | 0 | 0.100 | 41.476 | 79108.49 | 204808192 |

Use the exact measurements at the same selectivity as the baseline when approximate search underfills the result set.
Choose an index for a serving workload using its observed recall, latency and selectivity.
