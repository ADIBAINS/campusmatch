# Feedback reranking · synthetic judgments

Both variants exclude the same hidden posting. Only the reason-based variant uses the user-confirmed reason.

| Case | Explicit nDCG@5 | With reason | Delta |
|---|---:|---:|---:|
| mentored-api | 0.587 | 1.000 | +0.413 |
| first-go-internship | 1.000 | 1.000 | +0.000 |
| junior-remote-api | 0.689 | 0.797 | +0.108 |
| advanced-task-preference | 1.000 | 0.530 | -0.470 |

Mean nDCG@5 0.819 with explicit preferences and 0.832 with the reason flag.
Observed p95 35.654 ms and 22.304 ms, respectively.
Pooled recall@10 1.000 and 1.000, respectively.
A prior seniority objection can conflict with the next query’s intent. The advanced-task case preserves that regression for review.
Serving default stays keyword and the reason flag stays off. This experiment uses fixture vectors, authored synthetic relevance and no participant judgments.
