# Feedback reranking · synthetic judgments

Both variants exclude the same hidden posting. Only the reason-based variant uses the user-confirmed reason.

| Case | Explicit nDCG@5 | With reason | Delta |
|---|---:|---:|---:|
| mentored-api | 0.659 | 1.000 | +0.341 |
| first-go-internship | 0.964 | 1.000 | +0.036 |
| junior-remote-api | 0.689 | 0.797 | +0.108 |
| advanced-task-preference | 0.964 | 0.659 | -0.305 |

Mean nDCG@5 0.819 with explicit preferences and 0.864 with the reason flag.
Observed p95 45.662 ms and 25.89 ms, respectively.
A prior seniority objection can conflict with the next query’s intent. The advanced-task case preserves that regression for review.
Serving default stays keyword and the reason flag stays off. This experiment uses fixture vectors, authored synthetic relevance and no participant judgments.
