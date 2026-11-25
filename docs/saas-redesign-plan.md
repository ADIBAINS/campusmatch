# CampusMatch SaaS redesign — Stage 1

**Status:** audit and static mockups only. No product code, API, schema, or test files have changed. This planning branch is based on `origin/main` at `cb6f33b`.

## Reference and evidence

The Elip reference field still contains `[PASTE HERE]`; no link or screenshot was supplied. I have not guessed its visual style or borrowed from it. The design below follows the evidence-desk brief only.

The audit covered `AGENTS.md`, `docs/SPEC.md`, `README.md`, `DESIGN.md`, every source file and text license in `web/app/`, both files in `web/tests/`, and every Python file in `backend/campusmatch/api/`. I also checked the current schema, migration `0005`, fixture agent, relevant auth tests, static-export configuration, and the fixture listings used in the mockups.

The mockup uses only records A and B from `evals/fixtures/listings.json`, labeled as fictional fixture data. The quoted spans are copied verbatim from those records. The displayed source date is record A's fixture observation time (`2026-01-15`), not a live check.

## Current route and behavior map

| Current path | Current behavior | Planned path |
| --- | --- | --- |
| `/` | Search workspace; consumes `?new=1` and `?conversation=<id>` in the browser | Signed-out landing page; forward either query to `/search/`; signed-in users go to `/search/` |
| `/account/` | Sign-in, registration, saved/hidden library, recent searches, Telegram, preferences, password, deletion | `/signin/`, `/signup/`, `/saved/`, `/history/`, `/settings/`; keep `/account/` as a client redirect |
| `/inbox/` | In-app daily digest | `/alerts/`; keep `/inbox/` as a client redirect |
| Not present | — | `/search/`, `/programmes/`, password recovery and verification routes, `/privacy/`, `/terms/` |

Use static App Router pages and query parameters, including `/search/?job=<id>`. Keep the shared browser client on same-origin `/v1` with `X-CampusMatch`, origin validation, and the existing HttpOnly cookie. Do not add server actions, middleware, server-side cookie reads, or unbounded dynamic routes. Query forwarding and redirects must happen client-side so `CAMPUSMATCH_STATIC_EXPORT=1` remains viable.

The shared shell should own the desktop sidebar, medium-width icon rail, mobile bottom navigation, theme selection, route state, and notices. `/` is a separate landing surface. The search page owns the list/detail workspace; `?job=` is the shareable selection state and browser Back closes the mobile detail view.

### Layout and screen contracts

- At 1280px and wider, use a 232px sidebar, 480px list, and flexible detail pane with a 480px minimum. At 768–1279px, use the 64px icon rail and a 560px right drawer. Below 768px, use the four-item bottom navigation; detail is full-screen, filters are a bottom sheet, and Settings/History are reached from Account. Keep panes independently scrollable and avoid horizontal page scroll at 360px.
- Keep each result an `article` named by title. Show company and one aligned facts line, a persistent Save control, neutral missing values, quiet “Unverified” text, and warning styling only for suspect/overdue/closed. Keep compare/hide available on touch.
- Detail order: title/company/actions; two-column facts; verbatim employer evidence in Newsreader with the evidence-mark token only on exact spans; unspecified fields; verification reasons; filter match and reasons; revision/offset details under disclosure. Render evidence as text nodes, never HTML. Apply opens the employer URL with `noopener noreferrer`.
- Search is direct keyword input plus a versioned refine composer. Keep request/reply history compact and collapsible, not chat bubbles. Filter changes remain versioned turns but are not echoed as user messages. In fixture mode show parser-supported examples and no “AI” claim; in OpenAI mode identify AI interpretation and disclose provider processing.
- Filters are grouped by Role, Location, Eligibility, Pay, and Skills with a sticky Apply/Save preferences footer and Clear all. Compare 2–3 roles in an aligned table; Saved has Saved/Hidden views and search; History supports reopen/rename/delete with pagination; Alerts retains the in-app digest. Japan programme links move to `/programmes/` and are external, not result rows.
- Keep loading skeletons, empty, retryable error, offline, 401, 409, 429 with wait time, and long-content states. Use announced status messages, full keyboard access, focus trap/return for overlays, and 200% zoom checks. Save/hide feedback uses concise toasts; hide offers Undo.
- Stage 2 removes Reset session UI (but preserves `DELETE /v1/me`), the live-listings pill, scripted-demo/sparkle copy, Aurora/glass effects, redundant career-stage choice, filter-echo chat bubbles, and the Japan accordion. Fixture mode alone gets the full-width fictional-data notice.
- Landing at `/` is left-aligned with a concise headline, one-line explanation, Search roles and Create account, a clearly fictional fixture quote, three short benefit sections, and Privacy/Terms/contact links. No pricing, fake social proof, logos, or user counts.

