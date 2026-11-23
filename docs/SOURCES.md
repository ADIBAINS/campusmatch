# Corpus sources

Source documentation and service terms retrieved November 24, 2026.

| Source | Import behavior | References |
|---|---|---|
| Greenhouse Job Board | Public GET with content enabled. Follow same-board pagination and check the reported total. Abort an incomplete or timed-out read. | [API](https://docs.greenhouse.io/job-board.html) · [terms](https://www.greenhouse.com/master-subscription-agreement) |
| Lever Postings | Public global postings API in JSON mode. Request pages of 100 using skip and limit. Stop on a short page and abort on duplicate IDs, timeout or non-success HTTP status, including 429. | [API](https://github.com/lever/postings-api) · [terms](https://www.employinc.com/terms-of-service/) |

Set GREENHOUSE_BOARDS or LEVER_BOARDS to authorized board tokens. Set CORPUS_CSV to an operator-supplied UTF-8 CSV with id,title,company,location,description,url columns and a stable ID per original employer posting. Run make migrate and make corpus. Acquisition uses the configured sources only. An empty allowlist produces a coverage report without contacting boards. The public listing endpoints require no model calls.

The API returns verification_status, verification_score and verification_reasons for each card. Live search surfaces warnings through the existing frontend. The threshold is three risk points. A recent failed apply link contributes three, while listing age, overdue verification, revision churn, missing pay, short text and cross-source duplicate URLs each contribute one. A missing link observation gives an unverified status without adding points. Verification scores do not exclude eligible jobs.

Import recorded link observations with `PYTHONPATH=backend:. uv run python -m evals.calibration --links links.csv` (job_id,revision,status,checked_at in epoch seconds; status live or dead). Evaluate 100–200 independently labeled current postings with `make gate-p4 CALIBRATION_ARGS='--labels labels.csv'` (job_id,revision,label). Set DATA_MODE to the reviewed source mode. Suspect is the positive class. The report includes denominators through true/false positive and false negative counts; undefined precision or recall is null.
