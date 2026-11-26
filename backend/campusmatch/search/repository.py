import re
from urllib.parse import urlsplit

from sqlalchemy import and_, case, exists, func, literal_column, or_, select

from campusmatch.db.core import epoch, utc
from campusmatch.db.schema import (
    eligibility,
    evidence,
    feedback,
    jobs,
    locations,
    revisions,
    skills,
    sources,
)
from campusmatch.search.contracts import INDIA_CITIES, NCR, SKILL_TOKENS, role_family, skill_id
from campusmatch.search.verification import evaluate as evaluate_verification

j, r, s = jobs.c, revisions.c, sources.c
current_jobs = jobs.join(
    revisions, and_(j.id == r.job_id, j.current_revision == r.revision)
).join(sources, j.source_id == s.id)
columns = (
    j.id,
    j.active,
    j.last_seen,
    j.first_seen,
    j.source_id,
    s.mode.label("source_mode"),
    s.enabled,
    *(
        column
        for column in revisions.c
        if column.name not in {"job_id", "search_vector"}
    ),
)


def revision_match(table):
    return and_(table.c.job_id == j.id, table.c.revision == r.revision)


def is_fresh(settings):
    return (
        j.last_seen >= epoch(settings.search_time()) - settings.freshness_hours * 3600
    )


def graduation_allowed(criteria):
    if criteria.graduation_year is None:
        return True
    rules = select(1).select_from(eligibility).where(revision_match(eligibility))
    allowed = rules.where(eligibility.c.allowed.is_(True))
    matched = allowed.where(eligibility.c.year == criteria.graduation_year).exists()
    denied = rules.where(
        eligibility.c.year == criteria.graduation_year,
        eligibility.c.allowed.is_(False),
    ).exists()
    return ~denied & (matched if criteria.explicit_eligibility else or_(matched, ~allowed.exists()))


def internship_only():
    return r.job_type == "internship"


def career_allowed(criteria):
    if criteria.career_stage == "any":
        return True
    if criteria.career_stage == "internship":
        return internship_only()
    graduate = (r.job_type != "internship") & (r.seniority == "graduate")
    junior = (r.job_type != "internship") & (r.seniority.in_(("graduate", "junior")))
    if criteria.career_stage == "graduate":
        return graduate
    if criteria.career_stage == "junior":
        return junior
    return internship_only() | junior


def placement_allowed(placement):
    def place(mode, places):
        return exists(select(1).select_from(locations).where(
            revision_match(locations), locations.c.mode == mode, locations.c.place.in_(places),
        ))

    workplace = func.coalesce(func.lower(r.board_fields["workplace_type"].as_string()), "")
    if placement == "hybrid":
        return workplace == "hybrid"
    if placement == "onsite":
        return workplace.in_(("onsite", "on-site"))
    if placement == "remote":
        # Remote work and applicant geography are separate claims. A board can
        # establish the first without establishing any country or worldwide scope.
        indexed_remote = exists(select(1).select_from(locations).where(
            revision_match(locations), locations.c.mode == "remote",
        ))
        board_location = func.lower(func.trim(r.board_fields["location"].as_string()))
        single_remote_location = and_(
            ~board_location.contains(";"), ~board_location.contains("hybrid"),
            ~board_location.contains("onsite"), ~board_location.contains("on-site"),
            or_(board_location.like("remote,%"), board_location.like("remote - %"),
                board_location.like("remote (%"), board_location.like("remote: %")),
        )
        return workplace.not_in(("hybrid", "onsite", "on-site")) & or_(
            indexed_remote, workplace == "remote", board_location.in_(("remote", "work from home")),
            single_remote_location,
        )

    alternatives = {
        "india_onsite": place("office", (*INDIA_CITIES, "India", "Delhi NCR")),
        "india_remote": place("remote", ("IN",)),
        "worldwide": place("remote", ("WORLD",)),
        "relocation": exists(select(1).select_from(evidence).where(
            revision_match(evidence), evidence.c.field == "relocation",
        )),
    }
    match = or_(*alternatives.values()) if placement == "accessible" else alternatives[placement]
    # Preserve the old placement gate while keeping classifier output out of quote evidence.
    technical = r.technical_status == "technical"
    return match & technical