## API and data impact

### Preserve existing contracts

The current FastAPI surface includes session creation; owner-scoped conversations and versioned turns; signed direct-search cursors; job details and eligibility explanations; saved/hidden feedback; consented profile preferences; in-app digest; username/password account operations; Telegram linking; and `DELETE /v1/me`. Keep all browser calls under `/v1`. In particular, preserve `client_request_id` replay, expected-version checks, 409 recovery, owner scoping, CSRF/origin protection, and account data promotion from a guest owner.

The current UI consumes search turns and direct search, but does not type or use the direct endpoint's `next_cursor`. `POST /v1/search` accepts signed cursors only while the offset is below 100; a page-size-50 client can request the first two pages, but cannot continue from offset 100. Do not raise this cap in this track without live-corpus evidence and the owner's approval.

For the search copy, scripted mode should show only parser-supported examples; OpenAI mode should say it uses AI to interpret requests and disclose that requests are sent to the configured provider. Listing text remains untrusted data and never controls instructions or tools. The mockup shows fixture mode only.

### Proposed API work

| Area | API work to plan | Invariants |
| --- | --- | --- |
| Accounts | Email/password registration; email-or-username sign-in; add/verify email for existing username accounts; verification, forgot-password, and reset-password requests | Typed Pydantic inputs; generic responses that do not reveal account existence; random single-use tokens stored only as hashes; short expiry; reset revokes every session |
| Sessions | List active sessions, revoke one, revoke all other sessions; expose a current-session identifier | Owner-scoped reads/writes; CSRF and rate limits; do not retain IP data for display |
| Onboarding/settings | Reuse the consented profile endpoint for graduation year, roles/skills, work locations, and search defaults; add theme, alert, data-export, and account-deletion controls | Explicit consent; `DELETE /v1/me` remains the deletion contract |
| Email digest | Separate opt-in setting, default off; unsubscribe endpoint; worker delivery record/outbox with a unique idempotency key | No duplicate sends on retry; signed/hash-stored unsubscribe token; no send without consent |
| Pagination | Add `next_cursor` to the browser response type, retain cursor between pages, and append results without changing the saved turn or its ordering | Do not change the `<100` cursor cap until approved; ensure displayed result references remain scoped to their committed turn |
| Production | Add trace-aware redacted request logging, security headers/CSP, static error pages, metadata, favicon, social preview, public-only robots/sitemap | `/v1` stays same-origin to the browser on both deploy paths; CSP must not require unsafe inline script or external font/runtime calls |

### Schema plan — migration `0006`

Current migration head is `0005`; readiness in `api/main.py` compares against the literal `"0005"`. Migration `0006` must update the schema and that readiness check together.

Existing owner data hangs from `sessions.id`: conversations, profiles, feedback, and linked Telegram identity. `auth_accounts.username` is currently the primary key; `auth_sessions` and `telegram_links` reference it. `profiles.preferences` already stores the structured criteria and `digest_enabled` already supports the in-app digest. `turns` already stores request IDs, payload hashes, versions, displayed IDs, and responses.

**Account identity is the main schema decision.** Email-only sign-up does not fit the current non-null username primary key. Recommended design: introduce a stable account ID, keep username as a nullable unique legacy login alias, add normalized nullable unique email and verification time, and repoint account sessions and Telegram links to that stable ID. This is a real foreign-key migration and needs explicit approval before implementation. The lower-change alternative is to generate opaque internal usernames for email-only users, but that keeps username as an artificial account key.

For tokens, store a digest, account ID, purpose, expiry, and consumed time; consume within one transaction. Add session creation/last-seen fields for settings. For email digests, add a distinct opt-in and a durable delivery/idempotency record. Keep new tables owner-scoped and use bound SQL parameters. Avoid storing secrets or raw reset/verification tokens.

### Authentication limits and guest expiry

`charge_attempt` currently applies 10 attempts per account and a shared global 120-attempt bucket per 10-minute window. There is no per-client bucket. `HASH_SLOTS` bounds scrypt work to two concurrent jobs per process; there is no parallel-sign-in saturation test. Replace the global bucket with per-client and per-account buckets, using forwarded IP data only when the immediate proxy is explicitly trusted/configured. Keep the semaphore and add parallel tests for bounded hashing and predictable 429/503 behavior.

