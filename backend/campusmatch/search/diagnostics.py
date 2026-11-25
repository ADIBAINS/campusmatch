"""Preview explicit filter edits and explain failures of the shared eligibility rules."""

from sqlalchemy import case, select

from campusmatch.search.contracts import Criteria
from campusmatch.search.repository import (
    card, columns, current_jobs, eligibility_conditions, eligible_count, j, s,
)
from campusmatch.search.service import serving_ranker
from campusmatch.db.core import epoch

THIN_RESULTS = 3

REASONS = {
    "closed": ("The posting is closed.", None),
    "source_disabled": ("This source is disabled.", None),
    "job_type": ("This posting is classified as a different job type.", None),
    "eligibility": ("The employer’s graduation rule does not satisfy this search.", "eligibility"),
    "stale": ("The posting is beyond the configured freshness window.", None),
    "role": ("The posting is classified in a different role family.", None),
    "placement": ("The employer has not confirmed a matching technical opportunity and work location.", None),
    "location": ("No employer-confirmed location matches the search.", "location"),
    "minimum_pay": ("Employer pay does not meet the required amount, currency and period.", "pay"),
    "pay": ("The employer’s pay status does not match the search.", "pay"),
    "skills": ("The posting does not list every required skill.", "skills"),
    "hidden": ("You hid this posting.", None),
}


def search_suggestions(connection, settings, owner, criteria, result_count, previous=None):
    if result_count >= THIN_RESULTS:
        return []
    lexical = serving_ranker(settings, criteria) == "keyword"
    baseline = eligible_count(connection, settings, owner, criteria, lexical=lexical)
    candidates = []
    if criteria.explicit_eligibility:
        candidates.append((
            "allow_unknown_graduation", "Include unspecified graduation rules",
            {"explicit_eligibility": False},
        ))
    if criteria.locations:
        offices = [
            location for location in previous.locations[:20] if location.mode == "office"
            and location not in criteria.locations
        ] if previous else []
        if offices and len(criteria.locations) + len(offices) <= 20:
            cities = ", ".join(location.city for location in offices)
            candidates.append((
                "restore_offices", f"Add {cities} office locations",
                {"locations": [location.model_dump() for location in [*criteria.locations, *offices]]},
            ))
        else:
            candidates.append(("clear_location", "Search any location", {"locations": []}))
    if criteria.pay_policy != "any" or criteria.minimum_pay:
        candidates.append((
            "clear_pay", "Include any pay status", {"pay_policy": "any", "minimum_pay": None},
        ))
    if criteria.required_skills:
        candidates.append(("clear_required_skills", "Remove required skill filter", {"required_skills": []}))
    if criteria.query:
        candidates.append(("clear_keywords", "Clear keywords", {"query": ""}))

    suggestions = []
    for key, label, patch in candidates:
        alternative = Criteria.model_validate(criteria.model_dump() | patch)
        count = eligible_count(connection, settings, owner, alternative, lexical=lexical)
        if count > baseline:
            suggestions.append({
                "id": key, "label": label, "eligible_count": count,
                "count_basis": "keyword" if lexical else "eligibility",
                "criteria": alternative.model_dump(),
            })
    return suggestions


def explain_eligibility(connection, settings, owner, criteria, job_id):
    conditions = eligibility_conditions(settings, owner, criteria)
    flags = [
        case((condition, True), else_=False).label(f"passes_{key}")
        for key, condition in conditions.items()
    ]
    row = connection.execute(
        select(*columns, *flags).select_from(current_jobs).where(
            j.id == job_id, s.mode == settings.data_mode,
        )
    ).mappings().one_or_none()
    if row is None:
        return None
    posting = card(
        connection, row, owner, criteria.graduation_year, epoch(settings.search_time()),
        settings.freshness_hours, settings.verification_threshold,
    )
    reasons = []
    for key in conditions:
        if not row[f"passes_{key}"]:
            message, field = REASONS[key]
            if key == "eligibility" and "eligibility" in posting["unknowns"]:
                message = "The employer does not specify accepted graduation years."
            reasons.append({
                "id": key, "message": message,
                "evidence": [span for span in posting["evidence"] if span["field"] == field],
            })
    return {"job_id": job_id, "eligible": not reasons, "reasons": reasons}
