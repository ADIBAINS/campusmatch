from sqlalchemy import Float, and_, bindparam, cast, select

from campusmatch.db.core import epoch
from campusmatch.db.schema import Vector, embeddings, feedback, skills
from campusmatch.ingest.store import MODEL_KEY
from campusmatch.search.encoder import checked, cosine_distance, make_query_vector
from campusmatch.search.repository import card, eligible, j, keyword_query, r
from campusmatch.search.reranker import local_reranker, rerank_candidates

CANDIDATES = 50
RRF_K = 60
REASON_BONUS = 0.08


def vector_rows(connection, base, query_vector, key=MODEL_KEY):
    em = embeddings.c
    query = base.join(
        embeddings, and_(em.job_id == j.id, em.revision == r.revision, em.model == key)
    )
    if connection.dialect.name == "postgresql":
        parameter = bindparam("query_embedding", query_vector, type_=Vector())
        distance = em.vector.op("<=>", return_type=Float)(cast(parameter, Vector()))
        return (
            connection.execute(query.order_by(distance, j.id).limit(CANDIDATES))
            .mappings()
            .all()
        )
    candidates = (
        connection.execute(query.add_columns(em.vector.label("candidate_vector")))
        .mappings()
        .all()
    )
    return sorted(
        candidates,
        key=lambda row: (
            cosine_distance(query_vector, row["candidate_vector"]),
            row["id"],
        ),
    )[:CANDIDATES]


def preference_scores(connection, settings, owner, criteria, rows, scores):
    skill_sets = {}
    if criteria.preferred_skills:
        by_revision = {(row["id"], row["revision"]) for row in rows}
        for row in connection.execute(
            select(skills).where(
                skills.c.job_id.in_([row["id"] for row in rows]),
                skills.c.skill.in_(criteria.preferred_skills),
            )
        ):
            if (row.job_id, row.revision) in by_revision:
                skill_sets[row.job_id] = skill_sets.get(row.job_id, 0) + 1
    junior_preference = bool(
        settings.reason_rerank
        and owner
        and connection.scalar(
            select(feedback.c.job_id)
            .where(
                feedback.c.owner == owner,
                feedback.c.state == "hidden",
                feedback.c.reason == "too_senior",
            )
            .limit(1)
        )
    )
    maximum = max(scores.values(), default=1)
    for row in rows:
        identifier = row["id"]
        score = scores[identifier] / maximum
        if criteria.preferred_skills:
            coverage = skill_sets.get(identifier, 0) / len(criteria.preferred_skills)
            score = (
                settings.fusion_weight * score + (1 - settings.fusion_weight) * coverage
            )
        if junior_preference:
            score += {
                "junior": REASON_BONUS,
                "intern": REASON_BONUS,
                "advanced": -REASON_BONUS,
            }.get(row["seniority"], 0)
        scores[identifier] = score
    return scores


def diversify(rows, scores):
    """MMR over the first five positions using title and description word overlap."""
    remaining = list(rows)
    selected = []
    words = {
        row["id"]: set((row["title"] + " " + row["text"]).casefold().split())
        for row in rows
    }
    while remaining and len(selected) < 5:

        def utility(row):
            tokens = words[row["id"]]
            similarity = max(
                (
                    len(tokens & words[other["id"]])
                    / max(1, len(tokens | words[other["id"]]))
                    for other in selected
                ),
                default=0,
            )
            return 0.85 * scores[row["id"]] - 0.15 * similarity

        best = max(remaining, key=utility)
        selected.append(best)
        remaining.remove(best)
    return selected + remaining


def rank(
    connection, settings, owner, criteria, query_vector=None, *, model_key=MODEL_KEY
):
    base = eligible(settings, owner, criteria)
    variant = settings.ranker
    warnings = []
    if variant != "keyword" and criteria.query:
        if query_vector is None:
            query_vector = make_query_vector(settings, criteria.query)
        elif query_vector is not None:
            query_vector = checked(query_vector)
        vector = (
            vector_rows(connection, base, query_vector, model_key)
            if query_vector is not None
            else []
        )
        if not vector:
            warnings.append(
                "Semantic results unavailable for this search. Showing keyword results."
            )
            variant = "keyword"
    else:
        vector = []
    keyword = (
        []
        if variant == "vector" and vector
        else connection.execute(keyword_query(base, criteria, connection.dialect.name))
        .mappings()
        .all()
    )
    trace = {}
    all_rows = {}
    for branch, rows in (("keyword", keyword), ("vector", vector)):
        for position, row in enumerate(rows, 1):
            identifier = row["id"]
            entry = trace.setdefault(
                identifier,
                {"keyword_rank": None, "vector_rank": None, "fusion_score": 0.0},
            )
            entry[f"{branch}_rank"] = position
            entry["fusion_score"] += 1 / (RRF_K + position)
            all_rows[identifier] = row
    if variant == "keyword" or (not criteria.query and variant != "personalized"):
        for entry in trace.values():
            entry["final_score"] = entry["fusion_score"]
        return keyword, trace, warnings
    scores = {identifier: entry["fusion_score"] for identifier, entry in trace.items()}
    if variant == "personalized":
        preference_scores(
            connection, settings, owner, criteria, list(all_rows.values()), scores
        )
    order = sorted(all_rows, key=lambda identifier: (-scores[identifier], identifier))
    for identifier in order:
        trace[identifier]["final_score"] = scores[identifier]
    ranked = [all_rows[identifier] for identifier in order[:CANDIDATES]]
    if variant == "personalized" and settings.diversify_results:
        ranked = diversify(ranked, scores)
    if variant == "cross_encoder" and ranked:
        reranker = local_reranker(settings.model_cache)
        if reranker:
            try:
                ranked, cross_scores = rerank_candidates(
                    criteria.query, ranked, reranker
                )
                for index, row in enumerate(ranked, 1):
                    trace[row["id"]].update(
                        cross_score=cross_scores.get(row["id"]), final_rank=index
                    )
            except (ValueError, RuntimeError, OSError):
                reranker = None
        if reranker is None:
            warnings.append("Cross-encoder unavailable. Showing hybrid results.")
    return ranked, trace, warnings


def search(
    connection, settings, owner, criteria, query_vector=None, *, model_key=MODEL_KEY
):
    rows, ranks, warnings = rank(
        connection, settings, owner, criteria, query_vector, model_key=model_key
    )
    if not rows:
        return [], ranks, warnings
    visible = connection.execute(
        eligible(settings, owner, criteria).where(
            j.id.in_([row["id"] for row in rows]),
        )
    ).mappings()
    revisions = {row["id"]: row["revision"] for row in visible}
    cards = [
        card(
            connection,
            row,
            owner,
            criteria.graduation_year,
            epoch(settings.search_time()),
            settings.freshness_hours,
        )
        for row in rows
        if revisions.get(row["id"]) == row["revision"]
    ]
    if settings.data_mode == "live":
        for item in cards[:5]:
            if item["verification_status"] != "verified":
                warnings.append(
                    f"{item['title']} · {item['verification_status']}: "
                    + ", ".join(item["verification_reasons"])
                )
    return cards, ranks, warnings
