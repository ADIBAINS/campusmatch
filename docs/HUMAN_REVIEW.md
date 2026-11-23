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

Read `backend/campusmatch/search/repository.py` and `backend/tests/test_p1.py`. Human review pending. The PostgreSQL query-plan review awaits a real gate run.

### PostgreSQL query plan | P1

The nine-row fixture plan records the bound search criteria, the eligibility predicates and the evidence that PostgreSQL used to order the survivors. Walk through the current revision join, filters and final sort in docs/query-plan.md. Why can scanning nine rows be cheaper than using an index? What do shared hits measure? Which estimate would you revisit with a larger corpus? PENDING human review.

### Retrieval and metrics | P2

Follow one query from the shared eligibility SQL through keyword and cosine top-50 lists. Each list contributes 1/(60 + rank) per candidate. Stable IDs break score ties. Explicit skill coverage can rerank survivors. The rendering query checks the current revision again. Why use ranks across unlike score scales? When can a vector be stale? How does the API behave if encoding fails?

For evaluation, walk one graded query through discounted gain, recall over the judged relevant pool and the reciprocal rank of the first relevant result. Aggregate held-out queries and resample whole paraphrase families for the nDCG interval. Why omit queries with no judged relevant result? How does pooling affect recall? Why sample families together? Read search/service.py and evals/ranking.py. PENDING human review.

### Agent loop, patch merge and grounding | P3

Trace a follow-up from the validated tool call to the cumulative criteria and an atomic versioned turn. The server supplies identity. Add unions alternatives, replace overwrites a field, and clear releases a constraint. Details resolve a displayed position within the owner's earlier turn. The provider can request one repair before the server renders the retrieved facts. Each claim must identify a current revision and quote. What happens if a retry arrives after commit? How does “remote too” differ from “remote only”? Which check rejects a real quote attributed to the wrong job? Review agent/contracts.py, agent/openai.py and api/conversation.py. PENDING human review.
