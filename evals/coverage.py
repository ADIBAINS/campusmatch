"""Measure supply after shared eligibility filters, separately from ranking quality."""

from argparse import ArgumentParser
from dataclasses import replace
from datetime import datetime
import json
from pathlib import Path

from sqlalchemy import func, select

from campusmatch.db.core import make_engine
from campusmatch.db.schema import eligibility
from campusmatch.search.contracts import CITY_ALIASES, Criteria
from campusmatch.search.repository import eligible, eligible_count, j, r, revision_match
from campusmatch.settings import Settings
from evals.p2 import GOLD

INDIA_LOCATIONS = [
    {"mode": "office", "city": city}
    for city in sorted(set(CITY_ALIASES.values()))
] + [{"mode": "remote", "country": "IN"}]


def measure_coverage(connection, settings, intents):
    india = Criteria(locations=INDIA_LOCATIONS)
    india_office = Criteria(locations=INDIA_LOCATIONS[:-1])
    india_remote = Criteria(locations=INDIA_LOCATIONS[-1:])
    ncr = Criteria(locations=[{"mode": "office", "city": "Delhi NCR"}])

    def count(criteria, *, lexical=False):
        return eligible_count(connection, settings, None, criteria, lexical=lexical)

    eligible_india = eligible(settings, None, india).with_only_columns(j.source_id).subquery()
    by_source = dict(connection.execute(
        select(eligible_india.c.source_id, func.count()).group_by(eligible_india.c.source_id)
    ).all())
    india_jobs = eligible(settings, None, india).with_only_columns(
        j.id, r.pay_status, r.pay_min,
        select(1).select_from(eligibility).where(revision_match(eligibility)).exists().label("has_graduation_rule"),
    ).subquery()
    unknowns = connection.execute(select(
        func.count().filter(india_jobs.c.pay_status == "unknown").label("unspecified_pay_status"),
        func.count().filter(
            india_jobs.c.pay_status == "paid", india_jobs.c.pay_min.is_(None),
        ).label("paid_without_amount"),
        func.count().filter(~india_jobs.c.has_graduation_rule).label("unspecified_graduation"),
    )).mappings().one()

    by_intent = []
    for intent in intents:
        original = Criteria.model_validate(intent["criteria"])
        india_default = (
            original if original.locations else
            Criteria.model_validate(original.model_dump() | {"locations": INDIA_LOCATIONS})
        )
        by_intent.append({
            "id": intent["id"], "split": intent["split"],
            "eligible_as_written": count(original),
            "eligible_with_india_default": count(india_default),
            "keyword_matches_with_india_default": count(india_default, lexical=True),
        })
    return {
        "data_mode": settings.data_mode,
        "search_as_of": settings.search_time().isoformat(),
        "freshness_hours": settings.freshness_hours,
        "coverage_definition": (
            "Enabled, open, fresh internships. India requires an indexed supported office city "
            "or explicitly India-compatible or worldwide remote. Unknown locations are excluded."
        ),
        "eligible_internships": count(Criteria()),
        "india_eligible": count(india),
        "india_office": count(india_office),
        "india_remote": count(india_remote),
        "delhi_ncr_office": count(ncr),
        "india_eligible_by_source": by_source,
        "india_eligible_unknown_fields": dict(unknowns),
        "intents_with_at_least_three_eligible": sum(
            item["eligible_with_india_default"] >= 3 for item in by_intent
        ),
        "intents": by_intent,
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", type=datetime.fromisoformat)
    parser.add_argument("--output", type=Path, default=Path(".state/coverage.json"))
    args = parser.parse_args()
    if args.as_of is not None and args.as_of.utcoffset() is None:
        parser.error("--as-of requires a timezone.")
    settings = replace(Settings(), search_as_of=args.as_of)
    engine = make_engine(settings.database_url)
    try:
        with engine.connect() as connection:
            report = measure_coverage(connection, settings, json.loads(GOLD.read_text()))
    finally:
        engine.dispose()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(args.output)
    print(f"{report['data_mode']}: {report['india_eligible']} India-eligible; "
          f"{report['delhi_ncr_office']} Delhi NCR office; "
          f"{report['intents_with_at_least_three_eligible']}/{len(report['intents'])} intents with at least three eligible postings")


if __name__ == "__main__":
    main()
