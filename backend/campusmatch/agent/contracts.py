from typing import Annotated, Literal, Union
from uuid import UUID

from pydantic import Discriminator, Field, Tag, ValidationError, model_validator

from campusmatch.search.contracts import Criteria, Input, Location, MinimumPay

ListField = Literal["locations", "required_skills", "preferred_skills"]
ScalarField = Literal[
    "role", "graduation_year", "pay_policy", "minimum_pay", "explicit_eligibility"
]
Role = Literal[
    "backend", "frontend", "data", "mobile", "security", "fullstack", "other"
]
PayPolicy = Literal["any", "confirmed_paid", "unpaid"]
Fact = Literal["pay", "location", "eligibility", "skills"]
EmployerQuoteField = Literal[
    "pay", "location", "eligibility", "skills", "experience", "relocation"
]
BoardField = Literal[
    "workplace_type",
    "location",
    "country",
    "all_locations",
    "commitment",
    "team",
    "department",
    "salary_range",
    "created_at",
    "company_name",
]


class SetLocations(Input):
    op: Literal["set", "replace"]
    field: Literal["locations"]
    value: list[Location] = Field(max_length=20)


class SetSkills(Input):
    op: Literal["set", "replace"]
    field: Literal["required_skills", "preferred_skills"]
    value: list[str] = Field(max_length=20)


class SetRole(Input):
    op: Literal["set"]
    field: Literal["role"]
    value: Role


class SetYear(Input):
    op: Literal["set"]
    field: Literal["graduation_year"]
    value: int = Field(ge=2000, le=2100)


class SetPay(Input):
    op: Literal["set"]
    field: Literal["pay_policy"]
    value: PayPolicy


class SetMinimum(Input):
    op: Literal["set"]
    field: Literal["minimum_pay"]
    value: MinimumPay


class SetExplicit(Input):
    op: Literal["set"]
    field: Literal["explicit_eligibility"]
    value: bool


class AddLocation(Input):
    op: Literal["add"]
    field: Literal["locations"]
    value: Location


class AddSkill(Input):
    op: Literal["add"]
    field: Literal["required_skills", "preferred_skills"]
    value: str


class Clear(Input):
    op: Literal["clear"]
    field: Literal[
        "locations",
        "required_skills",
        "preferred_skills",
        "role",
        "graduation_year",
        "pay_policy",
        "minimum_pay",
        "explicit_eligibility",
    ]


def patch_kind(value):
    operation = value.get("op") if isinstance(value, dict) else value.op
    field = value.get("field") if isinstance(value, dict) else value.field
    if operation == "clear":
        return "clear"
    if operation == "replace":
        operation = "set"
    if field in {"required_skills", "preferred_skills"}:
        field = "skills"
    return f"{operation}:{field}"


Patch = Annotated[
    Union[
        Annotated[SetLocations, Tag("set:locations")],
        Annotated[SetSkills, Tag("set:skills")],
        Annotated[SetRole, Tag("set:role")],
        Annotated[SetYear, Tag("set:graduation_year")],
        Annotated[SetPay, Tag("set:pay_policy")],
        Annotated[SetMinimum, Tag("set:minimum_pay")],
        Annotated[SetExplicit, Tag("set:explicit_eligibility")],
        Annotated[AddLocation, Tag("add:locations")],
        Annotated[AddSkill, Tag("add:skills")],
        Annotated[Clear, Tag("clear")],
    ],
    Discriminator(patch_kind),
]


class SearchAction(Input):
    query: str | None = Field(default=None, max_length=200)
    patch: list[Patch] = Field(default_factory=list, max_length=20)


class Reference(Input):
    turn_id: UUID | None = None
    position: int = Field(ge=1, le=50)


class CompareAction(Input):
    references: list[Reference] = Field(min_length=2, max_length=3)
    fields: list[Fact] = Field(
        default_factory=lambda: ["pay", "location", "eligibility", "skills"],
        min_length=1,
        max_length=4,
    )


class ClarifyAction(Input):
    topic: Literal["salary_unit", "contradiction", "graduation_year", "search_criteria"]


CLARIFICATIONS = {
    "salary_unit": "What currency and pay period should I use for your minimum, for example INR per month?",
    "contradiction": "Which of the conflicting requirements should I keep?",
    "graduation_year": "Which graduation year should employers explicitly accept?",
    "search_criteria": "What would you like to search for or change?",
}

