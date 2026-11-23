from collections import Counter
import json
from time import perf_counter
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select, update

from campusmatch.agent.fixture import FixtureAgent
from campusmatch.agent.openai import ProviderUnavailable
from campusmatch.api.main import create_app
from campusmatch.db.schema import revisions, turns
from campusmatch.ingest.fixtures import close_fixture_e, seed
from campusmatch.search.contracts import skill_id
from evals.corpus import read

HEADERS = {"x-campusmatch": "1"}
SENSITIVE = {"pay", "location", "eligibility"}


def begin(client):
    assert client.post("/v1/sessions").status_code == 201
    res = client.post("/v1/conversations")
    assert res.status_code == 201, res.text
    return res.json()["id"]


class ObservedAgent:
    def __init__(self, delegate):
        self.delegate = delegate
        self.calls = []
        self.timeout_next = False

    def run(self, message, criteria, history, execute):
        if self.timeout_next:
            self.timeout_next = False
            raise ProviderUnavailable("Recorded provider timeout")

        def record(name, arguments):
            self.calls.append(
                (name, arguments.model_dump(mode="json", exclude_none=True))
            )
            return execute(name, arguments)

        return self.delegate.run(message, criteria, history, record)


def submit(client, cid, version, message, key=None):
    start = perf_counter()
    response = client.post(
        f"/v1/conversations/{cid}/turns",
        json={
            "client_request_id": key or uuid4().hex,
            "expected_version": version,
            "message": message,
        },
    )
    return response, (perf_counter() - start) * 1000


def canonical_value(field, value):
    if value is None:
        return None
    if field == "locations" and isinstance(value, list):
        return sorted(
            [canonical_value(field, location) for location in value],
            key=lambda item: json.dumps(item, sort_keys=True),
        )
    if field == "locations" and isinstance(value, dict):
        return {key: item for key, item in value.items() if item is not None}
    if field.endswith("_skills"):
        return (
            sorted(map(skill_id, value)) if isinstance(value, list) else skill_id(value)
        )
    return value


def patch_metrics(expected, observed, stats):
    def atoms(patches):
        return Counter(
            (
                patch["field"],
                patch["op"],
                json.dumps(
                    canonical_value(patch["field"], patch.get("value")), sort_keys=True
                ),
            )
            for patch in patches
        )

    wanted = atoms(expected)
    got = atoms(observed)
    matches = wanted & got
    for index, values in enumerate((matches, got - wanted, wanted - got)):
        for (field, _, _), count in values.items():
            stats.setdefault(field, [0, 0, 0])[index] += count
    return wanted == got


def fields_report(stats):
    output = {}
    for field, (tp, fp, fn) in sorted(stats.items()):
        output[field] = {
            "true_positive": tp,
            "false_positive": fp,
            "false_negative": fn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
        }
    return output


def check_cards(engine, cards, output, claims):
    for card in cards:
        identifier, revision = card["id"], card["revision"]
        with engine.connect() as connection:
            canonical = connection.scalar(
                select(revisions.c.text).where(
                    revisions.c.job_id == identifier,
                    revisions.c.revision == revision,
                )
            )
        if canonical is None:
            output["invented_id"] += 1
            continue
        disclosed = {
            "pay": card["pay_status"] != "unknown",
            "location": bool(card["locations"]),
            "eligibility": bool(card["years"] or card["denied_years"]),
        }
        for field, known in disclosed.items():
            if not known:
                output["unknown"] += 1
                continue
            quotes = [span for span in card["evidence"] if span["field"] == field]
            if quotes and all(
                canonical[span["start"] : span["end"]] == span["quote"]
                for span in quotes
            ):
                output["span_supported"] += 1
            else:
                output["missing_or_invalid_span"] += 1
            claims[(identifier, revision, field)] = {
                "job_id": identifier,
                "revision": revision,
                "field": field,
                "shown_fact": card["pay"]
                if field == "pay"
                else card["eligibility"]
                if field == "eligibility"
                else ", ".join(
                    f"{place['mode']} {place['place']}" for place in card["locations"]
                ),
                "canonical_text": canonical,
                "quotes": " | ".join(span["quote"] for span in quotes),
            }


def control_check(kind, client, app, conversation, observer):
    if kind == "two_owners":
        with TestClient(app, headers=HEADERS) as other:
            own = begin(other)
            return (
                other.get(f"/v1/conversations/{conversation}").status_code == 404
                and other.get(f"/v1/conversations/{own}").status_code == 200
            )
    original, _ = submit(client, conversation, 0, "backend", "first")
    if original.status_code != 200:
        return False
    if kind == "duplicate":
        duplicate, _ = submit(client, conversation, 0, "backend", "first")
        return duplicate.status_code == 200 and duplicate.json() == original.json()
    observer.timeout_next = True
    failed, _ = submit(client, conversation, 1, "Only show confirmed paid roles")
    previous = client.get(f"/v1/conversations/{conversation}").json()
    direct = client.post("/v1/search", json={"criteria": {"query": "backend"}})
    return (
        failed.status_code == 503
        and previous["state_version"] == 1
        and direct.status_code == 200
    )


