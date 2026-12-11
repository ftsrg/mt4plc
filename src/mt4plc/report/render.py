"""Renderers of the report model: JSON (what ``report --json`` prints; schema
``mt4plc.report/1``, ``docs/schemas/report-1.schema.json``) and console text."""

from __future__ import annotations

from typing import TYPE_CHECKING

from mt4plc.report.model import REPORT_SCHEMA

if TYPE_CHECKING:
    from mt4plc.model import Verdict
    from mt4plc.report.model import (
        KillMatrix,
        LineScore,
        MutantEntry,
        Report,
        RunInfo,
        Score,
        SourceView,
        TestsEntry,
    )

MINUTE = 60
HOUR = 60 * MINUTE
DAY = 24 * HOUR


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


def target_verdict_to_json(verdict: Verdict) -> dict[str, object]:
    """One target's verdict on a mutant (``by_target`` in reports and ``mutants list``)."""
    return {
        "target": verdict.target,
        "status": verdict.status.value,
        "stale": verdict.stale,
        "run": verdict.run_id,
        "plan": verdict.plan,
        "analysis": verdict.analysis,
        "killing_tests": list(verdict.killing_tests),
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
        "by_target": [target_verdict_to_json(t) for t in v.targets],
        "analyses": [
            {"id": a.id, "target": a.target, "outcome": a.outcome, "runtime_s": a.runtime_s}
            for a in entry.analyses
        ],
        "source": entry.source,
        "mutated": entry.mutated,
    }


def _tests_to_json(entry: TestsEntry) -> dict[str, object]:
    return {
        "target": entry.target,
        "tests": entry.tests,
        "plan": entry.plan,
        "origin": dict(entry.origin),
        "configured": entry.configured,
        **score_to_json(entry.score),
    }


def _run_to_json(run: RunInfo) -> dict[str, object]:
    return {
        "id": run.id,
        "started_at": run.started_at,
        "age_s": run.age_s,
        "override": run.override,
    }


def _line_to_json(line: LineScore) -> dict[str, object]:
    return {
        "file": line.file,
        "line": line.line,
        "pou": line.pou,
        "child": line.child,
        "text": line.text,
        "mutants": list(line.mutants),
        **score_to_json(line.score),
        "operators": {op: score_to_json(s) for op, s in line.operators.items()},
    }


def _source_to_json(source: SourceView) -> dict[str, object]:
    return {
        "file": source.file,
        "pou": source.pou,
        "child": source.child,
        "first_line": source.first_line,
        "lines": list(source.lines),
    }


def _matrix_to_json(matrix: KillMatrix) -> dict[str, object]:
    return {
        "tests": list(matrix.tests),
        "mutants": list(matrix.mutants),
        "kills": {test: list(ids) for test, ids in matrix.kills.items()},
        "evaluated": {test_fb: list(ids) for test_fb, ids in matrix.evaluated.items()},
    }


def report_to_json(report: Report) -> dict[str, object]:
    return {
        "schema": REPORT_SCHEMA,
        "platform": report.platform,
        "scores": report.mode.value,
        "generated_at": report.generated_at,
        "scope": list(report.scope),
        "project": score_to_json(report.project),
        "targets": [
            {"fb": t.fb, "tests": t.tests, **score_to_json(t.score)} for t in report.targets
        ],
        "tests": [_tests_to_json(t) for t in report.tests],
        "runs": [_run_to_json(r) for r in report.runs],
        "plcverif": dict(report.plcverif),
        "lines": [_line_to_json(line) for line in report.lines],
        "sources": [_source_to_json(s) for s in report.sources],
        "kill_matrix": _matrix_to_json(report.kill_matrix),
        "mutants": [entry_to_json(e) for e in report.mutants],
    }


# ====================================================================== console text


def format_percent(score: Score) -> str:
    return "n/a" if score.score is None else f"{score.score * 100:.1f} %"


def format_score(score: Score) -> str:
    parts = [
        format_percent(score),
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


def format_age(seconds: float | None) -> str:
    """A run's age, coarse: ``<1 min``, ``12 min``, ``5 h``, ``3 d`` (``?`` when unknown)."""
    if seconds is None:
        return "?"
    if seconds < MINUTE:
        return "<1 min"
    if seconds < HOUR:
        return f"{int(seconds) // MINUTE} min"
    if seconds < DAY:
        return f"{int(seconds) // HOUR} h"
    return f"{int(seconds) // DAY} d"


def short_plan(plan_id: str) -> str:
    """The first 8 hex digits of a plan id (``sha256:807e84cf...`` -> ``807e84cf``)."""
    return plan_id.removeprefix("sha256:")[:8]


def describe_tests(entry: TestsEntry) -> str:
    if entry.plan is None:
        what = entry.tests
    else:
        origin = ":".join(entry.origin.values())
        what = f"plan {short_plan(entry.plan)}" + (f" ({origin})" if origin else "")
    return what + (" [configured]" if entry.configured else "")


def run_label(report: Report, run_id: str | None) -> str:
    """``r0002, 5 min ago`` (``r0002`` alone when the report does not list the run)."""
    if run_id is None:
        return ""
    run = report.run(run_id)
    if run is None:
        return run_id
    override = f", plan {short_plan(run.override)}" if run.override else ""
    return f"{run_id}, {format_age(run.age_s)} ago{override}"


def status_text(verdict: Verdict) -> str:
    return verdict.status.value + (" (stale)" if verdict.stale else "")


def _mutant_lines(report: Report, entry: MutantEntry) -> list[str]:
    m, v = entry.mutant, entry.verdict
    where = f"{m.pou}.{m.ref.child}" if m.ref.child else m.pou
    run = run_label(report, v.run_id)
    first = (
        f"  {m.id} {where}:{m.line}:{m.col} {m.operator} {m.original} -> {m.replacement}: "
        f"{status_text(v)}"
    )
    if v.killing_tests:
        first += f" killed by {', '.join(v.killing_tests)}"
        if entry.plan_cases:
            first += f" (plan cases {', '.join(entry.plan_cases)})"
    lines = [first + (f" [{run}]" if run else "")]
    if len(v.targets) > 1:
        scoped = [f"{t.target}: {status_text(t)}" for t in v.targets]
        lines.append(f"      targets: {'; '.join(scoped)}")
    for analysis in entry.analyses:
        lines.append(f"      plcverif {analysis.id} ({analysis.target}): {analysis.outcome}")
    return lines


def report_to_text(report: Report) -> str:
    scope = ", ".join(report.scope) if report.scope else "all"
    lines = [
        f"mt4plc report ({report.platform}), scores: {report.mode.value}, targets: {scope}",
        f"project: {report.project.total} mutants, {format_score(report.project)}",
    ]
    for target in report.targets:
        lines.append(
            f"target {target.fb} ({target.tests}): {target.score.total} mutants, "
            f"{format_score(target.score)}"
        )
    if report.tests:
        lines.append("tests and plans:")
        for tests in report.tests:
            lines.append(
                f"  {tests.target} {describe_tests(tests)}: {tests.score.total} mutants, "
                f"{format_percent(tests.score)} | dead {tests.score.dead} | "
                f"live {tests.score.live} | never-run {tests.score.never_run}"
            )
    if report.plcverif:
        counts = ", ".join(f"{outcome} {n}" for outcome, n in report.plcverif.items())
        lines.append(f"plcverif: {counts}")
    if report.lines:
        lines.append("lines:")
        for line in report.lines:
            text = "" if line.text is None else f"  {line.text.strip()}"
            lines.append(
                f"  {line.file}:{line.line} {len(line.mutants)} mutants, "
                f"{format_percent(line.score)}{text}"
            )
    lines.append("mutants:")
    for entry in report.mutants:
        lines.extend(_mutant_lines(report, entry))
    return "\n".join(lines) + "\n"
