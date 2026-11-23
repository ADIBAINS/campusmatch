# CampusMatch synthetic scale benchmark · pgvector

Unit-normalized Gaussian vectors and a synthetic geography bucket. Each query uses cosine top 10 over the selected subset.
Defaults use seed 12345, 384 dimensions and one serial client.

Database timings include client execution and fetching.

| Postings | Method | Selectivity | Hits short | Recall@10 | p95 ms | Build ms | Index bytes |
|---:|---|---:|---:|---:|---:|---:|---:|
| 10000 | pgvector-exact | 100% | 0 | 1.000 | 5.266 | — | — |
| 10000 | pgvector-hnsw ef=40 off | 100% | 0 | 1.000 | 8.699 | 3741.685 | 20488192 |
| 10000 | pgvector-hnsw ef=100 off | 100% | 0 | 1.000 | 5.542 | 3741.685 | 20488192 |
| 10000 | pgvector-hnsw ef=200 off | 100% | 0 | 1.000 | 9.422 | 3741.685 | 20488192 |
| 10000 | pgvector-hnsw ef=100 strict_order | 100% | 0 | 1.000 | 6.86 | 3741.685 | 20488192 |
| 10000 | pgvector-exact | 10% | 0 | 1.000 | 6.387 | — | — |
| 10000 | pgvector-hnsw ef=40 off | 10% | 0 | 1.000 | 4.007 | 3741.685 | 20488192 |
| 10000 | pgvector-hnsw ef=100 off | 10% | 0 | 1.000 | 4.372 | 3741.685 | 20488192 |
| 10000 | pgvector-hnsw ef=200 off | 10% | 0 | 1.000 | 4.711 | 3741.685 | 20488192 |
| 10000 | pgvector-hnsw ef=100 strict_order | 10% | 0 | 1.000 | 5.12 | 3741.685 | 20488192 |
| 10000 | pgvector-exact | 1% | 0 | 1.000 | 4.132 | — | — |
| 10000 | pgvector-hnsw ef=40 off | 1% | 0 | 1.000 | 4.3 | 3741.685 | 20488192 |
| 10000 | pgvector-hnsw ef=100 off | 1% | 0 | 1.000 | 4.624 | 3741.685 | 20488192 |
| 10000 | pgvector-hnsw ef=200 off | 1% | 0 | 1.000 | 4.347 | 3741.685 | 20488192 |
| 10000 | pgvector-hnsw ef=100 strict_order | 1% | 0 | 1.000 | 4.218 | 3741.685 | 20488192 |
| 100000 | pgvector-exact | 100% | 0 | 1.000 | 49.882 | — | — |
| 100000 | pgvector-hnsw ef=40 off | 100% | 0 | 0.170 | 47.208 | 82460.932 | 204808192 |
| 100000 | pgvector-hnsw ef=100 off | 100% | 0 | 0.165 | 8.349 | 82460.932 | 204808192 |
| 100000 | pgvector-hnsw ef=200 off | 100% | 0 | 0.250 | 15.58 | 82460.932 | 204808192 |
| 100000 | pgvector-hnsw ef=100 strict_order | 100% | 0 | 0.165 | 8.618 | 82460.932 | 204808192 |
| 100000 | pgvector-exact | 10% | 0 | 1.000 | 5.848 | — | — |
| 100000 | pgvector-hnsw ef=40 off | 10% | 0 | 1.000 | 4.312 | 82460.932 | 204808192 |
| 100000 | pgvector-hnsw ef=100 off | 10% | 0 | 0.899 | 15.029 | 82460.932 | 204808192 |
| 100000 | pgvector-hnsw ef=200 off | 10% | 0 | 0.758 | 14.475 | 82460.932 | 204808192 |
| 100000 | pgvector-hnsw ef=100 strict_order | 10% | 0 | 0.899 | 23.561 | 82460.932 | 204808192 |
| 100000 | pgvector-exact | 1% | 0 | 1.000 | 5.77 | — | — |
| 100000 | pgvector-hnsw ef=40 off | 1% | 1 | 0.857 | 32.858 | 82460.932 | 204808192 |
| 100000 | pgvector-hnsw ef=100 off | 1% | 1 | 0.786 | 9.604 | 82460.932 | 204808192 |
| 100000 | pgvector-hnsw ef=200 off | 1% | 1 | 0.886 | 14.884 | 82460.932 | 204808192 |
| 100000 | pgvector-hnsw ef=100 strict_order | 1% | 0 | 0.857 | 48.584 | 82460.932 | 204808192 |

Use the exact measurements at the same selectivity as the baseline when approximate search underfills the result set.
Keep exact search as the serving default until approximate recall and latency are measured on PostgreSQL.
