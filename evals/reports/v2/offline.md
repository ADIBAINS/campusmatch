# CampusMatch evaluation · offline-fixture-and-synthetic

Run 51c5b72e-6c25-4183-9b10-ed944039e7d3 · 2026-11-23T20:42:37.693393+00:00 · postgresql.
Corpus campusmatch-v2-p1 · SHA-256 eb8fbfa085c65c509e04a8db6930fb67d9297da6ceaedd20dfcb1862efe7d393 · seed 12345.
Commit 699d6b8688dce858872ea7ef20789b5c7e77bf75 · source SHA-256 3bbdfc9f2490e6b9fc23d7346be7b7b63e19d10eb30caf01ab9bf0341c7c50f9.
Prompt SHA-256 4b983c10d011c0d335342b1626e6af8837cb4e426a9fff4a92641e452bd53ad4 · model sentence-transformers/all-MiniLM-L6-v2@c9745ed1d9f207416be6d2e6f8de32d1f16199bf.

## Authored conversation expectations

20 scenarios, 38 turns, 151 assertions and 0 failures.
Normalized patch metrics score field, operation and value together.

| Field | Precision | Recall | F1 | False positives | False negatives |
|---|---:|---:|---:|---:|---:|---:|---:|
| explicit_eligibility | 1.000 | 1.000 | 1.000 | 0 | 0 |
| graduation_year | 1.000 | 1.000 | 1.000 | 0 | 0 |
| locations | 1.000 | 1.000 | 1.000 | 0 | 0 |
| minimum_pay | 1.000 | 1.000 | 1.000 | 0 | 0 |
| pay_policy | 1.000 | 1.000 | 1.000 | 0 | 0 |
| preferred_skills | 1.000 | 1.000 | 1.000 | 0 | 0 |
| required_skills | 1.000 | 1.000 | 1.000 | 0 | 0 |
| role | 1.000 | 1.000 | 1.000 | 0 | 0 |

Automated span checks found 254 supported occurrences, 0 missing or invalid spans, 16 explicitly unknown fields and 0 invented IDs.
Human grounding review requires separate judgments.

## Held-out ranking

Provenance **authored synthetic relevance assumptions**. Query paraphrases stay in one split.
Recall@10 uses the judgment pool. Cases without graded relevant jobs are excluded from quality averages.

| Ranker | nDCG@5 | Recall@10 | MRR | nDCG 95% interval | Empty cases | Gains / losses / ties vs keyword | p95 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| keyword | 0.706 | 0.716 | 0.727 | [0.5692599551948104, 0.8502524180411969] | 4/4 | 0 / 0 / 22 | 26.384 |
| hybrid | 0.973 | 1.000 | 0.977 | [0.9387264659142925, 0.9990764032162535] | 4/4 | 8 / 0 / 14 | 55.44 |
| cross_encoder | 0.981 | 1.000 | 0.977 | [0.9470042641619989, 1.0] | 4/4 | 8 / 0 / 14 | 117.704 |

Encoder provenance **real-local**. Serving default **keyword**.
The JSON report includes results, branch ranks, configuration and timing per query.


## Efficiency

Hardware AMD EPYC 9V74 80-Core Processor. In-process ASGI transport, concurrency 1.
Direct search (35 requests), p50 31.958 ms and p95 56.188 ms.
Chat (38 turns), p50 34.285 ms and p95 72.085 ms.
Fixture latency corpus 9 jobs. Ranking corpus 24 jobs. Fixture chat uses zero paid tokens.

Failure count 0. See the JSON for failed cases.
