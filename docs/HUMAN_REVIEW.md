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

Run `make explain` against a seeded PostgreSQL fixture database to generate `.state/query-plan.md`. It records `EXPLAIN (ANALYZE, BUFFERS)` together with the request criteria and fixture corpus size. GitHub CI generates the same diagnostic for each run and includes it in the verification artifact.

For a one-minute walkthrough, find the location lookup and follow it to the location filter. Point out estimated versus actual rows, then find planning time, execution time and shared buffer hits. Explain how the nine-row fixture helps check the query and why it takes a larger corpus to assess performance.

Interview questions

1. Which part of the plan applies the office and remote alternatives?
2. What do the shared buffer hits record?
3. How would you test whether the planner chooses a different access path on a larger corpus?

Human review pending.

### Hybrid retrieval | P2

The lexical and vector branches start with the same eligibility query. Each branch produces up to 50 candidates from current revisions. Reciprocal rank fusion adds `1 / (60 + rank)` for each branch in which a posting appears. Hybrid divides the fusion scores by the highest score in that query, then blends them with preferred-skill coverage. Each ordering has a stable posting-ID tie breaker. Search rechecks visibility and revision before rendering.

For a one-minute walkthrough, take a listing ranked first by keyword and third by cosine distance. Add the two reciprocal terms, divide by the maximum fusion score, then add the configured weight for its preferred skills. Follow a listing with a closed job or stale vector through the same query.

1. How do we keep the vector branch from admitting an ineligible job?
2. How can a listing that ranks in both branches gain an advantage?
3. What does search return when the encoder is unavailable?

Read `backend/campusmatch/search/service.py`, `backend/campusmatch/search/repository.py`, and `backend/tests/test_m3.py`. Human review pending.

### Retrieval evaluation | P2

The annotation export shuffles the union of the first ten results from keyword, vector and hybrid for each intent. The pool, posting revisions, model and search time identify the review run. Only completed pools contribute quality scores. nDCG@5 rewards high grades near the top, recall@10 measures retrieval against known relevant jobs in the pool, and MRR measures the reciprocal position of the first relevant job. The bootstrap samples whole intent groups so paraphrases stay together.

For a one-minute walkthrough, open one annotated query and its three ordered results. Calculate each metric, compare each nDCG@5 to keyword, then explain what happens to a query with no graded relevant job.

1. What can pooled recall miss?
2. Why does sampling individual paraphrases give misleading uncertainty intervals?
3. Which configuration and dataset fields are needed to reproduce a run?

Read `evals/ranking.py`, `evals/p2.py`, and `evals/gold/README.md`. Human review pending.

### Agent loop | P3

The provider sees a validated tool schema and the current conversation state. The server executes one requested tool against the session's own history and returns a typed result. Calls share a deadline, spending allocation and one repair. The database transaction commits the new state, displayed IDs and response after checking the previous version and request lease.

For a one-minute walkthrough, follow a search from the user message to the provider call, SQL search, typed tool result and atomic commit. Then follow an identical retry to the saved response.

1. When can an identical request replay a response?
2. Where is the database transaction during provider inference?
3. How does the server prevent an abandoned turn from committing after another request acquires its lease?

Read `backend/campusmatch/agent/openai.py`, `backend/campusmatch/agent/provider.py` and `backend/campusmatch/api/conversation.py`. Human review pending.

### Preference patches | P3

Each allowed operation and field has a Pydantic schema. Server-side merge preserves omitted fields, adds a distinct location or skill, replaces an explicit list, and clears the requested constraint. The combined criteria undergo validation before search. A contradiction or ambiguous pay unit produces a focused clarification and retains the current filters.

For a one-minute walkthrough, start with Delhi NCR, add India remote, then replace both with remote only. Point out the fields that survive unchanged and how a pay minimum needs both currency and period.

1. When does a location become an additional alternative?
2. What happens to explicit eligibility when there is no graduation year?
3. Why validate the merged criteria after validating each patch?

Read `backend/campusmatch/agent/contracts.py` and `backend/tests/test_m2.py`. Human review pending.

### Grounding validator | P3

The provider may cite exact evidence tuples consisting of job ID, revision, field and quote. The validator checks those tuples against the cards sent to the provider. It offers one repair for an invalid reply. The UI renders sensitive facts from current database fields. Tool calls are unavailable during the evidence response, and the server executes at most one tool.

For a one-minute walkthrough, follow a stored amount and a fabricated quote through validation. Explain how a new posting revision affects the evidence shown and where the response falls back to templates.

1. Why does a citation include the posting revision?
2. How is employer text kept from controlling tool execution?
3. What does the student see after an unsupported claim fails repair?

