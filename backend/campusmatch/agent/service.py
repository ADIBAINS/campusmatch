from dataclasses import dataclass, field

from sqlalchemy import select

from campusmatch.agent.contracts import CLARIFICATIONS, Clarification, ToolCard, merge
from campusmatch.db.schema import turns
from campusmatch.search.repository import job_details
from campusmatch.search.service import search


class MissingReference(Exception):
    pass


@dataclass
class Result:
    operation: str
    state: object
    cards: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    reference: dict | None = None
    compared_fields: list = field(default_factory=list)
    clarification: str | None = None
    ranking: dict = field(default_factory=dict)
    patch: list = field(default_factory=list)

    def tool_payload(self):
        return {
            "operation": self.operation,
            "cards": [ToolCard.from_card(card) for card in self.cards[:12]],
            "reference": self.reference,
            "fields": self.compared_fields,
            "clarification": self.clarification,
        }

    def rendered(self):
        if self.clarification:
            return self.clarification
        if self.operation == "get_job_details":
            selected = self.cards[0]
            label = {
                "open": "Open as of the last verification.",
                "closed": "This posting is now closed.",
                "unverified": "The posting has not been verified recently.",
            }[selected["status"]]
            answer = f"{selected['title']} at {selected['company']}. {label} {selected['eligibility']}."
            source = next(
                (
                    span["quote"]
                    for span in selected["evidence"]
                    if span["field"] == "location"
                ),
                None,
            )
            board_location = next(
                (
                    field
                    for field in selected["board_fields"]
                    if field["field"] == "location"
                ),
                None,
            )
            if board_location:
                value = board_location["value"]
                if isinstance(value, list):
                    value = ", ".join(map(str, value))
                return f"{answer} Employer board field — {board_location['label']}: {value}."
            return f"{answer} Employer quote: “{source}”." if source else answer
        if self.operation == "compare_jobs":
            return "Compare the employer facts and evidence for these postings."
        count = len(self.cards)
        if self.state.career_stage != "internship":
            if count == 0:
                return "No roles match these filters. Change a requirement to broaden the search."
            return f"Found {count} matching {'role' if count == 1 else 'roles'}."
        if count == 0:
            return "No internships match these filters. Change a requirement to broaden the search."
        if count == 1:
            return "Found 1 matching internship."
        return f"Found {count} matching internships."


def conversation_history(connection, conversation_id):
    rows = (
        connection.execute(
            select(turns.c.id, turns.c.version, turns.c.displayed)
            .where(
                turns.c.conversation_id == conversation_id,
                turns.c.version.is_not(None),
            )
            .order_by(turns.c.version)
        )
        .mappings()
        .all()
    )
    return list(rows)


def resolve(history, ref):
    chosen = next(
        (
            turn
            for turn in reversed(history)
            if turn["displayed"] is not None
            and (ref.turn_id is None or str(ref.turn_id) == turn["id"])
        ),
        None,
    )
    if chosen is None or ref.position > len(chosen["displayed"]):
        raise MissingReference()
    return {
        "turn_id": chosen["id"],
        "position": ref.position,
        "job_id": chosen["displayed"][ref.position - 1],
    }


def run_tool(engine, settings, owner, history, criteria, operation, args):
    if operation == "clarify":
        return Result(operation, criteria, clarification=CLARIFICATIONS[args.topic])
    if operation == "search_jobs":
        try:
            updated = merge(criteria, args)
        except Clarification as error:
            return Result("clarify", criteria, clarification=str(error))
        with engine.connect() as connection:
            cards, ranks, warnings = search(connection, settings, owner, updated)
        return Result(
            operation,
            updated,
            cards,
            warnings,
            ranking=ranks,
            patch=[p.model_dump() for p in args.patch],
        )

    refs = [args] if operation == "get_job_details" else args.references
    references = [resolve(history, ref) for ref in refs]
    if len({reference["job_id"] for reference in references}) != len(references):
        return Result(
            "clarify",
            criteria,
            clarification="Which different results would you like to compare?",
        )
    with engine.connect() as connection:
        cards = [
            job_details(
                connection, settings, owner, ref["job_id"], criteria.graduation_year
            )
            for ref in references
        ]
    if any(card is None for card in cards):
        raise MissingReference()
    return Result(
        operation,
        criteria,
        cards,
        reference=references[0],
        compared_fields=args.fields if operation == "compare_jobs" else [],
    )


def recheck_result(connection, settings, owner, result):
    if result.operation == "clarify":
        return
    if result.operation == "search_jobs":
        from campusmatch.search.repository import eligible, j

        if not result.cards:
            return
        visible = (
            connection.execute(
                eligible(settings, owner, result.state).where(
                    j.id.in_([card["id"] for card in result.cards]),
                )
            )
            .mappings()
            .all()
        )
        revisions = {row["id"]: row["revision"] for row in visible}
        result.cards = [
            card
            for card in result.cards
            if revisions.get(card["id"]) == card["revision"]
        ]
    else:
        result.cards = [
            job_details(
                connection, settings, owner, card["id"], result.state.graduation_year
            )
            for card in result.cards
        ]
        if any(card is None for card in result.cards):
            raise MissingReference()
