"""The HTML renderer of the report model (``report --html``): one self-contained page.

No scripts and no external resources: inline CSS, and ``<details>`` for the mutants of a line.
The page is ASCII: every other character is written as a character reference, so it can be
redirected to a file from any console code page. The old tool's line report is the visual
reference (plan §4): each source line with its score and its counts per operator.
"""

from __future__ import annotations

from html import escape
from typing import TYPE_CHECKING

from mt4plc.model import MutantStatus
from mt4plc.report.render import (
    describe_tests,
    format_percent,
    run_label,
    short_plan,
    status_text,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from mt4plc.model import Verdict
    from mt4plc.report.model import LineScore, MutantEntry, Report, Score, SourceView

SCORE_COLUMNS = (
    ("dead", "dead"),
    ("live", "live"),
    ("compile_error", "compile_error"),
    ("equivalent", "equivalent"),
    ("excluded", "excluded"),
    ("never_run", "never-run"),
    ("obsolete", "obsolete"),
    ("stale", "stale"),
)

STYLE = """
body { font-family: system-ui, sans-serif; margin: 1.5em; color: #1b1b1b; }
h1 { font-size: 1.4em; } h2 { font-size: 1.15em; margin-top: 1.6em; } h3 { font-size: 1em; }
table { border-collapse: collapse; margin: 0.5em 0; }
th, td { border: 1px solid #c8c8c8; padding: 2px 6px; text-align: left; vertical-align: top; }
th { background: #f0f0f0; }
td.num { text-align: right; }
.meta { color: #555; }
.note { color: #555; font-size: 0.9em; }
code, .code { font-family: Consolas, "Courier New", monospace; font-size: 0.9em; }
table.src td { border: none; padding: 0 6px; }
table.src td.code { white-space: pre; }
table.src tr.mutants td { padding-bottom: 4px; }
.s-full { background: #b7e1b0; } .s-high { background: #d9efc2; }
.s-mid { background: #f6e3a1; } .s-low { background: #f4b9a9; } .s-none { background: #ececec; }
.st-dead { color: #1d6b1d; font-weight: 600; } .st-live { color: #a3261b; font-weight: 600; }
.st-other { color: #555; } .stale { font-style: italic; }
table.matrix td { text-align: center; min-width: 1.4em; }
table.matrix th.mid { writing-mode: vertical-rl; transform: rotate(180deg); font-weight: normal; }
.k { background: #b7e1b0; } .sv { background: #f4b9a9; }
"""


def _e(text: object) -> str:
    """``text`` escaped for HTML, quotes too (``html.escape`` escapes them by default)."""
    return escape(str(text))


def score_class(score: Score) -> str:
    """The background class of a score: full (100 %), high (>= 75 %), mid (>= 50 %), low, none."""
    value = score.score
    if value is None:
        return "s-none"
    if value >= 1:
        return "s-full"
    if value >= 0.75:
        return "s-high"
    if value >= 0.5:
        return "s-mid"
    return "s-low"


def _status(verdict: Verdict) -> str:
    kind = {MutantStatus.DEAD: "st-dead", MutantStatus.LIVE: "st-live"}.get(
        verdict.status, "st-other"
    )
    stale = " stale" if verdict.stale else ""
    return f'<span class="{kind}{stale}">{_e(status_text(verdict))}</span>'


def _score_cells(score: Score) -> str:
    cells = [f'<td class="num {score_class(score)}">{_e(format_percent(score))}</td>']
    cells.append(f'<td class="num">{score.total}</td>')
    cells.extend(f'<td class="num">{getattr(score, key)}</td>' for key, _ in SCORE_COLUMNS)
    return "".join(cells)


def _score_header(first: Sequence[str]) -> str:
    names = [*first, "score", "mutants", *(label for _, label in SCORE_COLUMNS)]
    return "<tr>" + "".join(f"<th>{_e(n)}</th>" for n in names) + "</tr>"


def _scores(report: Report) -> list[str]:
    out = ['<section id="scores">', "<h2>Scores</h2>", "<table>", _score_header(["", "tests"])]
    out.append(f"<tr><th>project</th><td></td>{_score_cells(report.project)}</tr>")
    for target in report.targets:
        out.append(
            f"<tr><th>{_e(target.fb)}</th><td>{_e(target.tests)}</td>"
            f"{_score_cells(target.score)}</tr>"
        )
    out.append("</table>")
    out.append(
        '<p class="note">Score = dead / (dead + live). '
        f"Stale verdicts are {'left out of' if report.mode.value == 'current' else 'included in'}"
        f" the scores (scores: {_e(report.mode.value)}). A target's score uses that target's "
        "own verdicts on the mutants it owns; the project score uses each mutant's verdict over "
        "its targets (dead if any target's tests kill it).</p>"
    )
    out.append("</section>")
    return out


def _tests(report: Report) -> list[str]:
    if not report.tests:
        return []
    out = ['<section id="tests">', "<h2>Tests and plans</h2>", "<table>"]
    out.append(_score_header(["target", "tests"]))
    for tests in report.tests:
        out.append(
            f"<tr><td>{_e(tests.target)}</td><td>{_e(describe_tests(tests))}</td>"
            f"{_score_cells(tests.score)}</tr>"
        )
    out.append("</table>")
    out.append(
        '<p class="note">Every test FB and plan that evaluated a target, each scored on its own '
        "latest verdicts (plans run with <code>run --plan</code> included).</p>"
    )
    out.append("</section>")
    return out


def _plcverif(report: Report) -> list[str]:
    if not report.plcverif:
        return []
    out = ['<section id="plcverif">', "<h2>PLCverif outcomes</h2>", "<table>"]
    out.append("<tr><th>outcome</th><th>mutants</th></tr>")
    for outcome, count in report.plcverif.items():
        out.append(f'<tr><td>{_e(outcome)}</td><td class="num">{count}</td></tr>')
    out.append("</table>")
    out.append('<p class="note">The latest analysis of each mutant against each target.</p>')
    out.append("</section>")
    return out


def _mutant_item(report: Report, entry: MutantEntry) -> str:
    m, v = entry.mutant, entry.verdict
    run = run_label(report, v.run_id)
    parts = [
        f"<code>{_e(m.id)}</code> {_e(m.operator)} col {m.col}: "
        f"<code>{_e(m.original)}</code> &rarr; <code>{_e(m.replacement or '(removed)')}</code> "
        f"{_status(v)}"
    ]
    if run:
        parts.append(f" ({_e(run)})")
    if v.killing_tests:
        parts.append(f"; killed by {_e(', '.join(v.killing_tests))}")
    if len(v.targets) > 1:
        scoped = "; ".join(f"{_e(t.target)}: {_status(t)}" for t in v.targets)
        parts.append(f"; targets: {scoped}")
    if entry.mutated is not None:
        parts.append(f'<br><span class="code">{_e(entry.mutated.strip())}</span>')
    return "<li>" + "".join(parts) + "</li>"


def _source(
    report: Report,
    source: SourceView,
    lines: dict[int, LineScore],
    operators: Sequence[str],
    by_id: dict[str, MutantEntry],
) -> list[str]:
    title = f"{source.pou}.{source.child}" if source.child else source.pou
    out = [f'<h3>{_e(title)} <span class="meta">({_e(source.file)})</span></h3>']
    out.append('<table class="src">')
    head = ["line", "score", *operators, "code"]
    out.append("<tr>" + "".join(f"<th>{_e(h)}</th>" for h in head) + "</tr>")
    for offset, text in enumerate(source.lines):
        number = source.first_line + offset
        line = lines.get(number)
        if line is None:
            cells = "<td></td>" * (1 + len(operators))
        else:
            cells = f'<td class="num {score_class(line.score)}">{format_percent(line.score)}</td>'
            for op in operators:
                score = line.operators.get(op)
                cells += (
                    "<td></td>"
                    if score is None
                    else f'<td class="num {score_class(score)}">{score.dead}/{score.total}</td>'
                )
        out.append(
            f'<tr id="{_e(source.file)}:{number}"><td class="num">{number}</td>{cells}'
            f'<td class="code">{_e(text)}</td></tr>'
        )
        if line is not None:
            items = "".join(_mutant_item(report, by_id[i]) for i in line.mutants)
            count = len(line.mutants)
            out.append(
                f'<tr class="mutants"><td></td><td colspan="{len(operators) + 2}">'
                f"<details><summary>{count} mutant{'s' if count != 1 else ''}</summary>"
                f"<ul>{items}</ul></details></td></tr>"
            )
    out.append("</table>")
    return out


def _sources(report: Report) -> list[str]:
    if not report.sources:
        return []
    operators = sorted({e.mutant.operator for e in report.mutants})
    by_id = {e.mutant.id: e for e in report.mutants}
    out = ['<section id="lines">', "<h2>Line scores</h2>"]
    out.append(
        '<p class="note">Each line with mutants shows its score and, per operator, '
        "dead/mutants. Open a line's mutants for their verdicts.</p>"
    )
    for source in report.sources:
        lines = {
            line.line: line
            for line in report.lines
            if (line.file, line.pou, line.child) == (source.file, source.pou, source.child)
        }
        out.extend(_source(report, source, lines, operators, by_id))
    out.append("</section>")
    return out


def _matrix(report: Report) -> list[str]:
    matrix = report.kill_matrix
    if not matrix.tests:
        return []
    out = ['<section id="kill-matrix">', "<h2>Kill matrix</h2>"]
    out.append(
        '<p class="note">K: the test kills the mutant; .: the test\'s FB evaluated the mutant '
        "and this test did not kill it; empty: not evaluated.</p>"
    )
    out.append('<table class="matrix">')
    header = "".join(f'<th class="mid">{_e(mid)}</th>' for mid in matrix.mutants)
    out.append(f"<tr><th>test</th>{header}</tr>")
    for test in matrix.tests:
        cells = []
        for mid in matrix.mutants:
            cell = matrix.cell(test, mid)
            if cell == "killed":
                cells.append('<td class="k">K</td>')
            elif cell == "survived":
                cells.append('<td class="sv">.</td>')
            else:
                cells.append("<td></td>")
        out.append(f"<tr><th>{_e(test)}</th>{''.join(cells)}</tr>")
    out.append("</table>")
    out.append("</section>")
    return out


def _analyses(entry: MutantEntry) -> str:
    return ", ".join(f"{a.id} {a.target or '*'}: {a.outcome}" for a in entry.analyses)


def _mutants(report: Report) -> list[str]:
    out = ['<section id="mutants">', "<h2>Mutants</h2>", "<table>"]
    head = ["id", "where", "operator", "change", "status", "targets", "run", "killed by"]
    head.append("PLCverif")
    out.append("<tr>" + "".join(f"<th>{_e(h)}</th>" for h in head) + "</tr>")
    for entry in report.mutants:
        m, v = entry.mutant, entry.verdict
        where = f"{m.pou}.{m.ref.child}" if m.ref.child else m.pou
        scoped = "; ".join(f"{_e(t.target)}: {_status(t)}" for t in v.targets)
        cells = [
            f"<code>{_e(m.id)}</code>",
            f'<a href="#{_e(m.ref.file)}:{m.line}">{_e(where)}:{m.line}:{m.col}</a>',
            _e(m.operator),
            f"<code>{_e(m.original)}</code> &rarr; <code>{_e(m.replacement or '(removed)')}</code>",
            _status(v),
            scoped,
            _e(run_label(report, v.run_id)),
            _e(", ".join(v.killing_tests)),
            _e(_analyses(entry)),
        ]
        out.append("<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>")
    out.append("</table>")
    out.append("</section>")
    return out


def _header(report: Report) -> list[str]:
    scope = ", ".join(report.scope) if report.scope else "all targets"
    runs = ", ".join(
        f"{r.id}" + (f" (plan {short_plan(r.override)})" if r.override else "") for r in report.runs
    )
    return [
        "<header>",
        "<h1>mt4plc mutation report</h1>",
        f'<p class="meta">Platform {_e(report.platform)}; scores: {_e(report.mode.value)}; '
        f"scope: {_e(scope)}; generated {_e(report.generated_at)}.</p>",
        f'<p class="meta">Runs: {_e(runs or "none")}.</p>',
        "</header>",
    ]


def _join(parts: Iterable[str]) -> str:
    return "\n".join(parts) + "\n"


def report_to_html(report: Report) -> str:
    """The report as one HTML page (ASCII; see the module docstring)."""
    body = [
        *_header(report),
        *_scores(report),
        *_tests(report),
        *_plcverif(report),
        *_sources(report),
        *_matrix(report),
        *_mutants(report),
    ]
    page = _join(
        [
            "<!DOCTYPE html>",
            '<html lang="en">',
            "<head>",
            '<meta charset="utf-8">',
            "<title>mt4plc mutation report</title>",
            f"<style>{STYLE}</style>",
            "</head>",
            "<body>",
            *body,
            "</body>",
            "</html>",
        ]
    )
    return page.encode("ascii", "xmlcharrefreplace").decode()  # ASCII bytes: UTF-8 decodes them
