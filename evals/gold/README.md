# P2 search judgments

`intents.json` contains 20 development intents and 10 held-out intents. If adding paraphrases, give them the same group and split as the original intent.

Run `make eval-label` to export a blinded CSV for the configured live corpus. Each pool contains the union of the first ten results from keyword, vector and hybrid retrieval. The export shuffles candidates within each query and includes their posting provenance and current revision. Keep the database snapshot and model fixed between export and evaluation.

Fill in the `grade` column with 0 for irrelevant, 1 for plausible, or 2 for strong, and enter `human` in `judgment_provenance`. Leave unfinished grades empty. Human reviewers grade the held-out queries. Each scored query needs grades for its entire pool. A query with no relevant graded jobs has undefined quality metrics.

Run `make eval EVAL_ARGS='--p2 --corpus live --encoder local --as-of TIMESTAMP --judgments path/to/judgments.csv --output .state/p2-live'` to evaluate the completed file. Replace `TIMESTAMP` with the `search_as_of` value in the exported CSV.
