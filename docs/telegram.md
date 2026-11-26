# Telegram channel

Telegram uses the same CampusMatch turn service as the web app. The private-chat bot shows up to five search matches with location and known pay. Inline menus open browse filters, saved jobs and daily alerts.

## Offline simulator

Run `make setup` first. Run `make bot-sim` and type `/start`. The simulator prints outgoing messages and buttons as JSON. Copy the Accept button’s `callback_data` and enter `/tap TOKEN`. Tap Browse roles for quick filters, or type a search, for example “I graduate in 2028. Find backend internships in Delhi NCR. I know Go and SQL.” Send additional text or try more buttons with `/tap TOKEN`. Send EOF to exit. A line containing Telegram Update JSON can also be used as input.

The simulator seeds a fresh temporary database and uses the scripted fixture agent. It starts with a new chat on each run and requires no token, network, or paid service.

## BotFather and modes

Create a bot with `/newbot` in [@BotFather](https://t.me/BotFather). Put its token in `TELEGRAM_BOT_TOKEN` in the backend’s private environment or local `.env`. To restrict the bot to a test group of users, set `TELEGRAM_ALLOWED_USER_IDS` to comma-separated numeric Telegram user IDs. An empty allowlist permits private chats from any Telegram user. `TELEGRAM_MAX_TURNS_PER_DAY` defaults to 30 per user in a UTC day, including button actions that run a turn.

- `off` is the default for the API and worker.
- `fake` is used by `make bot-sim` and the deterministic tests.
- `polling` is for local use. Run `make migrate` and, for fixture data, `make seed`. Run `make bot-poll` with the same database settings and open the bot’s private chat. Run one poller per bot. If the bot had a webhook registered, unregister it with Telegram’s `deleteWebhook` method before polling.
- `webhook` requires a public HTTPS API and an existing worker connected to the same database. Run `make migrate`, set `TELEGRAM_MODE=webhook` in both services, and give both a token. Set `TELEGRAM_WEBHOOK_SECRET` to the same random value in the API and registration environment. Start the API and worker, then register the endpoint with `make bot-webhook URL=https://your-host.example/v1/telegram/webhook`. Forward the secret header through the HTTPS proxy. The API authenticates and durably queues private updates before acknowledging them. The worker claims tasks and sends replies.

Keep `DATA_MODE=fixture` and `AGENT_MODE=fixture` to try a real Telegram chat with the scripted demo. Live data and the native agent use the existing CampusMatch settings. The native agent requires the existing provider credentials and spending ceiling. Use a different bot and database for independent deployments because Telegram update IDs are scoped to a bot.

## Commands and privacy

- `/start` explains storage and offers an Accept button for new users. It opens the menu after acceptance. CampusMatch stores the Telegram identity so it can associate the button with the sender. Searches and the saved profile start after acceptance.
- `/browse` opens Show matches, Remote from India, Delhi NCR and Paid only. The quick filters use the same server search criteria as the website. Remote and Delhi replace the location filter while preserving other criteria.
- `/new` starts a fresh conversation. `/filters` lists active filters and lets you clear them one at a time.
- `/profile` displays saved defaults. `/remember` saves the active search filters for future conversations on the web and Telegram.
- `/saved` shows saved postings in pages of five. Tap a result number for employer facts, evidence and the application link. Save, hide, remove a bookmark or unhide in place. Why here? reads the stored search position. Back returns to the list.
- `/alerts` shows the shared daily matches and lets you explicitly save the displayed filters and enable or disable the in-app digest. To receive email, use the web Alerts page. The bot shows matches when opened and currently sends no proactive Telegram notifications.
- `/link CODE` previews the web account named in a one-time code. Confirm in the bot to share search history, filter defaults, and saved or hidden jobs. Generate the code in the web workspace. It expires in 10 minutes. If both channels made a decision about the same job or saved different defaults, the web copy wins at linking time. Disconnecting from the web workspace preserves the merged account data and clears the bot identity and its queued updates.
- `/delete_me` asks for confirmation. It removes the CampusMatch owner record, profile, conversations, turns, decisions, digests, Telegram identity, callback tokens and queued or completed updates. For a linked account this also deletes the web credentials and revokes all browser sessions. Messages already in the Telegram app follow Telegram’s own retention.
- `/help` lists the commands.

## Security and delivery

Telegram transport sends HTML-escaped text and URL buttons for validated employer links. Callback tokens expire after one day and are checked against the caller’s owner record. Only a student’s button tap changes feedback. When the assistant is unavailable, keyword search keeps the active filters and explains the fallback.

The worker serializes each chat’s tasks, uses `tg:<update_id>` for the shared turn, and keeps the prepared reply for retries. Telegram provides no send idempotency key. The worker reserves each reply part before making the request to avoid a second send if delivery is uncertain. A crash or ambiguous network error after reservation can leave a reply undelivered. An explicit 429 is safe to retry after Telegram’s delay. A 403 marks a chat blocked. Logs carry trace IDs and exception types. Bot tokens and user messages stay out of logs.

Telegram’s current limits and the review date are recorded in [Sources](SOURCES.md#telegram-bot-api). The adapter applies the 4,096-character escaped payload limit, the 64-byte callback limit and at most one outgoing message or edit per second per chat.

Run `make gate-telegram` with the cached pgvector image, dependencies and Chromium. The gate uses fixture data. To opt into a single live delivery smoke message, set both `TELEGRAM_BOT_TOKEN` and `TELEGRAM_TEST_CHAT_ID` after opening the test bot’s private chat. Without both, the gate prints `PENDING: telegram token`.