Read `backend/campusmatch/agent/contracts.py`, `backend/campusmatch/agent/service.py` and `backend/tests/test_p3.py`. Human review pending.

## Search recovery and paired ranking estimates

The shared eligibility conditions now have names that the diagnostics API can explain. It evaluates them for one posting under an owned conversation and attaches any relevant evidence from the posting's current revision. Suggestions copy the current criteria, modify one filter and count the resulting pool through the same SQL. A suggestion is returned only when it expands that pool. It changes the conversation only through a new user turn. The hybrid count is the eligible pool before ranking.

The ranking report pairs each variant's nDCG@5 with keyword on the same held-out intent and then resamples intent groups to compute an interval for the difference. Auto mode uses hybrid for live searches with local embeddings configured, keeping exact skill lookups and fixture searches lexical. Semantic retrieval retains the keyword fallback.

To demonstrate the behavior, reproduce the fixture's remote-only empty result and explain why one click can include B while preserving confirmed pay and the user's graduation year. Show both retrieval scores for the same held-out intent before explaining the paired bootstrap.

1. Why does the preview keep the existing graduation year when allowing an unspecified rule?
2. What can the explanation establish about eligibility that it cannot establish about ranking?
3. Why resample intent-level differences instead of subtracting two independent confidence intervals?

## Telegram identity and idempotency

**What it does.** A verified private Telegram sender resolves to a server-owned UUID in `channel_identities`. This UUID uses the same ownership rules and deletion cascade as a browser session. The Telegram adapter keeps its own conversation ID and version and never constructs a web session cookie. One transaction inserts an update and its queue task. Callback data names an expiring, owner-scoped record.

**Why this design.** The queue can finish a task after an API restart. The chat’s oldest unfinished task holds its place while a reply is rate-limited. If a worker restarts after the shared service commits a turn, `tg:<update_id>` replays the stored turn and its displayed order. Outbound delivery reserves each message before sending because Telegram does not supply a send idempotency key. Only a definite rejection such as a 429 allows a safe retry.

**One-minute explanation.** The webhook authenticates the request, rejects non-private updates and records the update ID once. A worker resolves the private chat to a CampusMatch owner, checks consent, and calls the same versioned turn service used by the web route. It reloads the version and retries once on a conflict. The bot renders a stored response and puts opaque, owner-checked tokens in its buttons. If a student deletes their account, the owner cascade removes their shared data, identity, updates, tokens and related queue tasks.

**Interview questions**

1. What happens if two workers claim updates from the same chat at the same time?
2. What prevents a retried webhook or an expired worker lease from calling the model again after a successful turn?
3. Why does the outbox reserve a message before calling Telegram, and when can an interrupted send leave a missing reply?

## Web accounts and Telegram linking

Browser credentials expire separately from the account’s data owner. Registration rotates the browser credential and preserves the guest data. Passwords are salted and hashed with scrypt. Login attempts have database-backed limits, and a password change revokes older browser credentials.

The web account issues a short-lived code. Telegram stores its hash in a queued update and requires an identity-bound confirmation in the private chat. On confirmation, one transaction consumes the code, copies the web profile and decisions, and moves web conversations under the existing Telegram owner. Retaining that owner preserves the current bot conversation and queued update references. The account’s browser credentials can immediately resolve the merged owner.

For a one-minute explanation, trace a saved job from the guest web session through registration, linking, and `/saved` in Telegram. Finish with how disconnecting keeps the combined library in the web account.

1. Why are browser credentials separate from the data owner?
2. How do expiry, chat confirmation, and the transaction protect the link?
3. Which job decision wins if the channels disagree when linking, and what happens after disconnecting?

## Early-career search and work location

Typed search adds two independent filters. Career stage selects internships, graduates, or roles with an early-career title or a stated minimum of at most three years. Work opportunity selects India office, India remote, worldwide remote, or international office roles with affirmative visa or relocation language. The default typed API keeps its internship behavior. The live web browse explicitly requests all early-career technical roles and leaves graduation year blank.

The importer stores exact evidence spans from each revision. The shared eligibility query matches those spans and normalized places before ranking. A structured remote region takes priority over remote language in the description. Some roles need human review because their employer uses a format the extractor does not recognize. The Japan programme links point to their operators and are separate from the listing corpus.

In one minute, explain how the importer derives each fact, how the revision binds the result to the evidence, and how the two filters narrow an already fresh, owner-visible corpus.

- How does selecting a graduation year differ from selecting a career stage?
- Why can a US-remote posting mention worldwide remote work without matching the worldwide filter?
- Why does an employer's general relocation policy need further verification before it becomes evidence for a particular listing?

### Source truth | Fix issue 1

