# Verification calibration

The rules score six families of signals. They cover listing age and freshness, revision churn, unspecified pay, thin text, repeated URLs or identical text on another source, and the outcome of a recent employer link check. The default suspect threshold is 50. A successful link check and a low score are required for the verified status. Verification warnings leave otherwise eligible postings visible.

Link checks use HEAD against the exact hosted job path for the provider, board and posting ID. A 2xx response is reachable, 404 and 410 are dead, and other outcomes are inconclusive. The worker never lets a listing choose a probe destination. Link checks run through the manual `make verify-links` command.

Use the exported review CSV. It shows the employer link and hides the rule score. The sample prioritizes internships and early-career postings and uses other job listings to reach the requested size. Visit the employer's public posting and enter `legitimate` if it appears genuine and accepting applications, or `unreliable` if the employer has closed it or there is concrete evidence the listing is misleading. Leave uncertain cases blank and preserve the row identifiers. Enter `human` in `judgment_provenance` for each completed judgment. Review at least 100 postings to measure the threshold. Use `VERIFICATION_ARGS='--count 120'` when exporting if you want spare rows.

```bash
make verification-report VERIFICATION_ARGS='--sample .state/p4-review/verification-calibration.csv --judgments .state/p4-review/verification-calibration-review.csv'
```

The JSON report in `.state/p4-gate/verification.json` includes the confusion matrix, precision and recall for unreliable postings at the exported threshold, including results by listing segment. A metric with no denominator is undefined. The reference sample and review sheet are local files.
