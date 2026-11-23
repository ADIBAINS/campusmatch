# Corpus sources

Source documentation and service terms retrieved November 24, 2026.

| Source | Import behavior | References |
|---|---|---|
| Greenhouse Job Board | Public GET with content enabled. Follow same-board pagination and check the reported total. Abort an incomplete or timed-out read. | [API](https://docs.greenhouse.io/job-board.html) · [terms](https://www.greenhouse.com/master-subscription-agreement) |
| Lever Postings | Public global postings API in JSON mode. Request pages of 100 using skip and limit. Stop on a short page and abort on duplicate IDs, timeout or non-success HTTP status, including 429. | [API](https://github.com/lever/postings-api) · [terms](https://www.employinc.com/terms-of-service/) |

Set GREENHOUSE_BOARDS or LEVER_BOARDS to authorized board tokens. Set CORPUS_CSV to an operator-supplied UTF-8 CSV with id,title,company,location,description,url columns and a stable ID per original employer posting. Run make migrate and make corpus. Acquisition uses the configured sources only. An empty allowlist produces a coverage report without contacting boards. The public listing endpoints require no model calls.