- What it does: Stores raw feed fields and labeled board fields on each revision, keeps employer-authored description text as the quote-offset text, and stores CampusMatch's technical classification separately. Grounding accepts only exact employer quotes or exact board-field values.
- Why this design: Board fields and classifier outputs are useful for search, but neither should be disguised as an employer quote. Existing technical placement eligibility is preserved by moving its predicate to the revision classification.
- One-minute explanation: Follow a Lever posting from its raw source fields to a revision. The employer's plain-text description contains quote offsets; workplace type and location are labeled board fields; role, seniority and technical status are separate CampusMatch classifications. The grounding validator checks the source kind as well as the field and value.
- Three questions an interviewer might ask:
  1. Why are old evidence rows labeled legacy-unknown instead of trusted after migration?
  2. How does a structured remote location keep matching without becoming a quote?
  3. What prevents a CampusMatch classification from grounding an employer claim?
- Files to read: `backend/campusmatch/ingest/lever.py`, `backend/campusmatch/ingest/greenhouse.py`, `backend/campusmatch/search/repository.py`, `backend/campusmatch/agent/contracts.py`
- Reviewed by human: [ ] yes, date:

### Job detail and source dates | Fix issue 2

- What it does: Stores the source-provided creation time on each revision, serves the employer-authored plain-text description only from the job detail endpoint, and returns labeled board fields plus first-seen and last-checked timestamps.
- Why this design: Search cards stay compact, old revisions without retained source fields are not mislabeled as verbatim employer descriptions, and a neutral configurable age notice uses only a source-supplied creation time.
- One-minute explanation: The importer keeps the raw feed fields per revision and parses its creation timestamp only when it has an explicit timezone or epoch value. The detail serializer returns the normalized plain-text description, structured board fields, and three distinct dates; unparsed requirement statements remain visible with a notice instead of being called eligible.
- Three questions an interviewer might ask:
  1. Why is the full description omitted from search cards and historical revisions without raw source fields?
  2. How do you distinguish a source creation date from CampusMatch's first-seen and last-checked dates?
  3. Why is an unparsed graduation or degree statement shown instead of discarded or treated as a hard rule?
- Files to read: `backend/campusmatch/ingest/greenhouse.py`, `backend/campusmatch/ingest/lever.py`, `backend/campusmatch/search/repository.py`, `backend/migrations/versions/0008_source_created_at.py`, `web/app/components.tsx`
- Reviewed by human: [ ] yes, date:

### Versioned normalization and worker health | Fix issue 8

- What it does: Records the normalizer version with each job revision, re-parses only saved employer source fields, bypasses the daily sync skip when current revisions are stale, and publishes API, web, and worker build/parser diagnostics.
- Why this design: Parser upgrades need explicit, reviewable data changes without treating a reparse as a new employer observation. A dry-run report shows parsed before/after fields; apply creates a version-bound revision while preserving first-seen, last-seen, and closure state.
- One-minute explanation: Each revision's content hash includes the parser version. The operator command normalizes stored board data without network access and defaults to dry-run. During apply it locks each job and checks its revision again, preventing a concurrent sync from being overwritten; the worker heartbeat and readiness response expose deployment and parser mismatches without credentials.
- Three questions an interviewer might ask:
  1. Why does the parser version participate in the revision hash?
  2. How does reparse avoid changing observation timestamps or closing a posting?
  3. What conditions make the nightly worker bypass its daily sync skip?
- Files to read: `backend/campusmatch/ingest/version.py`, `backend/campusmatch/ingest/reparse.py`, `backend/campusmatch/ingest/store.py`, `backend/campusmatch/ingest/worker.py`, `backend/campusmatch/api/main.py`, `web/app/components.tsx`
- Reviewed by human: [ ] yes, date:

## Account identity and email credentials | SaaS

- What it does: Migration 0006 introduces an opaque stable account owner ID while preserving existing username accounts, browser sessions, Telegram identities and link codes. Email addresses are optional and become sign-in identifiers only after verification; one-time verification and reset tokens are stored as hashes.
- Why this design: Stable ownership lets users add email without changing IDs already referenced by searches, saved roles or Telegram. A username migration would force unrelated data rewrites and risk breaking active sessions.
- One-minute explanation: `account_id` is the permanent owner key. A legacy username is a nullable alias, not the owner identity. Registration moves a guest's owned data to the new account ID in the existing account flow, while tokens are random, hashed, expiring and consumed once.
- Three questions an interviewer might ask:
  1. Why is the account owner ID separate from the username and email?
  2. How does the migration preserve Telegram-linked data and browser sessions?
  3. What prevents a verification or reset token from being replayed?
- Files to read: `backend/migrations/versions/0006_email_accounts.py`, `backend/campusmatch/api/credentials.py`, `backend/campusmatch/api/account_routes.py`.
- Reviewed by human: [ ] yes, date:
