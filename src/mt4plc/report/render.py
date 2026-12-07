"""Renderers of the report model: JSON (what ``report --json`` prints) and console text."""

from __future__ import annotations

from typing import TYPE_CHECKING

from mt4plc.report.model import REPORT_SCHEMA

if TYPE_CHECKING:
    from mt4plc.report.model import MutantEntry, Report, Score


def score_to_json(score: Score) -> dict[str, object]:
    return {
        "score": score.score,
        "total": score.total,
        "dead": score.dead,
        "live": score.live,
        "compile_error": score.compile_error,
        "equivalent": score.equivalent,
        "excluded": score.excluded,
        "never_run": score.never_run,
        "obsolete": score.obsolete,
        "stale": score.stale,
    }


def entry_to_json(entry: MutantEntry) -> dict[str, object]:
    m, v = entry.mutant, entry.verdict
    return {
        "id": m.id,
        "pou": m.pou,
        "ref": {"file": m.ref.file, "child": m.ref.child},
        "line": m.line,
        "col": m.col,
        "operator": m.operator,
        "original": m.original,
        "replacement": m.replacement,
        "status": v.status.value,
        "stale": v.stale,
        "run": v.run_id,
        "evaluated_by": list(v.evaluated_by),
        "killing_tests": list(v.killing_tests),
        "plan_cases": list(entry.plan_cases),
        "targets": list(entry.targets),
    }


def report_to_json(report: Report) -> dict[str, object]:
    return {
        "schema": REPORT_SCHEMA,
        "platform": report.platform,
        "scores": report.mode.value,
        "project": score_to_json(report.project),
        "targets": [
            {"fb": t.fb, "tests": t.tests, **score_to_json(t.score)} for t in report.targets
        ],
        "mutants": [entry_to_json(e) for e in report.mutants],
    }


def format_score(score: Score) -> str:
    value = "n/a" if score.score is None else f"{score.score * 100:.1f} %"
    parts = [
        f"{value}",
        f"dead {score.dead}",
        f"live {score.live}",
        f"compile_error {score.compile_error}",
        f"equivalent {score.equivalent}",
        f"excluded {score.excluded}",
        f"never-run {score.never_run}",
        f"obsolete {score.obsolete}",
        f"stale {score.stale}",
    ]
    return " | ".join(parts)


def report_to_text(report: Report) -> str:
    lines = [
        f"mt4plc report ({report.platform}), scores: {report.mode.value}",
        f"project: {report.project.total} mutants, {format_score(report.project)}",
    ]
    for target in report.targets:
        lines.append(
            f"target {target.fb} ({target.tests}): {target.score.total} mutants, "
            f"{format_score(target.score)}"
        )
    for entry in report.mutants:
        m, v = entry.mutant, entry.verdict
        status = v.status.value + (" (stale)" if v.stale else "")
        kills = f" killed by {', '.join(v.killing_tests)}" if v.killing_tests else ""
        if entry.plan_cases:
            kills += f" (plan cases {', '.join(entry.plan_cases)})"
        lines.append(
            f"  {m.id} {m.pou}:{m.line}:{m.col} {m.operator} "
            f"{m.original} -> {m.replacement}: {status}{kills}"
        )
    return "\n".join(lines) + "\n"
