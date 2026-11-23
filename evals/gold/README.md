# Blinded relevance judgments

The 30 queries comprise 20 development and 10 held-out queries. Paraphrases share a group and split. Source intents carry no grades here. Run make eval-label to export the shuffled top-ten candidate union and evidence to .state/p2-label/review/review-relevance.csv. Enter 0 (irrelevant), 1 (plausible), or 2 (strong) in grade. A blank cell is unjudged. Keep a separate copy of each reviewer's file. Pass the completed CSV with make eval-label EVAL_ARGS='--judgments /path/to/review.csv'. The comparison labels submitted grades as human. No held-out grade is supplied by the project.

For interactive grading run `make eval-label ANNOTATE=.state/my-grades.csv`. Type 0, 1 or 2 to record a judgment, Enter to skip, or q to stop. Grades save after each answer. Rerun the same command to resume. Choose a new file if the pool changes.
