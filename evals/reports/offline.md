# CampusMatch evaluation · offline-fixture-and-synthetic

Run 7bc3b097-adb3-4be1-a7ea-bafd062840ac · 2026-11-23T18:16:27.833891+00:00 · sqlite.
Corpus campusmatch-v1 · SHA-256 c164e75da56908ff1118937314813a0903351439c8d8b7172b01eea3dd896a36 · seed 12345.
Commit unavailable · source SHA-256 24b294cdf12291c5b30c38abffaacdbc6b0d3dfef9047ecce0f254f538a02e34.
Prompt SHA-256 4b983c10d011c0d335342b1626e6af8837cb4e426a9fff4a92641e452bd53ad4 · model fixture-hash-v1.

## Authored conversation expectations

20 scenarios, 38 turns, 151 assertions and 0 failures.
Normalized patch metrics score field, operation and value together.

| Field | Precision | Recall | F1 | False positives | False negatives |
|---|---:|---:|---:|---:|---:|
| explicit_eligibility | 1.000 | 1.000 | 1.000 | 0 | 0 |
| graduation_year | 1.000 | 1.000 | 1.000 | 0 | 0 |
| locations | 1.000 | 1.000 | 1.000 | 0 | 0 |
| minimum_pay | 1.000 | 1.000 | 1.000 | 0 | 0 |
| pay_policy | 1.000 | 1.000 | 1.000 | 0 | 0 |
| preferred_skills | 1.000 | 1.000 | 1.000 | 0 | 0 |
| required_skills | 1.000 | 1.000 | 1.000 | 0 | 0 |
| role | 1.000 | 1.000 | 1.000 | 0 | 0 |

Automated span checks found 203 supported occurrences, 0 missing or invalid spans, 16 explicitly unknown fields and 0 invented IDs.
Human grounding review requires separate judgments.

## Held-out ranking

Provenance **authored synthetic relevance assumptions**. Query paraphrases stay in one split.
Recall@5 uses the judgment pool. Cases without graded relevant jobs are excluded from quality averages.

| Ranker | nDCG@5 | Recall@5 | Empty cases | Gains / losses / ties vs keyword | p95 (ms) |
|---|---:|---:|---:|---:|---:|
| keyword | 0.610 | 0.602 | 4/4 | 0 / 0 / 22 | 5.885 |
| vector | 0.981 | 1.000 | 4/4 | 9 / 0 / 13 | 3.816 |
| hybrid | 0.982 | 1.000 | 4/4 | 10 / 0 / 12 | 4.296 |
| personalized | 0.982 | 1.000 | 4/4 | 10 / 0 / 12 | 4.741 |

Encoder provenance **fixture-hash**. Serving default **keyword**.
The JSON report includes results, branch ranks, configuration and timing per query.

Hash vectors exercise ranking mechanics. Real-encoder quality remains unmeasured.

## Efficiency

Hardware 12th Gen Intel(R) Core(TM) i5-12450HX. In-process ASGI transport, concurrency 1.
Direct search (35 requests), p50 7.246 ms and p95 10.32 ms.
Chat (38 turns), p50 8.917 ms and p95 18.963 ms.
Fixture latency corpus 6 jobs. Ranking corpus 21 jobs. Fixture chat uses zero paid tokens.

Failure count 0. See the JSON for failed cases.
