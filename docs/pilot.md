# CampusMatch student pilot

## Recruit and run the sessions

Invite at least five engineering students from your own campus. You can copy this draft and send it yourself:

> I’m testing CampusMatch, an internship search tool I built. Would you try four short tasks for about 10 minutes and tell me what was confusing? I’ll record task outcomes and timing using an anonymous ID. You can stop at any time.

Share the [student task sheet](pilot/student-tasks.md) and a working CampusMatch URL. For a local session, students can use the demo on the moderator’s machine. Ask them to think aloud. Use the same data and agent mode for the cohort where practical. A fixture pilot measures interaction with example listings. A live pilot can also expose real corpus coverage gaps.

1. Open a fresh session. Record the date, data mode, agent mode and an anonymous ID such as `MSIT-01`.
2. Start timing once the search screen is usable. Stop when the student identifies an internship they would open and explains why. End this task after five minutes. Leave the time blank if they found nothing useful.
3. For refinement, confirm the intended change took effect and earlier requirements were preserved. For evidence, ask them to point to a specific employer phrase. For rejection, ask them to explain which preference or fact rules out an example.
4. Mark each task `yes` or `no`. For a failed task, record the observed cause. When the cause is unclear, enter `undetermined`. Keep names, contact details and raw transcripts out of the CSV.

## Record and summarize

Copy the [blank observation CSV](pilot/observations.csv) into the ignored `.state` directory and fill one row per student. Use a date in `YYYY-MM-DD` format. Set `data_mode` to `fixture` or `live`. Set `agent_mode` to `fixture` for the scripted demo or `openai` for native tool calls.

- `source_coverage` applies when suitable roles or facts are missing from the indexed employer data.
- `retrieval` applies when an eligible indexed result fails to surface.
- `conversation_state` applies when a preference or prior-result reference is handled incorrectly.
- `bad_evidence` applies when a displayed fact has missing or contradictory employer support.
- `undetermined` records a failed task whose cause could not be established.

```bash
mkdir -p .state/pilot
cp docs/pilot/observations.csv .state/pilot/observations.csv
# Fill in the copy after the sessions.
make pilot-report PILOT_OBSERVATIONS=.state/pilot/observations.csv
```

The aggregate report is saved to `.state/p6-gate/pilot.json`. It separates data and agent modes and includes each task’s completion count, the share completing all four, median time among students who found a useful result, and failure counts. Publish aggregates after collecting at least five real observations.

Optional columns let the moderator record the number of visible results on the first search, search turns, empty turns, empty turns followed by a non-empty search within two search turns, filter suggestion uses and employer link opens. Leave unobserved values blank. The report includes the denominators for the counts. Ask participants for consent before recording their observations.

## Relevance and grounding review

The live held-out ranking used 120 human grades. [Gold set and development annotation instructions](../evals/gold/README.md)

Human grounding review compares a displayed fact with the canonical employer quote. Make a copy before editing, since later evaluations regenerate the export.

```bash
make eval
mkdir -p .state/p6-grounding
cp -n .state/eval/review/review-grounding.csv .state/p6-grounding/reviewed-grounding.csv
```

Enter `supported`, `unsupported` or `contradicted` in the copy. Keep these judgments separate from the automated span checks and publish them with their provenance.

Run `make eval EVAL_ARGS='--grounding-judgments .state/p6-grounding/reviewed-grounding.csv --output .state/p6-grounding'` against the same fixture version. Pass the resulting `human-reviewed.json` to the acceptance gate via `P6_GROUNDING_REPORT`.