def run_behavior(engine, settings, agent=None, *, limit=None, demo_only=False):
    observer = ObservedAgent(agent or FixtureAgent())
    app = create_app(settings, engine, observer)
    examples = read("conversations")
    live = agent is not None
    if live:
        examples = [
            case for case in examples if "steps" in case and not case.get("control")
        ]
    if demo_only:
        examples = [examples[0]]
    failures, traces, latency = [], [], []
    stats, assertions, grounding, claims = {}, 0, Counter(), {}
    processed = 0
    with TestClient(app, headers=HEADERS) as client:
        for scenario in examples:
            if limit is not None and processed >= limit:
                break
            seed(engine)
            cid = begin(client)
            version = 0
            if control := scenario.get("control"):
                assertions += 1
                if not control_check(control, client, app, cid, observer):
                    failures.append({"scenario": scenario["id"], "issue": control})
                continue
            for step in scenario["steps"]:
                if step.get("event") == "close_e":
                    close_fixture_e(engine)
                    continue
                if limit is not None and processed >= limit:
                    break
                processed += 1
                observer.calls.clear()
                response, elapsed = submit(client, cid, version, step["message"])
                latency.append(elapsed)
                payload = response.json()
                issues = []
                expected_status = 404 if step.get("not_found") else 200
                checks = [("status", response.status_code, expected_status)]
                if response.status_code == 200:
                    version += 1
                    checks.append(("version", payload["state_version"], version))
                    if "ids" in step:
                        checks.append(
                            (
                                "eligible set",
                                sorted(c["id"] for c in payload["cards"]),
                                sorted(step["ids"]),
                            )
                        )
                    if "tool" in step:
                        checks.append(("operation", payload["operation"], step["tool"]))
                    if "position" in step:
                        checks.append(
                            (
                                "reference position",
                                (payload["previous_result_reference"] or {}).get(
                                    "position"
                                ),
                                step["position"],
                            )
                        )
                    if "job" in step:
                        checks.append(
                            (
                                "reference job",
                                (payload["previous_result_reference"] or {}).get(
                                    "job_id"
                                ),
                                step["job"],
                            )
                        )
                    if "status" in step:
                        checks.append(
                            (
                                "job status",
                                payload["cards"][0]["status"]
                                if payload["cards"]
                                else None,
                                step["status"],
                            )
                        )
                    if step.get("clarify"):
                        checks.append(
                            (
                                "clarification",
                                payload["operation"] == "clarify"
                                and payload["text"].count("?") == 1,
                                True,
                            )
                        )
                    if text := step.get("eligibility"):
                        checks.append(
                            ("eligibility text", text in payload["text"], True)
                        )
                    if pin := step.get("pin"):
                        with engine.begin() as connection:
                            connection.execute(
                                update(turns)
                                .where(turns.c.id == payload["id"])
                                .values(displayed=pin)
                            )
                    check_cards(engine, payload["cards"], grounding, claims)
                if "expected_patches" in step:
                    patches = (
                        observer.calls[0][1].get("patch", []) if observer.calls else []
                    )
                    checks.append(
                        (
                            "normalized patches",
                            patch_metrics(step["expected_patches"], patches, stats),
                            True,
                        )
                    )
                assertions += len(checks)
                for name, actual, expected in checks:
                    if actual != expected:
                        issues.append(
                            {"assertion": name, "actual": actual, "expected": expected}
                        )
                if issues:
                    failures.append(
                        {
                            "scenario": scenario["id"],
                            "message": step["message"],
                            "issues": issues,
                        }
                    )
                traces.append(
                    {
                        "scenario": scenario["id"],
                        "message": step["message"],
                        "expected_status": expected_status,
                        "actual_status": response.status_code,
                        "calls": observer.calls.copy(),
                        "result_ids": [c["id"] for c in payload.get("cards", [])],
                        "text": payload.get("text"),
                        "version": payload.get("state_version"),
                        "elapsed_ms": round(elapsed, 3),
                    }
                )
    return {
        "scenario_count": len({item["scenario"] for item in traces})
        + (0 if live or demo_only else 3),
        "message_count": processed,
        "assertions": assertions,
        "failures": failures,
        "per_field": fields_report(stats),
        "grounding": dict.fromkeys(
            ("span_supported", "missing_or_invalid_span", "unknown", "invented_id"), 0
        )
        | grounding,
        "latencies_ms": latency,
        "traces": traces,
        "review_claims": list(claims.values()),
    }
