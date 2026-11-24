# Release verification

The final acceptance gate starts with a disposable PostgreSQL database and a clean worktree. The shipped demo uses nine fictional postings, keyword retrieval and a scripted assistant. Each evidence source below describes a separate workload.

## Reproduce local acceptance

```bash
make gate-p6
```

Cache the pinned PostgreSQL image, locked Python and npm packages, and Playwright Chromium first. Set `CAMPUSMATCH_CHROMIUM` to use an installed Chromium executable. The gate checks the full deterministic suite, including failure injection, seed idempotence, fixture evaluation, the demo replay and browser smoke tests. The optional public source check needs an allowlisted board and the zero-spend networking settings described in the README.

## Verified outcomes

- **Fixture acceptance.** Fresh setup installed dependencies from cache. Both seeds left identical table counts with nine postings. The PostgreSQL gate passed 75 Python tests, Ruff, TypeScript, the fixture evaluation and all three Chromium tests. The separately rehearsed Compose onboarding reached readiness after migration and two seeds. [Acceptance log](../.state/p6-gate/acceptance.log)
- **Local HTTPS rehearsal.** The release issued a Secure and HttpOnly session cookie, rejected a cross-origin write, returned the expected direct search result and restored nine fixture postings and 27 evidence spans. [Runbook](RUNBOOK.md)
- **Live ingestion and encoder.** The independent Enterpret sync returned 14 live postings, including two open internships. The pinned local encoder also completed an independent offline ranking run with authored synthetic judgments. [Source report](../.state/p6-gate/live-source-enterpret.json) and [encoder report](../.state/p6-local-encoder/offline.md)
- **Human relevance.** The frozen P2 live comparison used 120 human grades across 10 held-out intents. Hybrid had the highest pooled recall@10, at 0.871. [Human-judged comparison](../.state/p2-human/p2.md)
- **Human verification calibration.** At threshold 50 the score flagged zero of the 101 valid human-labeled live postings. All 101 were graded legitimate. This sample leaves precision and recall undefined. [Verification report](../.state/p4-gate/verification.json)
- **Synthetic scale and ranking experiments.** The pgvector benchmark ran on 10,000 and 100,000 synthetic vectors. The pinned cross-encoder used the live human judgment pool. The separate feedback experiment used authored synthetic judgments. [Conditions and measured results](experiments.md)

## Open checks

- Collect observations from at least five campus students. The pilot gate reports `PENDING` until real submissions are available. [Pilot kit](pilot.md)
- Additional development judgments and independent human grounding judgments remain pending. The fixture suite already checks the canonical source spans and rejects invalid claim references. [Review instructions](pilot.md#relevance-and-grounding-review)
- A native live-provider smoke test needs a server-side key, model ID and positive spending ceiling. The native request envelope, refusal to execute a second tool, and timeout recovery were exercised with recorded or mocked responses. [Provider setup](../README.md#p3-chat-demo-and-daily-inbox)
- The CI workflow passed local verification. A hosted GitHub Actions run and public deployment are unverified. [Release runbook](RUNBOOK.md)
