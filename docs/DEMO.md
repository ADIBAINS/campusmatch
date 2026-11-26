# Three-minute interview demo

Use a disposable fixture database. Follow the [fixture demo setup](../README.md#start-the-fixture-demo) and open [localhost:3000](http://localhost:3000). The screen should say **Fixture demo** and **These listings are fictional.**. For a deterministic terminal replay against an isolated database, run `make demo EVAL_ARGS='--database sqlite'`.

| Time | What to do | What to show |
|---|---|---|
| 0:00–0:30 | Click **Backend internships in Delhi NCR**. | A, D and E are eligible. Noida’s unpaid role is still present. Go and SQL appear as preferences. |
| 0:30–1:00 | Type “Remote within India works too. Only show confirmed paid roles.” | A, B and E remain. The Delhi NCR chip stays. B is paid, with amount and graduation rule unspecified. |
| 1:00–1:30 | Refresh. Ask “Why is the second one here? Am I eligible?” | The assistant resolves the position from the displayed list. Open the employer quotes and show the verification date. |
| 1:30–2:15 | Ask “Only roles that explicitly accept my batch.” Run `make fixture-close` against the active fixture database, then say “Search again.” | A and E pass before closure. A remains afterward. “Details for result 2 on turn 4” opens the historical E card with closed status in a fresh demo. |
| 2:15–2:40 | Say “Actually, remote only.” | A valid empty result retains confirmed pay and explicit 2028 eligibility. Open **Filters** to show the retained conditions. |
| 2:40–3:00 | Expand **Tool trace** and open the offline evaluation. | Show the redacted operation, ranking ranks and fixture assertions. Explain which measurements used synthetic labels and which checks await people or providers. |

In the portable launcher, use `DATABASE_URL=sqlite:///.state/fixture.db make fixture-close`. Only use that command against the disposable demo. `make seed` restores E. A second rehearsal starts with **New conversation** after reseeding. Avoid saving or hiding anything before the position-two reference. If discussing save and hide, demonstrate them in the next conversation.
