# Human review log

The agent appends one entry here after finishing each human-owned area (schema and eligibility SQL, retrieval and metrics, agent loop). The human reads the code and this entry, and signs off only when they can explain it without notes.

## Entry template

```
### <area> | <phase> | <commit>
- What it does:
- Why this design (and one alternative rejected):
- One-minute explanation:
- Three questions an interviewer might ask:
  1.
  2.
  3.
- Files to read: <paths>
- Reviewed by human: [ ] yes, date:
```

## Entries

### Schema | P1 | workspace snapshot

The source and external ID identify a posting across imports. The job row tracks its current revision, active flag and observation times. A revision stores canonical employer text, while each evidence row identifies the revision and character offsets of a quote. This lets a new observation refresh a posting without duplicating text. A content edit creates a revision and preserves the old evidence.

For a one-minute walkthrough, trace A through two seeds, then through a text edit. Point to the stable job identity, unchanged revision on the second seed, and revision-specific quotes after the edit.

Interview questions

1. Why can two boards safely use the same external ID?
2. Which timestamp changes when a board reports the same text again?
3. How would you resolve a quote after the employer edits the text?

Read `backend/migrations/schema_v1.py` and `backend/campusmatch/ingest/store.py`. Human review pending.

### Eligibility query | P1 | workspace snapshot

Every ranking branch starts from the current revision of an active, fresh internship in an enabled source. Location alternatives are joined by OR. Pay, graduation, required skills and owner exclusions narrow that set. A stated graduation year accepts an unknown rule unless the student asks for explicit eligibility. The amount filter compares currency and period before testing the lower bound.

For a one-minute walkthrough, start with A, D and E for the 2028 office search. Adding India remote and confirmed pay admits B and removes D. B drops out when affirmative year evidence becomes mandatory. Show the isolated predicate tests and identify the single additional row returned by each ablation.

Interview questions

1. Which SQL condition distinguishes unknown graduation rules from explicit conflicts?
2. Why must feedback exclusions include the owner key?
3. How could a high cosine score expose a stale revision if the vector branch ignored the shared predicate?

Read `backend/campusmatch/search/repository.py` and `backend/tests/test_p1.py`. Human review pending.

### PostgreSQL query plan | P1 | tested commit `294d8e2`

The [saved plan](query-plan.md) records `EXPLAIN (ANALYZE, BUFFERS)` for a backend internship search with Delhi NCR office or India-compatible remote locations, confirmed pay and a 2028 graduation year. It includes the request criteria and the fixture corpus size so the result can be reproduced.

For a one-minute walkthrough, find the location lookup and follow it to the location filter. Point out estimated versus actual rows, then find planning time, execution time and shared buffer hits. Explain how the nine-row fixture helps check the query and why it takes a larger corpus to assess performance.

Interview questions

1. Which part of the plan applies the office and remote alternatives?
2. What do the shared buffer hits record?
3. How would you test whether the planner chooses a different access path on a larger corpus?

Human review pending.
