# CampusMatch synthetic scale benchmark · pgvector

Unit-normalized Gaussian vectors and a synthetic geography bucket. Each query uses cosine top 10 over the selected subset.
Defaults use seed 12345, 384 dimensions and one serial client.

Database timings include client execution and fetching. PostgreSQL 16.12, pgvector 0.8.1, NumPy 2.5.2, Intel Core i5-12450HX, 12 logical CPUs visible, one serial client and 20 queries per configuration. JIT and server-prepared statement reuse were disabled per comparison.

| Postings | Method | Selectivity | Hits short | Recall@10 | p95 ms | Build ms | Index bytes |
|---:|---|---:|---:|---:|---:|---:|---:|
| 10000 | pgvector-exact | 100% | 0 | 1.000 | 6.627 | — | — |
| 10000 | pgvector-hnsw ef=40 off | 100% | 0 | 0.335 | 3.433 | 4876.519 | 20488192 |
| 10000 | pgvector-hnsw ef=100 off | 100% | 0 | 0.510 | 5.887 | 4876.519 | 20488192 |
| 10000 | pgvector-hnsw ef=200 off | 100% | 0 | 0.770 | 9.25 | 4876.519 | 20488192 |
| 10000 | pgvector-hnsw ef=100 strict_order | 100% | 0 | 0.510 | 7.367 | 4876.519 | 20488192 |
| 10000 | pgvector-exact | 10% | 0 | 1.000 | 5.366 | — | — |
| 10000 | pgvector-hnsw ef=40 off | 10% | 20 | 0.315 | 3.67 | 4876.519 | 20488192 |
| 10000 | pgvector-hnsw ef=100 off | 10% | 6 | 0.550 | 8.146 | 4876.519 | 20488192 |
| 10000 | pgvector-hnsw ef=200 off | 10% | 0 | 0.780 | 9.013 | 4876.519 | 20488192 |
| 10000 | pgvector-hnsw ef=100 strict_order | 10% | 0 | 0.550 | 9.045 | 4876.519 | 20488192 |
| 10000 | pgvector-exact | 1% | 0 | 1.000 | 5.495 | — | — |
| 10000 | pgvector-hnsw ef=40 off | 1% | 20 | 0.035 | 3.859 | 4876.519 | 20488192 |
| 10000 | pgvector-hnsw ef=100 off | 1% | 20 | 0.100 | 5.962 | 4876.519 | 20488192 |
| 10000 | pgvector-hnsw ef=200 off | 1% | 20 | 0.200 | 9.527 | 4876.519 | 20488192 |
| 10000 | pgvector-hnsw ef=100 strict_order | 1% | 0 | 0.790 | 25.677 | 4876.519 | 20488192 |
| 100000 | pgvector-exact | 100% | 0 | 1.000 | 46.959 | — | — |
| 100000 | pgvector-hnsw ef=40 off | 100% | 0 | 0.080 | 11.774 | 70302.901 | 204808192 |
| 100000 | pgvector-hnsw ef=100 off | 100% | 0 | 0.165 | 8.688 | 70302.901 | 204808192 |
| 100000 | pgvector-hnsw ef=200 off | 100% | 0 | 0.260 | 12.786 | 70302.901 | 204808192 |
| 100000 | pgvector-hnsw ef=100 strict_order | 100% | 0 | 0.165 | 8.354 | 70302.901 | 204808192 |
| 100000 | pgvector-exact | 10% | 0 | 1.000 | 36.804 | — | — |
| 100000 | pgvector-hnsw ef=40 off | 10% | 20 | 0.040 | 4.906 | 70302.901 | 204808192 |
| 100000 | pgvector-hnsw ef=100 off | 10% | 13 | 0.080 | 8.253 | 70302.901 | 204808192 |
| 100000 | pgvector-hnsw ef=200 off | 10% | 0 | 0.190 | 15.584 | 70302.901 | 204808192 |
| 100000 | pgvector-hnsw ef=100 strict_order | 10% | 0 | 0.080 | 28.164 | 70302.901 | 204808192 |
| 100000 | pgvector-exact | 1% | 0 | 1.000 | 41.574 | — | — |
| 100000 | pgvector-hnsw ef=40 off | 1% | 20 | 0.025 | 4.392 | 70302.901 | 204808192 |
| 100000 | pgvector-hnsw ef=100 off | 1% | 20 | 0.060 | 8.588 | 70302.901 | 204808192 |
| 100000 | pgvector-hnsw ef=200 off | 1% | 20 | 0.120 | 14.038 | 70302.901 | 204808192 |
| 100000 | pgvector-hnsw ef=100 strict_order | 1% | 0 | 0.090 | 47.752 | 70302.901 | 204808192 |

Use the exact measurements at the same selectivity as the baseline when approximate search underfills the result set.
The serving ranker uses exact vector search. These measurements use synthetic vectors and filter buckets.
