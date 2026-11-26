# Public posting sources

CampusMatch imports public employer boards and operator-curated CSV collections. CampusMatch records the employer posting link and the provider's posting identifier.

- **Greenhouse Job Board API.** The documented public GET lists published postings without authentication. Request `content=true` for descriptions, use the reported total to validate completeness, and keep board requests bounded. The public Job Board documentation gives no numeric GET limit. The customer MSA describes order-specific limits and a fair-use requirement. [Job Board API](https://docs.greenhouse.io/job-board.html#list-jobs) and [Greenhouse terms](https://www.greenhouse.com/master-subscription-agreement).
- **Lever Postings API.** The published-postings GET supports JSON and offset pagination with `skip` and `limit`. Fetch pages sequentially and stop at a short page. Global and EU boards use separate endpoints and source identities. Put Global boards in `LEVER_BOARDS` and EU boards in `LEVER_EU_BOARDS`, or use the approved catalog. [Lever Postings API](https://github.com/lever/postings-api#get-a-list-of-job-postings)
- **Ashby Job Postings API.** Use the public v1 board endpoint for approved slugs. Skip postings marked unlisted, require URLs on the same Ashby board, and preserve the last-published timestamp and structured compensation as board fields. [Ashby Job Postings API](https://developers.ashbyhq.com/docs/public-job-posting-api)
- **Curated CSV.** Use a stable collection name and posting ID, supply the original public posting URL, and include employer text in the description. The operator provides job data they are authorized to use.

## Global job supply

The live board starts with all experience levels and work arrangements. Global remote jobs is a separate shortcut and Worldwide only requires explicit worldwide eligibility. Track unique, current roles by work arrangement and remote hiring geography. Keep restrictions, unknowns and employer excerpts visible.

### Bulk board discovery

Export two CSV columns, `employer_name` and `board_url`, from a directory you can use or from a list of employer career pages. For employers using a supported ATS, supply the hosted board link or a posting link from that board.

```sh
PYTHONPATH=backend:. uv run --frozen python -m campusmatch.cli discover-sources employer-boards.csv
```

The command runs offline. It reports new pending records and rejected row numbers. Merge the new records into the [source register](../evals/live_supply/source-approvals.json). Check the employer connection, collection and public display terms, and removal contact before marking each source approved. The register includes 23 new employer boards discovered through public career pages in this pass. Their API inventories and display terms still need review.

### Source acquisition

1. **Build a source catalog.** Discover employers from their careers links, approved directories and inbound submissions. Record the employer identity, canonical board, provider, permissions, review date and removal contact. An operator reviews batches for collection and public display. To switch the worker from environment lists to the reviewed catalog, set `SOURCE_CATALOG=evals/live_supply/source-approvals.json` in live mode. Approved ATS boards replace manual lists when the catalog is enabled. Pending and disabled records stay out of scheduled ingestion. For immediate removal of existing listings, disable the source in the database as described in the [runbook](RUNBOOK.md#failed-imports-and-task-recovery). Public-source networking and a zero-spend ceiling still apply. CSV remains an explicit operator import.
2. **Add supply channels.** Prioritize published employer ATS feeds that permit the intended use. Add employer submissions with domain or account verification and an explicit listing expiry. Review licensed feeds for attribution, commercial display, retention and removal terms before onboarding them. For approved employer sites without an ATS feed, consider sitemaps and `JobPosting` structured data on the declared host, with bounded requests and no crawling of application forms. [Google JobPosting fields](https://developers.google.com/search/docs/appearance/structured-data/job-posting)
3. **Refresh boards independently.** Each provider has one refresh stream and each board has its own due time and lock. Complete snapshots drive closure and failed reads preserve the last good snapshot. The worker uses a six-hour default and checks every 15 minutes. Track last successful observation, link failures and snapshot errors as the catalog grows.
4. **Publish canonical listings.** Store raw source data and revisions. Group duplicate posts by canonical employer apply URL or a verified employer requisition ID. Preserve regional variants when eligibility or terms differ. Remove expired or closed listings from search and alerts and honor employer corrections. Label last published, first seen and last checked separately. Track duplicate and closure rates before using inventory numbers for promotion.
5. **Scale serving.** The live browse feed can page beyond the ranked search limit. Add country and role counts over the full eligible set and alerts keyed to canonical listings. The browse cursor uses a signed offset over the current inventory, so results can shift during a refresh. Regional eligibility remains limited to the indexed vocabulary.

### Listing and subscription policy

- Global discovery includes internships, full-time and contract remote roles across experience levels. Country-specific browsing requires employer-backed country or region eligibility. Store time-zone overlap, residency and sponsorship as separate fields. Leave unpublished pay and ambiguous scope unknown.
- Publish a verifiable employer and direct application URL. Keep employer-posted, employer-submitted and licensed provenance visible. Honor source terms governing descriptions and excerpts. Give candidates a way to report stale, misleading or duplicate roles and employers a way to request corrections.
- Start monetization with saved searches, fast deduplicated alerts and delivery preferences. Keep basic browsing, eligibility evidence and employer links available. Consider clearly labeled paid employer posts once the board has an audience. Track how many users get eligible matches, open an employer link, return after an alert, subscribe and renew. Start distribution with remote engineering, data and QA roles, then expand categories as eligible supply improves. Compare eligible matches and retention by country before broadening marketing. A proposed $12 monthly plan with 100 active subscribers would represent $1,200 in gross MRR. The price and subscriber count are hypotheses to validate.

## Telegram Bot API

Verified 2026-11-24 against Telegram’s official documentation.

- Telegram allows up to 4,096 characters after parsing entities in a message. CampusMatch uses HTML parse mode and applies a conservative 4,096 UTF-16 unit limit to the escaped payload, preserving complete entities across splits. [sendMessage](https://core.telegram.org/bots/api#sendmessage) · [HTML formatting](https://core.telegram.org/bots/api#html-style)
- Inline keyboard callback data is 1–64 bytes. CampusMatch sends 32-byte ASCII tokens that resolve inside the owner’s record. [InlineKeyboardButton](https://core.telegram.org/bots/api#inlinekeyboardbutton)
- Telegram sends the configured `secret_token` in `X-Telegram-Bot-Api-Secret-Token`. The token accepts 1–256 letters, digits, underscores or hyphens. A bot uses either webhooks or `getUpdates` at a time. [setWebhook](https://core.telegram.org/bots/api#setwebhook) · [getUpdates](https://core.telegram.org/bots/api#getupdates)
- Telegram advises one message per second in a chat, limits group sends to 20 per minute, and applies a normal bulk limit of about 30 per second. CampusMatch uses private chats, paces chat sends and edits, and waits the reported `retry_after` seconds after a 429. [Bot FAQ](https://core.telegram.org/bots/faq#my-bot-is-hitting-limits-how-do-i-avoid-this) · [ResponseParameters](https://core.telegram.org/bots/api#responseparameters)