def eligibility_conditions(settings, owner, criteria):
    conditions = {
        "closed": j.active.is_(True),
        "source_disabled": s.enabled.is_(True),
        "job_type": career_allowed(criteria),
        "eligibility": graduation_allowed(criteria),
        "stale": is_fresh(settings),
    }
    if criteria.placement:
        conditions["placement"] = placement_allowed(criteria.placement)
    if criteria.role:
        conditions["role"] = r.role == criteria.role
    if criteria.locations:
        choices = []
        for location in criteria.locations:
            if location.mode == "office":
                places = (*NCR, "Delhi NCR") if location.city == "Delhi NCR" else (location.city,)
                choices.append(
                    and_(
                        locations.c.mode == "office",
                        func.lower(locations.c.place).in_([place.lower() for place in places]),
                    )
                )
            else:
                choices.append(
                    and_(
                        locations.c.mode == "remote",
                        locations.c.place.in_((location.country, "WORLD")),
                    )
                )
        conditions["location"] = exists(
            select(1).select_from(locations).where(revision_match(locations), or_(*choices))
        )
    if criteria.minimum_pay:
        minimum = criteria.minimum_pay
        conditions["minimum_pay"] = and_(
            r.pay_status == "paid", r.currency == minimum.currency,
            r.period == minimum.period, r.pay_min >= minimum.amount,
        )
    elif criteria.pay_policy in {"confirmed_paid", "unpaid"}:
        conditions["pay"] = r.pay_status == (
            "paid" if criteria.pay_policy == "confirmed_paid" else "unpaid"
        )
    if criteria.required_skills:
        conditions["skills"] = and_(*(
            exists(
                select(1).select_from(skills).where(
                    revision_match(skills), skills.c.skill == skill
                )
            )
            for skill in criteria.required_skills
        ))
    if owner:
        conditions["hidden"] = ~exists(
            select(1).select_from(feedback).where(
                feedback.c.owner == owner, feedback.c.job_id == j.id,
                feedback.c.state == "hidden",
            )
        )
    return conditions


def eligible(settings, owner, criteria):
    conditions = eligibility_conditions(settings, owner, criteria)
    return select(*columns).select_from(current_jobs).where(
        s.mode == settings.data_mode, *conditions.values()
    )


def eligible_count(connection, settings, owner, criteria, *, lexical=False):
    candidates = eligible(settings, owner, criteria).with_only_columns(j.id)
    if lexical:
        candidates = keyword_query(candidates, criteria, connection.dialect.name).limit(None)
    return connection.scalar(
        select(func.count()).select_from(candidates.order_by(None).subquery())
    )


def keyword_query(base, criteria, dialect):
    if not criteria.query:
        return base.order_by(j.id).limit(50)
    original = criteria.query.casefold().split()
    words = [
        SKILL_TOKENS.get(skill_id(token), skill_id(token))
        if token in SKILL_TOKENS or token in {"golang", "postgres"}
        else token
        for token in original
    ]
    phrase = " ".join(words)
    family = role_family(phrase)
    has_taxonomy_terms = family is not None and all(
        role_family(word) == family
        or word
        in {
            "intern",
            "internship",
            "internships",
            "engineering",
            "engineer",
            "developer",
        }
        for word in words
    )
    if dialect == "postgresql":
        config = literal_column("'english'::regconfig")
        tsquery = func.plainto_tsquery(config, phrase)
        matches = r.search_vector.bool_op("@@")(tsquery)
        score = func.ts_rank_cd(r.search_vector, tsquery)
    else:
        title = func.lower(r.title)
        body = func.lower(r.text)
        aliases = " " + r.search_aliases + " "
        expressions = []
        score = 0
        for word in words:
            term = (
                word.rstrip("s") if word in {"internships", "interns", "apis"} else word
            )
            title_match = title.contains(term, autoescape=True)
            body_match = body.contains(term, autoescape=True)
            alias_match = aliases.contains(f" {term} ", autoescape=True)
            if word in SKILL_TOKENS.values():
                expressions.append(alias_match)
            else:
                expressions.append(
                    or_(title_match, body_match, alias_match, r.role == term)
                )
            score = score + case(
                (title_match, 4), (alias_match, 3), (body_match, 1), else_=0
            )
        matches = and_(*expressions)
    if has_taxonomy_terms:
        matches = or_(matches, r.role == family)
    return base.where(matches).order_by(score.desc(), j.id).limit(50)


