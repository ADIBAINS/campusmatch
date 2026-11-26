from datetime import datetime
from html import escape
import re

from campusmatch.search.contracts import Criteria

MAX_MESSAGE = 4096
MAX_RESULTS = 5
UNKNOWN = {
    "eligibility": "accepted graduation years",
    "pay": "pay",
    "pay_amount": "pay amount",
    "location": "location",
}


def parts(text, buttons=(), edit=None):
    # Split escaped HTML at entity boundaries. Counting UTF-16 units is conservative
    # for emoji as well as entity-heavy employer text.
    chunks, buffer, size = [], [], 0
    for match in re.finditer(r"&(?:amp|lt|gt|quot|#x27);|[\s\S]", escape(text)):
        piece = match[0]
        width = len(piece) if len(piece) > 1 or ord(piece) <= 0xFFFF else 2
        if size + width > MAX_MESSAGE:
            chunks.append({"text": "".join(buffer)})
            buffer, size = [], 0
        buffer.append(piece)
        size += width
    if buffer:
        chunks.append({"text": "".join(buffer)})
    if chunks and buttons:
        chunks[-1]["buttons"] = buttons
    if chunks and edit is not None:
        chunks[0]["edit"] = edit
    return chunks


def compact(value, limit):
    line = " ".join(value.split())
    return line if len(line) <= limit else line[: limit - 1] + "…"


def heading(card):
    return f"{compact(card['title'], 115)}, {compact(card['company'], 70)}"


def describe_places(places):
    return ", ".join(
        ("Remote · " if place["mode"] == "remote" else "") + compact(place["place"], 80)
        for place in places
    )


def results_text(cards, heading_text="Matches"):
    return "\n".join(
        [
            heading_text,
            *(
                f"{i}. {heading(card)}"
                + (f"\n   {compact(describe_places(card['locations']), 100)}" if card["locations"] else "")
                + (f" · {compact(card['pay'], 40)}" if "pay" not in card["unknowns"] else "")
                + (
                    " · graduation rule unknown"
                    if "eligibility" in card["unknowns"]
                    else ""
                )
                for i, card in enumerate(cards[:MAX_RESULTS], 1)
            ),
        ]
    )


def filter_entries(state):
    defaults = Criteria().model_dump()
    labels = {
        "query": ("Keywords", lambda value: value),
        "role": ("Role", str),
        "career_stage": ("Career stage", lambda value: {
            "all": "All early-career roles", "any": "All experience levels", "graduate": "New graduates", "junior": "Junior roles",
        }.get(value, "Internships")),
        "placement": ("Placement", lambda value: {
            "accessible": "India, worldwide remote or relocation", "india_onsite": "On-site in India",
            "india_remote": "Remote in India", "remote": "Remote jobs", "worldwide": "Remote worldwide", "relocation": "Relocation support",
            "hybrid": "Hybrid jobs", "onsite": "On-site jobs",
        }[value]),
        "locations": (
            "Location",
            lambda value: describe_places(
                [
                    {
                        "mode": location["mode"],
                        "place": location["city"] or location["country"],
                    }
                    for location in value
                ]
            ),
        ),
        "graduation_year": ("Graduation year", str),
        "explicit_eligibility": ("Batch requirement", lambda _: "Explicit acceptance"),
        "pay_policy": (
            "Pay",
            lambda value: {
                "confirmed_paid": "Confirmed paid",
                "unpaid": "Unpaid",
                "min_amount": "Minimum amount",
            }[value],
        ),
        "minimum_pay": (
            "Minimum pay",
            lambda value: f"{value['currency']} {value['amount']:,}/{value['period']}",
        ),
        "required_skills": ("Required skills", ", ".join),
        "preferred_skills": ("Preferred skills", ", ".join),
    }
    return [
        (key, label, render(state[key]))
        for key, (label, render) in labels.items()
        if state.get(key, defaults[key]) != defaults[key]
    ]


def filter_text(state):
    return (
        "\n".join(
            [
                "Active filters",
                *(
                    f"• {label}: {compact(value, 180)}"
                    for _, label, value in filter_entries(state)
                ),
            ]
        )
        if filter_entries(state)
        else "Active filters: none."
    )


def detail_text(card, now, *, prefix="", decision=None):
    lines = [prefix] if prefix else []
    lines.extend(
        (
            heading(card),
            f"Pay: {card['pay']}",
            f"Location: {describe_places(card['locations']) or 'Not stated'}",
            f"Graduation: {card['eligibility']}",
        )
    )
    evidence_labels = {"eligibility": "Graduation", "pay": "Pay", "location": "Location"}
    for field, label in evidence_labels.items():
        quote = next(
            (span["quote"] for span in card["evidence"] if span["field"] == field and span["quote"].strip()),
            None,
        )
        if quote:
            lines.append(f'{label} evidence: "{compact(quote, 200)}"')
    if card["unknowns"]:
        lines.append(
            "Not stated: " + ", ".join(UNKNOWN[field] for field in card["unknowns"])
        )
    age = max(
        0, int((now - datetime.fromisoformat(card["last_verified"])).total_seconds())
    )
    checked = (
        f"{age // 86400}d ago"
        if age >= 86400
        else (
            f"{age // 3600}h ago"
            if age >= 3600
            else f"{age // 60}m ago"
            if age >= 60
            else "just now"
        )
    )
    lines.append(f"Checked {checked}")
    if card["status"] != "open":
        lines.append(f"Posting status: {card['status']}")
    if decision or card["feedback"]:
        lines.append((decision or card["feedback"]).capitalize() + ".")
    return "\n".join(lines)
