# postgresql search query plan

Corpus rows in database 9. Data mode `fixture`.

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
Limit  (cost=38.75..38.76 rows=1 width=1428) (actual time=0.159..0.161 rows=3 loops=1)
  Buffers: shared hit=33
  ->  Sort  (cost=38.75..38.76 rows=1 width=1428) (actual time=0.158..0.160 rows=3 loops=1)
        Sort Key: (ts_rank_cd(job_revisions.search_vector, '''backend'''::tsquery)) DESC, jobs.id
        Sort Method: quicksort  Memory: 27kB
        Buffers: shared hit=33
        ->  Nested Loop Semi Join  (cost=11.62..38.74 rows=1 width=1428) (actual time=0.102..0.136 rows=3 loops=1)
              Buffers: shared hit=27
              ->  Nested Loop Anti Join  (cost=11.48..32.37 rows=1 width=1798) (actual time=0.059..0.083 rows=4 loops=1)
                    Join Filter: (eligibility_rules.revision = job_revisions.revision)
                    Buffers: shared hit=19
                    ->  Nested Loop  (cost=11.34..29.11 rows=1 width=1798) (actual time=0.045..0.065 rows=4 loops=1)
                          Buffers: shared hit=12
                          ->  Hash Join  (cost=11.20..22.78 rows=1 width=1755) (actual time=0.037..0.053 rows=4 loops=1)
                                Hash Cond: (((job_revisions.job_id)::text = (jobs.id)::text) AND (job_revisions.revision = jobs.current_revision))
                                Join Filter: ((hashed SubPlan 2) OR (NOT (hashed SubPlan 4)))
                                Rows Removed by Join Filter: 1
                                Buffers: shared hit=4
                                ->  Seq Scan on job_revisions  (cost=0.00..11.57 rows=1 width=1066) (actual time=0.007..0.013 rows=6 loops=1)
                                      Filter: (((job_type)::text = 'internship'::text) AND ((role)::text = 'backend'::text) AND ((pay_status)::text = 'paid'::text) AND ((search_vector @@ '''backend'''::tsquery) OR ((role)::text = 'backend'::text)))
                                      Rows Removed by Filter: 3
                                      Buffers: shared hit=1
                                ->  Hash  (cost=11.00..11.00 rows=13 width=689) (actual time=0.010..0.010 rows=8 loops=1)
                                      Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                      Buffers: shared hit=1
                                      ->  Seq Scan on jobs  (cost=0.00..11.00 rows=13 width=689) (actual time=0.003..0.005 rows=8 loops=1)
                                            Filter: ((active IS TRUE) AND (last_seen >= '1768305600'::bigint))
                                            Rows Removed by Filter: 1
                                            Buffers: shared hit=1
                                SubPlan 2
                                  ->  Seq Scan on eligibility_rules eligibility_rules_1  (cost=0.00..12.62 rows=1 width=36) (actual time=0.003..0.004 rows=6 loops=1)
                                        Filter: ((allowed IS TRUE) AND (year = 2028))
                                        Rows Removed by Filter: 1
                                        Buffers: shared hit=1
                                SubPlan 4
                                  ->  Seq Scan on eligibility_rules eligibility_rules_2  (cost=0.00..12.10 rows=105 width=36) (actual time=0.001..0.002 rows=7 loops=1)
                                        Filter: (allowed IS TRUE)
                                        Buffers: shared hit=1
                          ->  Index Scan using sources_pkey on sources  (cost=0.14..3.24 rows=1 width=381) (actual time=0.002..0.002 rows=1 loops=4)
                                Index Cond: ((id)::text = (jobs.source_id)::text)
                                Filter: ((enabled IS TRUE) AND ((mode)::text = 'fixture'::text))
                                Buffers: shared hit=8
                    ->  Index Scan using eligibility_rules_pkey on eligibility_rules  (cost=0.14..3.24 rows=1 width=342) (actual time=0.004..0.004 rows=0 loops=4)
                          Index Cond: (((job_id)::text = (jobs.id)::text) AND (year = 2028))
                          Filter: (allowed IS FALSE)
                          Rows Removed by Filter: 1
                          Buffers: shared hit=7
              ->  Index Only Scan using job_locations_pkey on job_locations  (cost=0.14..3.26 rows=1 width=342) (actual time=0.008..0.008 rows=1 loops=4)
                    Index Cond: ((job_id = (jobs.id)::text) AND (revision = jobs.current_revision))
                    Filter: ((((mode)::text = 'office'::text) AND (lower((place)::text) = ANY ('{delhi,"new delhi",noida,"greater noida",gurugram,ghaziabad,faridabad}'::text[]))) OR (((mode)::text = 'remote'::text) AND ((place)::text = ANY ('{IN,WORLD}'::text[]))))
                    Rows Removed by Filter: 0
                    Heap Fetches: 4
                    Buffers: shared hit=8
Planning:
  Buffers: shared hit=605
Planning Time: 1.915 ms
Execution Time: 0.257 ms
```