def safe_url(value):
    try:
        parsed = urlsplit(value)
        if (
            parsed.scheme == "https"
            and parsed.hostname
            and not parsed.username
            and not parsed.password
        ):
            return value
    except ValueError:
        pass
    return None


def requirement_statements(description, evidence_rows, has_rules):
    results = []
    for line in description.splitlines():
        statement = line.strip()
        if not statement or not re.search(
            r"\b(?:degree|bachelor|master|graduate|graduat|batch|pass[ -]?out|eligible|eligibility|student)\b",
            statement,
            re.IGNORECASE,
        ):
            continue
        is_graduation_statement = re.search(
            r"\b(?:graduate|graduat|batch|pass[ -]?out|class of)\b",
            statement,
            re.IGNORECASE,
        )
        interpreted = bool(
            is_graduation_statement
            and has_rules
            and any(
                span["field"] == "eligibility"
                and statement.casefold() in span["quote"].casefold()
                for span in evidence_rows
            )
        )
        results.append(
            {
                "text": statement,
                "interpreted": interpreted,
                "message": None
                if interpreted
                else "CampusMatch couldn't interpret this requirement.",
            }
        )
    return results


def card(
    connection, row, owner=None, year=None, search_now=None, freshness_hours=48,
    verification_threshold=50, include_details=False, old_posting_warning_days=180,
):
    job_id, revision = row["id"], row["revision"]

    def facts(table):
        return (
            connection.execute(
                select(table)
                .where(table.c.job_id == job_id, table.c.revision == revision)
                .order_by(*table.primary_key.columns)
            )
            .mappings()
            .all()
        )

    places = [{"mode": p["mode"], "place": p["place"]} for p in facts(locations)]
    rules = facts(eligibility)
    allowed = sorted(p["year"] for p in rules if p["allowed"])
    denied = sorted(p["year"] for p in rules if not p["allowed"])
    if year is not None and (year in denied or (allowed and year not in allowed)):
        graduation = f"Employer criteria exclude {year}"
    elif allowed:
        graduation = "Graduation years accepted " + ", ".join(map(str, allowed))
    elif denied:
        graduation = "Graduation years excluded " + ", ".join(map(str, denied))
    else:
        graduation = "Graduation rule unspecified"
    if row["pay_min"] is not None:
        amount = f"{row['pay_min']:,}"
        if row["pay_max"] and row["pay_max"] != row["pay_min"]:
            amount += f"–{row['pay_max']:,}"
        prefix = "₹" if row["currency"] == "INR" else f"{row['currency']} "
        pay = f"{prefix}{amount} / {row['period']}"
    else:
        pay = {
            "paid": "Paid · amount undisclosed",
            "unpaid": "Unpaid",
            "unknown": "Pay undisclosed",
        }[row["pay_status"]]
    decision = (
        connection.scalar(
            select(feedback.c.state).where(
                feedback.c.owner == owner,
                feedback.c.job_id == job_id,
            )
        )
        if owner
        else None
    )
    status = "open" if row["active"] else "closed"
    if row["active"] and (
        not row["enabled"]
        or (
            search_now is not None
            and row["last_seen"] < search_now - freshness_hours * 3600
        )
    ):
        status = "unverified"
    employer_quotes = [
        {
            "source_kind": span["source_kind"],
            **{k: span[k] for k in ("field", "quote", "start", "end")},
        }
        for span in connection.execute(
            select(evidence)
            .where(
                evidence.c.job_id == job_id,
                evidence.c.revision == revision,
                evidence.c.source_kind == "employer_quote",
            )
            .order_by(*evidence.primary_key.columns)
        ).mappings()
    ]
    board_field_values = []
    for field, value in (row["board_fields"] or {}).items():
        if value in (None, "", [], {}):
            continue
        if field == "created_at" and row["source_created_at"] is not None:
            continue
        board_field_values.append(
            {
                "source_kind": "employer_board_field",
                "field": field,
                "label": {
                    "workplace_type": "Workplace type",
                    "location": "Location",
                    "country": "Country",
                    "all_locations": "All locations",
                    "commitment": "Commitment",
                    "team": "Team",
                    "department": "Department",
                    "salary_range": "Pay range",
                    "created_at": "Created on employer's board",
                    "published_at": "Last published on employer's board",
                    "company_name": "Company name",
                }.get(field, field.replace("_", " ").title()),
                "value": value,
                "message": (
                    "CampusMatch couldn't interpret this board date."
                    if field == "created_at" and row["source_created_at"] is None
                    else None
                ),
            }
        )
    result = {
        **evaluate_verification(
            connection, row, search_now if search_now is not None else epoch(),
            freshness_hours=freshness_hours, threshold=verification_threshold,
        ),
        "id": job_id,
        "revision": revision,
        "title": row["title"],
        "company": row["company"],
        "status": status,
        "role": row["role"],
        "source_mode": row["source_mode"],
        "career_stage": "internship" if row["job_type"] == "internship" else row["seniority"],
        "classification": {
            "role": row["role"],
            "seniority": row["seniority"],
            "technical_discipline": row["technical_status"],
        },
        "pay": pay,
        "pay_status": row["pay_status"],
        "pay_min": row["pay_min"],
        "pay_max": row["pay_max"],
        "currency": row["currency"],
        "period": row["period"],
        "locations": places,
        "eligibility": graduation,
        "years": allowed,
        "denied_years": denied,
        "skills": sorted(p["skill"] for p in facts(skills)),
        "board_fields": board_field_values,
        "unknowns": [
            field
            for field, missing in (
                ("eligibility", not rules),
                ("pay", row["pay_status"] == "unknown"),
                ("pay_amount", row["pay_min"] is None and row["pay_status"] == "paid"),
                ("location", not places),
            )
            if missing
        ],
        "last_verified": utc(row["last_seen"]),
        "url": safe_url(row["url"]),
        "feedback": decision,
        "evidence": employer_quotes,
    }
    if include_details:
        # Older revisions may contain synthesized text without retained source
        # provenance.
        description = row["text"] if row["source_fields"] is not None else None
        age_days = (
            max(0, (search_now - row["source_created_at"]) // 86400)
            if row["source_created_at"] is not None and search_now is not None
            else None
        )
        result.update(
            description=description,
            created_on_board=(
                utc(row["source_created_at"])
                if row["source_created_at"] is not None
                else None
            ),
            first_seen=utc(row["first_seen"]),
            last_checked=utc(row["last_seen"]),
            old_posting_warning=(
                {
                    "age_days": age_days,
                    "threshold_days": old_posting_warning_days,
                    "message": (
                        f"This posting is over {old_posting_warning_days} days old. "
                        "Check the employer listing for current details."
                    ),
                }
                if age_days is not None and age_days > old_posting_warning_days
                else None
            ),
            stated_requirements=requirement_statements(
                description or "", employer_quotes, bool(allowed or denied)
            ),
        )
    return result


def job_details(connection, settings, owner, job_id, year=None, include_description=False):
    row = (
        connection.execute(
            select(*columns)
            .select_from(current_jobs)
            .where(
                j.id == job_id,
                s.mode == settings.data_mode,
            )
        )
        .mappings()
        .one_or_none()
    )
    return (
        card(
            connection,
            row,
            owner,
            year,
            epoch(settings.search_time()),
            settings.freshness_hours,
            settings.verification_threshold,
            include_description,
            settings.old_posting_warning_days,
        )
        if row
        else None
    )
