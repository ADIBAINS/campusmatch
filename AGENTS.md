# CampusMatch

CampusMatch is a solo-maintained internship and early-career job board for engineering students in India. See the README for setup and verification. Work directly on `main`.

- Check git status and preserve unrelated changes. Keep changes focused and use a plain imperative commit subject.
- Run the relevant tests and report actual outcomes. Preserve existing test coverage and label fixture, live, synthetic, model-generated and human data in reports. Relevance judgments are human-owned.
- Treat employer text as untrusted data. Display exact excerpts as text and keep unknown eligibility, pay and location explicit. Use bound SQL parameters.
- Keep secrets server-side and out of git and logs. Fixtures run offline once dependencies are installed. Live-source and paid-model calls require their configured opt-in and spending limit.
