from datetime import UTC, datetime
import hashlib
import os
from pathlib import Path
import platform
import subprocess
from uuid import uuid4

from campusmatch.agent.openai import PROMPT
from campusmatch.settings import ROOT
from evals.corpus import CORPORA

SEED = 12345


def hash_files(paths):
    out = hashlib.sha256()
    for file in sorted(paths):
        out.update(str(file.relative_to(ROOT)).encode())
        out.update(file.read_bytes())
    return out.hexdigest()


def metadata(engine, settings, mode, model):
    code_hash = hash_files(
        [
            *ROOT.glob("backend/campusmatch/**/*.py"),
            *ROOT.glob("backend/migrations/**/*.py"),
            *ROOT.glob("evals/*.py"),
            *ROOT.glob("web/app/*"),
            ROOT / "pyproject.toml",
            ROOT / "web/package-lock.json",
        ]
    )
    command = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True
    )
    cpu = platform.processor() or platform.machine()
    if Path("/proc/cpuinfo").exists():
        cpu = next(
            (
                line.split(":", 1)[1].strip()
                for line in Path("/proc/cpuinfo").read_text().splitlines()
                if line.startswith("model name")
            ),
            cpu,
        )
    return {
        "run_id": str(uuid4()),
        "time": datetime.now(UTC).isoformat(),
        "commit": command.stdout.strip() if command.returncode == 0 else None,
        "code_hash": code_hash,
        "prompt_hash": hashlib.sha256(PROMPT.encode()).hexdigest(),
        "corpus": "campusmatch-v2-p1",
        "corpus_hash": hash_files(CORPORA.glob("*.json")),
        "model_revision": model,
        "seed": SEED,
        "mode": mode,
        "database": engine.dialect.name,
        "hardware": {
            "cpu": cpu,
            "logical_cpus_visible": os.cpu_count(),
            "os": platform.platform(),
            "python": platform.python_version(),
        },
        "configuration": {
            "ranker": settings.ranker,
            "fusion_weight": settings.fusion_weight,
            "rrf_k": 60,
            "branch_candidates": 50,
            "freshness_hours": settings.freshness_hours,
            "reason_rerank": settings.reason_rerank,
            "diversify_results": settings.diversify_results,
            "agent_mode": settings.agent_mode,
        },
    }


def display(value):
    return f"{value:.3f}" if value is not None else "—"


def render(report):
    meta = report["metadata"]
    lines = [
        f"# CampusMatch evaluation · {meta['mode']}",
        "",
        f"Run {meta['run_id']} · {meta['time']} · {meta['database']}.",
        f"Corpus {meta['corpus']} · SHA-256 {meta['corpus_hash']} · seed {meta['seed']}.",
        f"Commit {meta['commit'] or 'unavailable'} · source SHA-256 {meta['code_hash']}.",
        f"Prompt SHA-256 {meta['prompt_hash']} · model {meta['model_revision']}.",
        "",
    ]
    if behavior := report.get("behavior"):
        lines.extend(
            [
                "## Authored conversation expectations",
                "",
                f"{behavior['scenario_count']} scenarios, {behavior['message_count']} turns, {behavior['assertions']} assertions and {len(behavior['failures'])} failures.",
                "Normalized patch metrics score field, operation and value together.",
                "",
                "| Field | Precision | Recall | F1 | False positives | False negatives |",
                "|---|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for field, v in behavior["per_field"].items():
            lines.append(
                f"| {field} | {display(v['precision'])} | {display(v['recall'])} | {display(v['f1'])} | {v['false_positive']} | {v['false_negative']} |"
            )
        g = behavior["grounding"]
        lines.extend(
            [
                "",
                f"Automated span checks found {g['span_supported']} supported occurrences, {g['missing_or_invalid_span']} missing or invalid spans, {g['unknown']} explicitly unknown fields and {g['invented_id']} invented IDs.",
                "Human grounding review requires separate judgments.",
                "",
            ]
        )
    if ranking := report.get("ranking"):
        lines.extend(
            [
                "## Held-out ranking",
                "",
                f"Provenance **{report['judgment_mode']}**. Query paraphrases stay in one split.",
                "Recall@10 uses the judgment pool. Cases without graded relevant jobs are excluded from quality averages.",
                "",
                "| Ranker | nDCG@5 | Recall@10 | MRR | nDCG 95% interval | Empty cases | Gains / losses / ties vs keyword | p95 (ms) |",
                "|---|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for name, s in ranking["heldout"].items():
            lines.append(
                f"| {name} | {display(s['ndcg_at_5'])} | {display(s['recall_at_10'])} | {display(s['mrr'])} | {s['ndcg_at_5_ci95'] or 'PENDING'} | {s['expected_empty_pass']}/{s['expected_empty_total']} | {s['gains_vs_keyword']} / {s['regressions_vs_keyword']} / {s['ties_vs_keyword']} | {s['latency_ms']['p95']} |"
            )
        lines.extend(
            [
                "",
                f"Encoder provenance **{report['encoder_mode']}**. Serving default **keyword**.",
                "The JSON report includes results, branch ranks, configuration and timing per query.",
                "",
            ]
        )
        if report["encoder_mode"] == "fixture-hash":
            lines.append(
                "Hash vectors exercise ranking mechanics. Real-encoder quality remains unmeasured."
            )
    if efficiency := report.get("efficiency"):
        direct, chat = efficiency["direct"], efficiency["chat"]
        lines.extend(
            [
                "",
                "## Efficiency",
                "",
                f"Hardware {meta['hardware']['cpu']}. In-process ASGI transport, concurrency 1.",
                f"Direct search ({direct['n']} requests), p50 {direct['p50']} ms and p95 {direct['p95']} ms.",
                f"Chat ({chat['n']} turns), p50 {chat['p50']} ms and p95 {chat['p95']} ms.",
                f"Fixture latency corpus {efficiency['fixture_postings']} jobs. Ranking corpus {efficiency['ranking_postings']} jobs. Fixture chat uses zero paid tokens.",
            ]
        )
    if "usage" in report:
        lines.extend(
            [
                "",
                f"Provider usage {report['usage']}. Conservative reserved cost USD {report['reserved_usd_upper']:.6f}.",
            ]
        )
    if "human_grounding" in report:
        lines.extend(
            ["", f"Human grounding decisions {report['human_grounding']['tally']}."]
        )
    if "reviewer_agreement" in report:
        review = report["reviewer_agreement"]
        lines.extend(
            [
                "",
                f"Second reviewer overlap {review['overlap']}. Exact agreement {review['exact_agreement']}.",
            ]
        )
    lines.extend(
        ["", f"Failure count {len(report['failures'])}. See the JSON for failed cases."]
    )
    return "\n".join(lines) + "\n"
