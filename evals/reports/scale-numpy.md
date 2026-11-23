# CampusMatch synthetic scale benchmark · numpy

Unit-normalized Gaussian vectors and a synthetic geography bucket. Each query uses cosine top 10 over the selected subset.
Defaults use seed 12345, 384 dimensions and one serial client.

NumPy exact timings are a local reference. PostgreSQL and HNSW latency, recall and index costs require the PostgreSQL run.

| Postings | Method | Selectivity | Hits short | Recall@10 | p95 ms | Build ms | Index bytes |
|---:|---|---:|---:|---:|---:|---:|---:|
| 10000 | numpy-exact | 100% | 0 | 1.000 | 2.684 | — | — |
| 10000 | numpy-exact | 10% | 0 | 1.000 | 0.112 | — | — |
| 10000 | numpy-exact | 1% | 0 | 1.000 | 0.011 | — | — |
| 100000 | numpy-exact | 100% | 0 | 1.000 | 19.944 | — | — |
| 100000 | numpy-exact | 10% | 0 | 1.000 | 2.947 | — | — |
| 100000 | numpy-exact | 1% | 0 | 1.000 | 0.129 | — | — |

Use the exact measurements at the same selectivity as the baseline when approximate search underfills the result set.
Keep exact search as the serving default until approximate recall and latency are measured on PostgreSQL.
