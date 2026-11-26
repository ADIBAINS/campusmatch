"""Measure supply after shared eligibility filters, separately from ranking quality."""

from argparse import ArgumentParser
from dataclasses import replace
from datetime import datetime
import json
from pathlib import Path

from sqlalchemy import func, select

from campusmatch.db.core import epoch, make_engine
from campusmatch.db.schema import eligibility, sources, sync_runs
from campusmatch.ingest.board_config import public_boards
from campusmatch.search.contracts import INDIA_CITIES, NCR, Criteria
from campusmatch.search.repository import eligible, eligible_count, j, placement_allowed, r, revision_match
from campusmatch.settings import Settings
from evals.p2 import GOLD

INDIA_LOCATIONS = [
    {"mode": "office", "city": city}
    for city in ("Delhi NCR", "India", *(city for city in INDIA_CITIES if city not in NCR))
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

    technical_india = (
        eligible(settings, None, Criteria(career_stage="all"))
        .where(placement_allowed("india_onsite") | placement_allowed("india_remote") | placement_allowed("worldwide"))
        .with_only_columns(j.source_id)
        .subquery()
    )
    technical_by_source = dict(connection.execute(
        select(technical_india.c.source_id, func.count()).group_by(technical_india.c.source_id)
    ).all())
    last_outcome = (
        select(sync_runs.c.outcome).where(sync_runs.c.source_id == sources.c.id)
        .order_by(sync_runs.c.started_at.desc(), sync_runs.c.finished_at.desc())
        .limit(1).scalar_subquery()
    )
    now = epoch(settings.search_time())
    refresh_seconds = settings.source_refresh_hours * 3600
    configured = {(provider, board) for provider, boards in public_boards(settings) for board in boards}
    freshness = []
    for source in connection.execute(
        select(
            sources.c.id, sources.c.provider, sources.c.board, sources.c.last_complete_at,
            last_outcome.label("last_run"),
        )
        .where(sources.c.mode == settings.data_mode, sources.c.enabled.is_(True))
        .order_by(sources.c.id)
    ):
        age = None if source.last_complete_at is None else max(0, now - source.last_complete_at)
        scheduled = (source.provider, source.board) in configured
        freshness.append({
            "source": source.id, "last_success_age_seconds": age, "last_run": source.last_run,
            "refresh_due": (age is None or age >= refresh_seconds) if scheduled else None,
        })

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
        "source_refresh_hours": settings.source_refresh_hours,
        "source_freshness": freshness,
        "technical_early_career_india_by_source": technical_by_source,
        "technical_early_career_india": sum(technical_by_source.values()),
        "coverage_definition": (
            "Enabled, open, fresh internships. India requires an indexed India office location "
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
