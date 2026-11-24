# Live supply experiment decisions

- 2026-11-24. Baseline from main at `9046c06e1d2e1312075af7f69e87abd7e5e9aa67` in the isolated `feature/live-supply-v3` worktree.
- 2026-11-24. Codex froze the ten typed searches in `launch-searches.json` before live collection. The SHA-256 below identifies the exact input. Any later change requires a dated entry and an explanation.
- 2026-11-24. Keep the existing 48-hour fixture cutoff. Use 72 hours for the first live measurement and warn when a board has gone over 30 hours without a published snapshot. Both are starting values.
- PENDING. Name a source terms reviewer and approve a board before the first feed request. Network opt-in and a zero-dollar ceiling are required for the smoke test.
- PENDING. Go/no-go decision after an approved live import and human factual audits.

## Source approval

Target 20–30 employer candidates discovered via official career pages. Enter each candidate as pending. Record the board token linked by the employer and the official career URL. Use a stable employer ID across boards and CSVs. The reviewer records a date and authorized uses, including collection and public display for the public corpus. An approved CSV also needs a named collection and authorization from its provider. Record an operator reason when disabling a source.

## Frozen classifier protocol

1. Require an engineering discipline in the title, structured department or explicitly described work. Record unknown separately. Exclude non-engineering and roles that only mention engineers as collaborators.
2. Resolve structured locations before reading prose for explicit workplace statements. Map BLR and Bangalore to Bengaluru, Gurgaon to Gurugram, and Delhi/NCR variants to their named city or metro. Recognize Hyderabad, Pune, Chennai, Mumbai, Kolkata and Ahmedabad as well as explicit India. Keep each office city, work mode and supporting span. Accept remote inside India and explicit worldwide remote unless India is excluded. APAC or Asia remote needs India named. Remote without geography stays unknown. Resolve conflicting geographic claims conservatively and record the conflicting evidence.
3. Assign internship for an explicit title or structured employment type. Match words, including intern and internship. Trainee or apprentice needs evidence of an internship or apprenticeship programme. Assign graduate for explicit new-grad, fresher, graduate intake or campus hiring language when it applies to the role. Negation, a generic junior title, or a graduation-year restriction on an internship gives no graduate label. Allow both where the employer supports both. Capture the exact normalized quote and its start and end offsets for accepted labels.
4. For each employer, count fetched, engineering, India-eligible, each role label and distinct role keys. Report unknown geography and unclassified roles. Match employer and requisition ID when available, otherwise use employer, normalized title and description hash. Exclude disabled, closed, stale and link-suppressed postings from coverage. Remove known tracking parameters from canonical application URLs without stripping requisition identifiers. Use the real keyword search path and count distinct role keys and employers for each frozen query.
5. Randomly sample 100 predicted India-eligible and 100 predicted excluded listings for human review. Sample 200 for role classification, stratified by employer and predicted label, including negatives. Record sample sizes, population sizes, weights, denominators and uncertainty. Target 95% precision for each role label and India eligibility. Publish recall and location misses. Undersized samples stay pending. Use fresh blinded samples after tuning. Use human labels for factual audits and follow the separate project protocol for relevance judgments.

## Supply and launch decisions

- Green requires at least 150 internships and 75 graduate roles, from at least eight and five contributing employers respectively. Red applies below 100 internships or below 25 graduate roles. Other results are amber. Amber permits ingestion hardening and an invite-only beta. Red returns to source discovery and authorized CSVs before remeasurement.
- Each passing live launch day requires 100 internships and 50 graduate roles after capping each employer at 25 internships and 12 graduate roles, at least eight and five contributing employers respectively, and three distinct roles from at least two employers on nine frozen searches. Every open quarantine must be acknowledged. Check one rotated application link per nonempty query. Three consecutive passing UTC days open the campus pilot. Seven consecutive passing UTC days qualify public launch.
- Give every report one of `measured-offline-fixture`, `measured-live`, `synthetic-scale` or `not-run`. Keep the underlying repository provenance and identify any human judgments.

## Frozen search hash

08c769466e7cd421f9aea563c0f5fbc9ddddf1dbcd87cab141ef128f18d7f3b9  evals/live_supply/launch-searches.json