The seven-day guest **access expiry** is verified: `MAX_AGE` is seven days, `create_guest` sets the database expiry, and owner lookup rejects expired sessions. Expired session rows are deleted when a later session starts, with foreign-key cascades enabled for SQLite and PostgreSQL. That is lazy cleanup, not guaranteed deletion exactly seven days after creation. Therefore the proposed copy “Guest data is kept for 7 days. Create an account to keep it.” is not yet a verified retention promise. Either add scheduled cleanup with a tested retention bound or use copy that describes the access expiry without promising immediate erasure.

## Risks and open checks

| Risk | Evidence / consequence | Stage response |
| --- | --- | --- |
| Account-key migration breaks sign-in or Telegram links | Current foreign keys point to `username`; email-only registration needs an identity that can exist without one | Approve the account-ID migration before Stage 4; test legacy login, email linking, guest promotion, Telegram linking, and cross-owner denial |
| Forwarded IP spoofing | No trusted-proxy setting exists in current `Settings` | Add an explicit proxy allowlist; never use forwarded headers from an untrusted peer |
| Guest retention copy overpromises | Seven-day authorization expiry is implemented; physical cleanup runs on a later session start | Decide between an expiry-only copy and scheduled deletion before shipping |
| Turn references and “Load more” can diverge | Search turns are versioned/idempotent; direct search has a separate cursor and a `<100` offset cap | Keep pagination separate from turn mutation or design a versioned API contract; add regression tests before changing either |
| Email and digest retries can leak or duplicate | No email provider, token store, or digest delivery ledger exists | Implement a provider interface plus offline fake; wait for provider approval; idempotency and unsubscribe tests are required |
| CSP differs across hosting paths | Current Vercel proxy and FastAPI-served static export do not share one header configuration | Verify both deployments; keep `/v1` same-origin and test the policy against static assets and app navigation |
| Live supply is not freshly verified here | README's Overview says the hosted site searches live feeds, while Known limitations says the hosted MVP uses fixtures. A dated live rehearsal records 18 technical roles (12 India-office, 6 India-remote; zero verified worldwide-remote or relocation matches), but this planning stage made no network request | Treat those as dated `live` rehearsal figures, not current coverage; current production mode/coverage is unverified. Do not change pagination or add sources based on them |
| Requested fonts are not present | Current `web/app/fonts/` contains Inter and Plus Jakarta Sans, not Instrument Sans or Newsreader | Stage 2 must self-host the requested variable WOFF2 files and OFL licenses. No substitute or font download was attempted in Stage 1; stop and ask if the requested assets cannot be obtained |
| Existing behavior tests encode current routes and names | `web/tests/demo.spec.ts` and `account.spec.ts` assert evidence, accessible names, session promotion, and account deletion | No tests were edited in Stage 1. Later edits must be limited to the deliberately moved/renamed routes, selectors, or copy and listed individually |

The latest documented live-source rehearsal is not a current supply measurement. No live source request, paid provider call, or model call was made for this plan. No eligibility SQL, ranking, grounding, or relevance labels were changed.

The current card's `last_verified` value is populated from the job's `last_seen` observation time; link-check timestamps are stored separately as `posting_link_checks.checked_at`. The mockup labels the fixture observation date as “Source checked.” In implementation, keep that label tied to the source observation timestamp and do not imply it is a link-verification date.

## Static mockups

`docs/saas-mockups.html` contains four fixed-size frames: desktop at 1440×900 and mobile at 390×844, each in light and dark. They show the proposed flush list/detail workspace and a full-screen mobile detail. The content is fixture-labeled and uses exact fixture evidence; it is not a production screen or a live listing count. Typefaces are declared by their requested family names, but the new self-hosted assets remain a Stage 2 prerequisite.

## Stage order and approval boundary

1. **Plan — this stage.** Audit, route/API/schema inventory, risks, and four static mockups.
2. **Design system and shell.** Replace Aurora tokens/fonts, implement the shared responsive shell and removals.
3. **Search workspace.** List/detail/refine, filters, compare, states, and pagination decision.
4. **Accounts and data.** Identity migration, auth flows, onboarding/settings, email adapter and digest.
5. **Remaining pages and hardening.** Landing, saved, alerts, history, legal drafts, production metadata/security, final QA.

Stage 1 is ready for human review. No Stage 2 implementation, test edits, external provider selection, or live-source request is authorized until approval.
