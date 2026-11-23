# sqlite search query plan

Corpus rows in database 6. Data mode `fixture`.

```json
{
  "query": "backend",
  "role": "backend",
  "graduation_year": 2028,
  "locations": [
    {
      "mode": "office",
      "city": "Delhi NCR",
      "country": null
    },
    {
      "mode": "remote",
      "city": null,
      "country": "IN"
    }
  ],
  "pay_policy": "confirmed_paid",
  "minimum_pay": null,
  "explicit_eligibility": false,
  "required_skills": [],
  "preferred_skills": []
}
```

```text
SCAN job_revisions
SEARCH jobs USING INDEX sqlite_autoindex_jobs_1 (id=?)
CORRELATED SCALAR SUBQUERY 1
SEARCH job_locations USING COVERING INDEX sqlite_autoindex_job_locations_1 (job_id=? AND revision=?)
CORRELATED SCALAR SUBQUERY 2
SEARCH eligibility_rules USING INDEX sqlite_autoindex_eligibility_rules_1 (job_id=? AND revision=? AND year=?)
CORRELATED SCALAR SUBQUERY 3
SEARCH eligibility_rules USING INDEX sqlite_autoindex_eligibility_rules_1 (job_id=? AND revision=? AND year=?)
CORRELATED SCALAR SUBQUERY 4
SEARCH eligibility_rules USING INDEX sqlite_autoindex_eligibility_rules_1 (job_id=? AND revision=?)
SEARCH sources USING INDEX sqlite_autoindex_sources_1 (id=?)
USE TEMP B-TREE FOR ORDER BY
```
