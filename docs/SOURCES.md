# Public posting sources

Reviewed 2026-11-24 for a local read-only corpus. CampusMatch records the employer posting link and the provider's posting identifier.

- **Greenhouse Job Board API.** The documented public GET lists published postings without authentication. Request `content=true` for descriptions, use the reported total to validate completeness, and keep board requests bounded. The public Job Board documentation gives no numeric GET limit. The customer MSA describes order-specific limits and a fair-use requirement. [Job Board API](https://docs.greenhouse.io/job-board.html#list-jobs) and [Greenhouse terms](https://www.greenhouse.com/master-subscription-agreement).
- **Lever Postings API.** The published-postings GET supports JSON and offset pagination with `skip` and `limit`. Fetch pages sequentially and stop at a short page. The API documentation describes a numeric limit for application POSTs. It gives no numeric limit for the public GET used here. Use only allowlisted public sites on the configured global endpoint. [Lever Postings API](https://github.com/lever/postings-api#get-a-list-of-job-postings) and [Lever terms](https://www.lever.co/legal/terms-of-service).
- **Curated CSV.** Use a stable collection name and posting ID, supply the original public posting URL, and include employer text in the description. The operator provides job data they are authorized to use.

## Telegram Bot API

Verified 2026-11-24 against Telegram’s official documentation.

- Telegram allows up to 4,096 characters after parsing entities in a message. CampusMatch uses HTML parse mode and applies a conservative 4,096 UTF-16 unit limit to the escaped payload, preserving complete entities across splits. [sendMessage](https://core.telegram.org/bots/api#sendmessage) · [HTML formatting](https://core.telegram.org/bots/api#html-style)
- Inline keyboard callback data is 1–64 bytes. CampusMatch sends 32-byte ASCII tokens that resolve inside the owner’s record. [InlineKeyboardButton](https://core.telegram.org/bots/api#inlinekeyboardbutton)
- Telegram sends the configured `secret_token` in `X-Telegram-Bot-Api-Secret-Token`. The token accepts 1–256 letters, digits, underscores or hyphens. A bot uses either webhooks or `getUpdates` at a time. [setWebhook](https://core.telegram.org/bots/api#setwebhook) · [getUpdates](https://core.telegram.org/bots/api#getupdates)
- Telegram advises one message per second in a chat, limits group sends to 20 per minute, and applies a normal bulk limit of about 30 per second. CampusMatch uses private chats, paces chat sends and edits, and waits the reported `retry_after` seconds after a 429. [Bot FAQ](https://core.telegram.org/bots/faq#my-bot-is-hitting-limits-how-do-i-avoid-this) · [ResponseParameters](https://core.telegram.org/bots/api#responseparameters)
