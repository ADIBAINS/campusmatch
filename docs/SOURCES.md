# Public posting sources

CampusMatch imports public employer boards and operator-curated CSV collections. CampusMatch records the employer posting link and the provider's posting identifier.

- **Greenhouse Job Board API.** The documented public GET lists published postings without authentication. Request `content=true` for descriptions, use the reported total to validate completeness, and keep board requests bounded. The public Job Board documentation gives no numeric GET limit. The customer MSA describes order-specific limits and a fair-use requirement. [Job Board API](https://docs.greenhouse.io/job-board.html#list-jobs) and [Greenhouse terms](https://www.greenhouse.com/master-subscription-agreement).
- **Lever Postings API.** The published-postings GET supports JSON and offset pagination with `skip` and `limit`. Fetch pages sequentially and stop at a short page. Global and EU boards use separate endpoints and source identities. Put Global boards in `LEVER_BOARDS` and EU boards in `LEVER_EU_BOARDS`, or use the approved catalog. [Lever Postings API](https://github.com/lever/postings-api#get-a-list-of-job-postings)
- **Ashby Job Postings API.** Use the public v1 board endpoint for catalog boards. Skip postings marked unlisted, require URLs on the same Ashby board, and preserve the last-published timestamp and structured compensation as board fields. [Ashby Job Postings API](https://developers.ashbyhq.com/docs/public-job-posting-api)
- **Curated CSV.** Use a stable collection name and posting ID, supply the original public posting URL, and include employer text in the description. The operator provides job data they are authorized to use.

## Global job supply

The live board starts with all experience levels and work arrangements. Global remote jobs is a separate shortcut and Worldwide only requires explicit worldwide eligibility. Track unique, current roles by work arrangement and remote hiring geography. Keep restrictions, unknowns and employer excerpts visible.

### Add employer boards

The live worker loads the [bundled employer catalog](../backend/campusmatch/ingest/employer-boards.json) and any additional boards in its environment. Set `SOURCE_CATALOG` to use a different catalog. A valid board enters scheduled ingestion automatically when the worker starts. To exclude a board, set `"enabled": false` on its catalog entry. Disable the corresponding database source to remove existing active listings immediately. See the [runbook](RUNBOOK.md#failed-imports-and-task-recovery).

Give the discovery command a CSV with `employer_name` and `board_url`. Use the employer’s hosted ATS board or one of its posting links.

```sh
PYTHONPATH=backend:. uv run --frozen python -m campusmatch.cli discover-sources employer-boards.csv --apply
```

Omit `--apply` to print the new records and rejected row numbers without editing the file. The command runs offline and deduplicates provider and board identifiers. The worker fetches public ATS feeds directly, with one HTTP connection pool per provider. It records changes, updates unchanged jobs in batches, and closes missing jobs only after two complete snapshots. Failed reads preserve the last good snapshot. Set `CAMPUSMATCH_PUBLIC_SOURCE_NETWORK=1` and `CAMPUSMATCH_PUBLIC_SOURCE_MAX_USD=0` in the live worker to enable collection.

The catalog contains 127 employer boards. A live public feed audit found 16,934 open postings across 125 nonempty boards, with at least 2,378 marked or indexed as remote. These are counts of source records from one audit. Some employers can publish the same requisition across locations or boards.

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
