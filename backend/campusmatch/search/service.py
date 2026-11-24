import re

from sqlalchemy import Float, and_, bindparam, cast, select

from campusmatch.db.core import epoch
from campusmatch.db.schema import Vector, embeddings, feedback, skills
from campusmatch.ingest.store import MODEL_KEY
from campusmatch.search.contracts import SKILL_ALIASES, SKILL_TOKENS
from campusmatch.search.encoder import checked, cosine_distance, make_query_vector
from campusmatch.search.repository import card, eligible, j, keyword_query, r
from campusmatch.search.reranker import local_reranker, rerank_candidates

CANDIDATES = 50
RRF_K = 60
REASON_BONUS = 0.08
MMR_DEPTH = 5
MMR_RELEVANCE = 0.7
WORDS = re.compile(r"\b\w{3,}\b")
EXACT_SKILLS = set(SKILL_TOKENS) | SKILL_ALIASES.keys() | {
    "go", "sql", "postgresql", "python", "java", "typescript", "javascript",
}


def serving_ranker(settings, criteria):
    if settings.ranker != "auto":
        return settings.ranker
    if (
        settings.data_mode == "live" and settings.embedding_mode == "local"
        and criteria.query.casefold() not in EXACT_SKILLS
    ):
        return "hybrid"
    return "keyword"


def diversify(order, rows, scores):
    """Apply MMR to the first page while retaining every eligible candidate."""
    tokens = {
        job_id: (
            set(WORDS.findall(rows[job_id]["title"].casefold())),
            set(WORDS.findall(rows[job_id]["text"].casefold())),
        )
        for job_id in order
    }

    def overlap(left, right):
        return len(left & right) / len(left | right) if left or right else 0.0

    def similarity(left_id, right_id):
        left_title, left_body = tokens[left_id]
        right_title, right_body = tokens[right_id]
        return 0.6 * overlap(left_title, right_title) + 0.4 * overlap(left_body, right_body)

    remaining = list(order)
    selected = []
    for _ in range(min(MMR_DEPTH, len(remaining))):
        def marginal(job_id):
            redundancy = max((similarity(job_id, prior) for prior in selected), default=0.0)
            return (-MMR_RELEVANCE * scores[job_id] + (1 - MMR_RELEVANCE) * redundancy, job_id)

        best = min(remaining, key=marginal)
        remaining.remove(best)
        selected.append(best)
    return selected + remaining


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


def rank(
    connection, settings, owner, criteria, query_vector=None, *, model_key=MODEL_KEY
):
    base = eligible(settings, owner, criteria)
    variant = serving_ranker(settings, criteria)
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
            if variant != "personalized":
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
    if variant in {"hybrid", "personalized", "cross_encoder"}:
        preference_scores(
            connection, settings, owner if variant == "personalized" else None,
            criteria, list(all_rows.values()), scores
        )
    order = sorted(all_rows, key=lambda identifier: (-scores[identifier], identifier))
    order = order[:CANDIDATES]
    if variant == "personalized":
        order = diversify(order, all_rows, scores)
    for identifier in scores:
        trace[identifier]["final_score"] = scores[identifier]
    for position, identifier in enumerate(order, 1):
        trace[identifier]["final_rank"] = position
    ranked = [all_rows[identifier] for identifier in order]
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
            connection, row, owner, criteria.graduation_year, epoch(settings.search_time()),
            settings.freshness_hours, settings.verification_threshold,
        )
        for row in rows
        if revisions.get(row["id"]) == row["revision"]
    ]
    return cards, ranks, warnings