TOOLS = {
    "search_jobs": SearchAction,
    "get_job_details": Reference,
    "compare_jobs": CompareAction,
    "clarify": ClarifyAction,
}


class Clarification(Exception):
    pass


def merge(criteria, action):
    current = criteria.model_dump()
    defaults = Criteria().model_dump()
    if action.query is not None:
        current["query"] = action.query
    seen = {}
    for patch in action.patch:
        field = patch.field
        data = patch.model_dump()
        if field in seen and (
            patch.op == "clear"
            or seen[field] == "clear"
            or (
                patch.op != "add"
                and seen[field] != "add"
                and current[field] != data.get("value")
            )
        ):
            raise Clarification(CLARIFICATIONS["contradiction"])
        seen[field] = patch.op
        if patch.op == "clear":
            current[field] = defaults[field]
            if field == "pay_policy" and not any(
                p.field == "minimum_pay" for p in action.patch
            ):
                current["minimum_pay"] = None
            if field == "graduation_year" and not any(
                p.field == "explicit_eligibility" for p in action.patch
            ):
                current["explicit_eligibility"] = False
        elif patch.op == "add":
            if data["value"] not in current[field]:
                current[field].append(data["value"])
        else:
            current[field] = data["value"]
    try:
        return Criteria.model_validate(current)
    except ValidationError as error:
        if current["explicit_eligibility"] and current["graduation_year"] is None:
            raise Clarification(CLARIFICATIONS["graduation_year"]) from error
        raise Clarification(CLARIFICATIONS["contradiction"]) from error


class Claim(Input):
    job_id: str
    revision: int = Field(ge=1)
    source_kind: Literal["employer_quote", "employer_board_field"] = "employer_quote"
    field: EmployerQuoteField | BoardField
    quote: str


    @model_validator(mode="after")
    def field_matches_source(self):
        if self.source_kind == "employer_quote" and self.field not in EmployerQuoteField.__args__:
            raise ValueError("Employer quotes must cite quote-backed facts")
        if self.source_kind == "employer_board_field" and self.field not in BoardField.__args__:
            raise ValueError("Board-field claims must cite a board field")
        return self


class FinalAnswer(Input):
    claims: list[Claim] = Field(default_factory=list, max_length=8)


def verified_claims(payload, cards):
    answer = FinalAnswer.model_validate_json(payload)
    available = {
        (
            c["id"],
            c["revision"],
            span.get("source_kind", "employer_quote"),
            span["field"],
            span["quote"],
        )
        for c in cards
        for span in c["evidence"]
    }
    available.update(
        (
            card["id"],
            card["revision"],
            "employer_board_field",
            field["field"],
            board_field_quote(field["value"]),
        )
        for card in cards
        for field in card.get("board_fields", [])
    )
    if any(
        (
            c.job_id,
            c.revision,
            c.source_kind,
            c.field,
            c.quote,
        )
        not in available
        for c in answer.claims
    ):
        raise ValueError("Unsupported source claim")
    return answer


def board_field_quote(value):
    if isinstance(value, list):
        return ", ".join(map(str, value))
    if isinstance(value, dict):
        import json

        return json.dumps(value, sort_keys=True, ensure_ascii=False)
    return "" if value is None else str(value)


class SourceSpan(Input):
    field: EmployerQuoteField
    quote: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    source_kind: Literal["employer_quote"] = "employer_quote"


class BoardFieldSpan(Input):
    field: BoardField
    label: str
    value: dict | list | str | int | float | bool | None
    source_kind: Literal["employer_board_field"] = "employer_board_field"


class ToolCard(Input):
    id: str
    revision: int = Field(ge=1)
    title: str
    company: str
    status: Literal["open", "closed", "unverified"]
    pay: str
    eligibility: str
    locations: list[dict[Literal["mode", "place"], str]]
    skills: list[str]
    unknowns: list[str]
    evidence: list[SourceSpan]
    board_fields: list[BoardFieldSpan]

    @classmethod
    def from_card(cls, card):
        return cls.model_validate(
            {key: card[key] for key in cls.model_fields}
        ).model_dump()
