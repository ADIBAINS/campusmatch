# Five-student pilot and human annotation

## Student task script

Recruit at least five engineering students from your campus. Invite each person to use their own role, geography and graduation preferences. Ask them to narrate decisions without recording names, contact details or search transcripts. Assign anonymous participant IDs. Record the dataset mode and date so live coverage is interpreted separately from the fixture exercise.

1. Start the timer when the student sees the search screen. Ask them to find one internship worth opening. Stop the first timer when they identify one and say why it is useful. Mark “no useful result” if they cannot find one in five minutes.
2. Ask them to change one preference without starting a new conversation. Record whether the earlier requirements were preserved correctly.
3. Ask them to inspect employer evidence for location, compensation or eligibility and point to a phrase that supports their decision.
4. Ask them to explain why one listing was rejected or excluded. Record what fact or filter drove the decision.

Record one row per participant in a private copy of [the observation CSV](pilot-observations.csv). Use 1 for completion or 0 for an observed failure. Record whole seconds to the first useful result only when the student found one. Use source_coverage, retrieval, conversation_state or bad_evidence for the primary failure cause. Leave cause blank if all tasks succeeded.

Run `make pilot PILOT_CSV=/path/to/observations.csv` to report counts, rates and the median first-useful time separately for each dataset mode. A header-only file records PENDING. The [participant task sheet](pilot-tasks.md) contains the prompts.

Classify a failure as **source coverage** when suitable jobs or facts do not exist in the indexed postings, **retrieval** when eligible jobs exist but are not shown, **conversation state** when preferences or references are handled incorrectly, or **evidence** when the displayed fact is unsupported or misleading. Report each task’s completion count and median time to first useful result among successful participants. Keep full-session notes private and use aggregates for the portfolio.

## Relevance and grounding review

- Give reviewers [the blinded relevance sheet](../evals/reports/review/review-relevance.csv), with candidate order shuffled independently of rank. Mark **0** irrelevant, **1** plausible or **2** strong using the query, filters and employer text. Leave uncertain rows blank and record the reason.
- Give a second reviewer [the 30-row sample](../evals/reports/review/review-relevance-second.csv) without the first person’s grades. Include disagreements and overlap when reporting results.
- In [the grounding sheet](../evals/reports/review/review-grounding.csv), check the fact shown against the canonical source and exact quotes. Enter **supported**, **unsupported** or **contradicted** in the decision column. Automated offset validation is tracked separately.

```bash
make eval EVAL_ARGS='--encoder local --judgments judgments.csv --second-reviewer second.csv --grounding-judgments grounding.csv --output .state/human-review'
```

The review pool covers the top ten returned by each available ranker and authored synthetic positives. Candidate recall is relative to the judged items. Report remaining blanks and give reviewers real-encoder pool rows that were absent from the initial fixture-vector pool before drawing held-out conclusions. The supplied sheets have no participant judgments.
