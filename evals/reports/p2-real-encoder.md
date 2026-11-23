# CampusMatch evaluation · offline-fixture-and-synthetic

Run 321a8392-e1c1-4231-91f6-6acb00510cd9 · 2026-11-23T20:36:12.539556+00:00 · postgresql.
Corpus campusmatch-v2-p1 · SHA-256 eb8fbfa085c65c509e04a8db6930fb67d9297da6ceaedd20dfcb1862efe7d393 · seed 12345.
Commit 05456ed0b093bcb39b687e3d3e5132e7b3351a62 · source SHA-256 829a5769d1ba567bbceb8ae5e0f643ebc6dbcc1ad63313782df1a5865009451c.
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
| keyword | 0.706 | 0.716 | 0.727 | [0.5692599551948104, 0.8502524180411969] | 4/4 | 0 / 0 / 22 | 13.636 |
| vector | 0.972 | 1.000 | 0.977 | [0.9385844810554559, 0.9981528064325069] | 4/4 | 8 / 1 / 13 | 39.836 |
| hybrid | 0.973 | 1.000 | 0.977 | [0.9387264659142925, 0.9990764032162535] | 4/4 | 8 / 0 / 14 | 40.404 |
| personalized | 0.973 | 1.000 | 0.977 | [0.9387264659142925, 0.9990764032162535] | 4/4 | 8 / 0 / 14 | 50.802 |

Encoder provenance **real-local**. Serving default **keyword**.
The JSON report includes results, branch ranks, configuration and timing per query.


## Efficiency

Hardware AMD EPYC 9V74 80-Core Processor. In-process ASGI transport, concurrency 1.
Direct search (35 requests), p50 25.746 ms and p95 76.456 ms.
Chat (38 turns), p50 23.43 ms and p95 70.412 ms.
Fixture latency corpus 9 jobs. Ranking corpus 24 jobs. Fixture chat uses zero paid tokens.

Failure count 0. See the JSON for failed cases.
