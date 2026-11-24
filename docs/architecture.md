# Architecture and API

```mermaid
flowchart LR
    UI["Next.js search workspace"] -->|"Same-origin /v1 with signed cookie"| API["FastAPI"]
    API -->|"Reserve request lease"| DB[("PostgreSQL 16 + pgvector")]
    API -->|"Validated tool requests"| AGENT["Scripted or OpenAI agent"]
    AGENT -->|"Typed patch or owned reference"| API
    API -->|"Shared eligibility predicate"| SEARCH["Keyword, exact vector and fusion"]
    SEARCH --> DB
    API -->|"Version check and atomic commit"| DB
    GH["Allowlisted Greenhouse and Lever boards"] --> WORKER["Nightly importer and leased worker"]
    WORKER -->|"Immutable revisions, evidence and tasks"| DB
    WORKER -->|"Pinned encoder writes current-revision vectors"| DB
    EVAL["Isolated fixture and synthetic evaluation"] --> API
    EVAL --> SEARCH
```

The browser holds a conversation ID and a signed HttpOnly session cookie. The server validates the cookie against an expiring session, checks the request origin, charges writes to the session rate limit, and excludes hidden jobs in SQL. Session reset deletes owned records. Saving the filter form as a profile is a separate act of consent.

Each chat request reserves an ID and lease in a short database transaction. Inference and tool retrieval run outside that write transaction. The final write compares the conversation version and validates the lease, then commits state, ordered result IDs and response together. A repeated request ID with the same message and explicit criteria returns its committed response even when the caller supplies an old version. The previous-result position resolves against the stored ordering and is then read against the current employer revision.

The conversation grammar uses additive location alternatives for “also” and “too” and replaces them for “remote only.” Delhi NCR expands to **Delhi, New Delhi, Noida, Greater Noida, Gurugram, Ghaziabad and Faridabad**. Gurgaon is an alias for Gurugram. India-remote includes explicitly worldwide remote. An unspecified geography does not satisfy a country-specific filter. Graduation year excludes explicit conflicts. The explicit-eligibility filter requires affirmative evidence. Minimum pay needs a comparable currency and period, and the lower bound must meet the requested amount.

Search applies the same relational conditions before each ranking branch and rechecks status, revision and freshness before rendering. Keyword search uses weighted PostgreSQL full-text ranking and a role taxonomy. Optional exact cosine search uses only current-revision embeddings. It retrieves 50 candidates per branch, uses reciprocal rank fusion with k=60 and breaks ties by stable ID. Source offsets are Unicode character offsets into the canonical text, with an exclusive end.

Auto ranking selects hybrid when live mode has local embeddings configured. Standalone searches for supported exact skills keep the keyword path. When a search returns fewer than three cards, the server can count a small set of single-filter changes through the shared SQL. The client applies a change by submitting a new versioned turn.

Greenhouse and Lever imports verify an entire board snapshot before counting misses. Curated CSV imports preserve stable collection and posting identities. Edits create immutable revisions and enqueue embedding work in the same transaction. The worker commits leases before encoding and checks the lease token and current revision before storing vectors. Fixture and live rows have distinct source identities and data modes.

## API requests

```bash
base=http://localhost:3000/v1
curl -s -c campusmatch.cookies -H 'X-CampusMatch: 1' -X POST "$base/sessions"
curl -s -b campusmatch.cookies -H 'X-CampusMatch: 1' -X POST "$base/conversations"
```

Use the returned conversation ID for the turn. The example sends a stable client ID for retries.

```bash
curl -s -b campusmatch.cookies -H 'X-CampusMatch: 1' -H 'Content-Type: application/json' \
  -d '{"client_request_id":"interview-01","expected_version":0,"message":"I graduate in 2028. Find backend internships in Delhi NCR. I know Go and SQL."}' \
  "$base/conversations/YOUR_CONVERSATION_ID/turns"

curl -s -b campusmatch.cookies -H 'X-CampusMatch: 1' -H 'Content-Type: application/json' \
  -d '{"criteria":{"role":"backend","query":"backend","locations":[{"mode":"office","city":"Delhi NCR"}],"graduation_year":2028},"limit":10}' \
  "$base/search"

curl -s -b campusmatch.cookies "$base/jobs/A"
curl -s -b campusmatch.cookies -H 'X-CampusMatch: 1' -H 'Content-Type: application/json' \
  -X PUT -d '{"state":"saved"}' "$base/me/jobs/A/feedback"
```

`GET /v1/conversations/{id}` restores the owned state and transcript. `GET /v1/conversations/{id}/traces/{trace_id}` returns redacted tool metadata for the fixture demo. A 409 means the request ID conflicted or the version changed. A 409 with `Retry-After` means the matching ID is still in progress. A 503 marks a dependency failure. A successful empty search returns 200 and an empty card list.

Search and turn responses may include `suggestions` for an explicit filter change and its projected count. A hybrid preview counts eligible postings before ranking. Use `GET /v1/jobs/{job_id}/why-not?conversation_id=...` to inspect which hard constraints an earlier posting fails under the owner's current conversation. A passing eligibility check leaves ranking and result limits as separate factors.

## Implementation references

- Board endpoint and response shape. [Greenhouse Job Board API](https://docs.greenhouse.io/job-board.html#list-jobs)
- Native function call envelope, tool execution and return message. [OpenAI function calling](https://developers.openai.com/api/docs/guides/function-calling)
- Weighted text search and ranking. [PostgreSQL 16 text-search controls](https://www.postgresql.org/docs/16/textsearch-controls.html)
- Exact cosine search and HNSW filtering. [pgvector](https://github.com/pgvector/pgvector)
