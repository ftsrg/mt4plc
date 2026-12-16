"""report/html.py (phase 6), parts the HTML snapshots of tests/e2e and the reference reports do not
pin: stale verdicts, the last-known mode note, the header's scope and runs, schema 1 analyses and
non-ASCII text. Expected values are worked out by hand from report/html.py's templates and the
entries of tests/unit/report/test_report.py.
"""

from __future__ import annotations

from mt4plc.model import MutantStatus, Verdict
from mt4plc.report import (
    AnalysisInfo,
    MutantEntry,
    RunInfo,
    ScoreMode,
    SourceView,
    build_report,
    report_to_html,
)
from tests.unit.report.test_report import OWN, OWN_VERDICT, SHARED, _entries


def test_a_stale_verdict_is_marked_stale() -> None:
    html = report_to_html(build_report("fake", ScoreMode.CURRENT, _entries(), []))
    # OWN is live and stale; SHARED dead and current.
    assert '<span class="st-live stale">live (stale)</span>' in html
    assert '<span class="st-dead">dead</span>' in html


def test_the_note_says_how_stale_verdicts_are_scored() -> None:
    current = report_to_html(build_report("fake", ScoreMode.CURRENT, [], []))
    assert "Stale verdicts are left out of the scores (scores: current)." in current
    last = report_to_html(build_report("fake", ScoreMode.LAST_KNOWN, [], []))
    assert "Stale verdicts are included in the scores (scores: last-known)." in last


def test_the_header_names_the_scope_and_the_runs() -> None:
    runs = (RunInfo("r0001", "t", 30.0), RunInfo("r0002", "t", 5.0, override="sha256:807e84cf82"))
    report = build_report(
        "fake", ScoreMode.CURRENT, [], [], scope=("FB_A", "FB_B"), runs=runs, generated_at="now"
    )
    html = report_to_html(report)
    assert (
        '<p class="meta">Platform fake; scores: current; scope: FB_A, FB_B; generated now.</p>'
    ) in html
    assert '<p class="meta">Runs: r0001, r0002 (plan 807e84cf).</p>' in html


def test_the_header_without_a_scope_or_runs() -> None:
    html = report_to_html(build_report("fake", ScoreMode.CURRENT, [], []))
    assert "; scope: all targets; generated .</p>" in html
    assert '<p class="meta">Runs: none.</p>' in html


def test_analyses_are_listed_with_their_target_or_a_star() -> None:
    analyses = (
        AnalysisInfo("v0001", "FB_B", "counterexample"),
        AnalysisInfo("v0002", None, "equivalent"),  # schema 1: for every target
    )
    entry = MutantEntry(OWN, OWN_VERDICT, ("FB_B",), analyses=analyses)
    html = report_to_html(build_report("fake", ScoreMode.CURRENT, [entry], []))
    assert "<td>v0001 FB_B: counterexample, v0002 *: equivalent</td>" in html


def test_the_page_is_ascii_with_other_characters_as_references() -> None:
    """ST string literals use single quotes; ``html.escape`` writes them as ``&#x27;``. The other
    characters outside ASCII become decimal references: o-umlaut 246, sharp s 223."""
    entry = MutantEntry(SHARED, Verdict(MutantStatus.NEVER_RUN), ("FB_A",))
    report = build_report(
        "fake",
        ScoreMode.CURRENT,
        [entry],
        [],
        sources=(SourceView("a.st", "Fn_S", None, 3, ("s := 'Größe';",)),),
        texts={("a.st", 3): "s := 'Größe';"},
    )
    html = report_to_html(report)
    assert html.isascii()
    assert '<td class="code">s := &#x27;Gr&#246;&#223;e&#x27;;</td>' in html
