"""Deterministic demo grammar. The UI labels it as scripted."""

import re

from campusmatch.agent.contracts import TOOLS
from campusmatch.search.contracts import CITY_ALIASES, role_family

ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}
SIZE = re.compile(
    r"(?:₹|inr|usd|eur|gbp|\$|€|£)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k\b)?", re.I
)


class FixtureAgent:
    def run(self, message, criteria, history, execute):
        name, action = parse(message, history)
        return execute(name, action)


class RecordedAgent:
    """Inject already-recorded native tool actions independently of the fixture grammar."""

    def __init__(self, actions):
        self.actions = iter(actions)

    def run(self, message, criteria, history, execute):
        action = next(self.actions)
        if isinstance(action, Exception):
            raise action
        name, arguments = action
        return execute(name, TOOLS[name].model_validate(arguments))


def parse(message, history):
    lower = message.casefold()
    position = re.search(r"\bresult\s+(\d+)\b", lower)
    ordinal = next(
        (
            number
            for word, number in ORDINALS.items()
            if re.search(rf"\b{word}\b", lower)
        ),
        None,
    )
    if lower.startswith("compare"):
        numbers = list(map(int, re.findall(r"\b\d{1,2}\b", lower)))
        if not numbers:
            numbers = [1, 2]
        if 2 <= len(numbers) <= 3 and all(1 <= number <= 50 for number in numbers):
            return "compare_jobs", TOOLS["compare_jobs"].model_validate(
                {"references": [{"position": n} for n in numbers]}
            )
    if (
        position
        or ordinal
        and ("why" in lower or "eligible" in lower or "details" in lower)
    ):
        number = int(position[1]) if position else ordinal
        if not 1 <= number <= 50:
            return "clarify", TOOLS["clarify"](topic="search_criteria")
        step = re.search(r"\bturn\s+(\d+)\b", lower)
        ref = next(
            (
                turn["id"]
                for turn in history
                if step and turn["version"] == int(step[1])
            ),
            None,
        )
        if step and ref is None:
            from campusmatch.agent.service import MissingReference

            raise MissingReference()
        return "get_job_details", TOOLS["get_job_details"](position=number, turn_id=ref)

    patches = []

    def add(op, field, *values):
        patches.append(
            {"op": op, "field": field, **({"value": values[0]} if values else {})}
        )

    search_phrase = re.split(
        r"\b(?:i know|prefer|require|must use|must have)\b", lower, maxsplit=1
    )[0]
    family = role_family(search_phrase)
    query = family
    if family:
        add("set", "role", family)
    year = re.search(r"\b(?:19|20)\d{2}\b", lower)
    if year and re.search(r"graduat|batch|class of", lower):
        add("set", "graduation_year", int(year[0]))
    if re.search(
        r"explicitly accept|confirm(?:ed)? eligibility|explicit(?:ly)? eligib", lower
    ):
        add("set", "explicit_eligibility", True)
    if re.search(r"any batch|clear (?:my )?(?:batch|graduation)", lower):
        add("clear", "graduation_year")

    geography = []
    if "remote" in lower:
        country = (
            "US"
            if re.search(r"\b(?:us|usa)\b", lower)
            else "WORLD"
            if "worldwide" in lower
            else "IN"
        )
        geography.append({"mode": "remote", "country": country})
    if "remote only" not in lower:
        if "delhi ncr" in lower or re.search(r"\bncr\b", lower):
            geography.append({"mode": "office", "city": "Delhi NCR"})
        else:
            without_long_names = lower.replace(
                "greater noida", "greater_noida"
            ).replace("new delhi", "new_delhi")
            for alias, city in CITY_ALIASES.items():
                name = alias.replace(" ", "_")
                if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", without_long_names):
                    location = {"mode": "office", "city": city}
                    if location not in geography:
                        geography.append(location)
    if "clear location" in lower or "any location" in lower:
        add("clear", "locations")
    elif geography:
        if (
            len(geography) == 1
            and re.search(r"\b(?:also|too|add|as well)\b", lower)
            and "remote only" not in lower
        ):
            add("add", "locations", geography[0])
        else:
            add("replace" if "remote only" in lower else "set", "locations", geography)
    if re.search(r"clear pay|any pay|salary unrestricted|paid or unpaid", lower):
        add("clear", "pay_policy")
    elif re.search(r"\bunpaid\b", lower):
        if re.search(r"\bpaid\b", lower):
            return "clarify", TOOLS["clarify"](topic="contradiction")
        add("set", "pay_policy", "unpaid")
    elif re.search(r"\bpaid\b|confirmed pay", lower):
        add("set", "pay_policy", "confirmed_paid")

    money = re.search(r"\b(?:minimum|at least)\b", lower)
    if money:
        amount = SIZE.search(lower, money.end()) or SIZE.search(lower)
        unit = re.search(
            r"(?:\bper\s+|/\s*)(month|year|week|hour)\b|\b(monthly|yearly|weekly|hourly)\b",
            lower,
        )
        currency = next(
            (
                value
                for pattern, value in (
                    (r"₹|\binr\b", "INR"),
                    (r"\$|\busd\b", "USD"),
                    (r"€|\beur\b", "EUR"),
                    (r"£|\bgbp\b", "GBP"),
                )
                if re.search(pattern, lower)
            ),
            None,
        )
        if not (amount and unit and currency):
            return "clarify", TOOLS["clarify"](topic="salary_unit")
        period = unit[1] or unit[2].removesuffix("ly")
        pay = int(float(amount[1].replace(",", "")) * (1000 if amount[2] else 1))
        if not 0 < pay <= 100_000_000:
            return "clarify", TOOLS["clarify"](topic="salary_unit")
        add(
            "set",
            "minimum_pay",
            {"amount": pay, "currency": currency, "period": period},
        )

    known = r"go(?:lang)?|sql|postgres(?:ql)?|python|java(?:script)?|typescript|c\+\+|c#|\.net|node\.js|react|rust"
    for field, cue in (
        ("required_skills", r"\b(?:require|must (?:use|have))\b"),
        ("preferred_skills", r"\b(?:i know|prefer|like)\b"),
    ):
        if f"clear {field.replace('_', ' ')}" in lower:
            add("clear", field)
            continue
        match = re.search(cue + r"([^.!?]*(?:\.net|node\.js)?[^!?]*)", lower)
        if match:
            for skill in re.findall(rf"(?<!\w)(?:{known})(?!\w)", match[1]):
                add("add", field, skill)

    if not patches and not re.fullmatch(
        r"(?:search again|search|show (?:the )?results|refresh)[. ]*", lower
    ):
        query = message[:200]
    return "search_jobs", TOOLS["search_jobs"].model_validate(
        {"query": query, "patch": patches}
    )
