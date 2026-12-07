"""report/: scores (dead / (dead + live)), current vs last-known (plan §3.3a), renderers."""

from __future__ import annotations

import pytest

from mt4plc.model import Mutant, MutantStatus, SourceRef, Verdict
from mt4plc.report import (
    REPORT_SCHEMA,
    MutantEntry,
    Score,
    ScoreMode,
    build_report,
    report_to_json,
    report_to_text,
    tally,
)

S = MutantStatus


def _v(status: MutantStatus, *, stale: bool = False) -> Verdict:
    return Verdict(status, stale=stale)


def test_score_is_dead_over_dead_plus_live() -> None:
    assert Score(total=5, dead=3, live=1, compile_error=1).score == 0.75
    assert Score(total=2, compile_error=1, never_run=1).score is None
    assert Score().score is None


def test_tally_counts_every_status_but_scores_only_dead_and_live() -> None:
    verdicts = [
        _v(S.DEAD),
        _v(S.DEAD),
        _v(S.LIVE),
        _v(S.COMPILE_ERROR),
        _v(S.EQUIVALENT),
        _v(S.EXCLUDED),
        _v(S.NEVER_RUN),
        _v(S.OBSOLETE),
    ]
    score = tally(verdicts, ScoreMode.CURRENT)
    assert score == Score(
        total=8,
        dead=2,
        live=1,
        compile_error=1,
        equivalent=1,
        excluded=1,
        never_run=1,
        obsolete=1,
        stale=0,
    )
    assert score.score == pytest.approx(2 / 3)


def test_stale_verdicts_are_left_out_of_current_scores_only() -> None:
    verdicts = [_v(S.DEAD), _v(S.LIVE, stale=True), _v(S.DEAD, stale=True)]
    current = tally(verdicts, ScoreMode.CURRENT)
    assert (current.total, current.stale, current.dead, current.live) == (3, 2, 1, 0)
    assert current.score == 1.0
    last = tally(verdicts, ScoreMode.LAST_KNOWN)
    assert (last.total, last.stale, last.dead, last.live) == (3, 2, 2, 1)
    assert last.score == pytest.approx(2 / 3)


def test_score_mode_values() -> None:
    assert [m.value for m in ScoreMode] == ["current", "last-known"]


SHARED = Mutant("m_00000001", SourceRef("Fn_S", "a.st"), 3, 7, "AOR", "*", "+")
OWN = Mutant("m_00000002", SourceRef("FB_B", "b.st", "M"), 9, 2, "ROR", ">", ">=")


def _entries() -> list[MutantEntry]:
    killed = Verdict(
        S.DEAD,
        run_id="r0001",
        evaluated_by=("TS_A", "TS_B"),
        killing_tests=("TS_A.Test_1",),
    )
    return [
        MutantEntry(SHARED, killed, ("FB_A", "FB_B"), ("sha256:ab#c1",)),
        MutantEntry(OWN, Verdict(S.LIVE, stale=True, run_id="r0001"), ("FB_B",)),
    ]


def test_build_report_scores_each_target_over_the_mutants_it_evaluates() -> None:
    report = build_report(
        "fake", ScoreMode.LAST_KNOWN, _entries(), [("FB_A", "TS_A"), ("fb_b", "plan:p.csv")]
    )
    assert report.project == Score(total=2, dead=1, live=1, stale=1)
    a, b = report.targets
    assert (a.fb, a.tests, a.score) == ("FB_A", "TS_A", Score(total=1, dead=1))
    # Target names match case-insensitively (IEC identifiers).
    assert (b.fb, b.tests, b.score) == (
        "fb_b",
        "plan:p.csv",
        Score(total=2, dead=1, live=1, stale=1),
    )


def test_report_json() -> None:
    report = build_report("fake", ScoreMode.CURRENT, _entries(), [("FB_A", "TS_A")])
    data = report_to_json(report)
    assert REPORT_SCHEMA == "mt4plc.report/0"
    assert data["schema"] == REPORT_SCHEMA
    assert data["platform"] == "fake"
    assert data["scores"] == "current"
    assert data["project"] == {
        "score": 1.0,
        "total": 2,
        "dead": 1,
        "live": 0,
        "compile_error": 0,
        "equivalent": 0,
        "excluded": 0,
        "never_run": 0,
        "obsolete": 0,
        "stale": 1,
    }
    assert data["targets"] == [
        {
            "fb": "FB_A",
            "tests": "TS_A",
            "score": 1.0,
            "total": 1,
            "dead": 1,
            "live": 0,
            "compile_error": 0,
            "equivalent": 0,
            "excluded": 0,
            "never_run": 0,
            "obsolete": 0,
            "stale": 0,
        }
    ]
    assert data["mutants"] == [
        {
            "id": "m_00000001",
            "pou": "Fn_S",
            "ref": {"file": "a.st", "child": None},
            "line": 3,
            "col": 7,
            "operator": "AOR",
            "original": "*",
            "replacement": "+",
            "status": "dead",
            "stale": False,
            "run": "r0001",
            "evaluated_by": ["TS_A", "TS_B"],
            "killing_tests": ["TS_A.Test_1"],
            "plan_cases": ["sha256:ab#c1"],
            "targets": ["FB_A", "FB_B"],
        },
        {
            "id": "m_00000002",
            "pou": "FB_B",
            "ref": {"file": "b.st", "child": "M"},
            "line": 9,
            "col": 2,
            "operator": "ROR",
            "original": ">",
            "replacement": ">=",
            "status": "live",
            "stale": True,
            "run": "r0001",
            "evaluated_by": [],
            "killing_tests": [],
            "plan_cases": [],
            "targets": ["FB_B"],
        },
    ]


def test_report_text() -> None:
    report = build_report(
        "fake", ScoreMode.CURRENT, _entries(), [("FB_A", "TS_A"), ("FB_B", "TS_B")]
    )
    assert report_to_text(report) == (
        "mt4plc report (fake), scores: current\n"
        "project: 2 mutants, 100.0 % | dead 1 | live 0 | compile_error 0 | equivalent 0"
        " | excluded 0 | never-run 0 | obsolete 0 | stale 1\n"
        "target FB_A (TS_A): 1 mutants, 100.0 % | dead 1 | live 0 | compile_error 0"
        " | equivalent 0 | excluded 0 | never-run 0 | obsolete 0 | stale 0\n"
        "target FB_B (TS_B): 2 mutants, 100.0 % | dead 1 | live 0 | compile_error 0"
        " | equivalent 0 | excluded 0 | never-run 0 | obsolete 0 | stale 1\n"
        "  m_00000001 Fn_S:3:7 AOR * -> +: dead killed by TS_A.Test_1 (plan cases sha256:ab#c1)\n"
        "  m_00000002 FB_B:9:2 ROR > -> >=: live (stale)\n"
    )


def test_report_text_without_a_score() -> None:
    entry = MutantEntry(OWN, Verdict(S.NEVER_RUN), ("FB_B",))
    text = report_to_text(build_report("fake", ScoreMode.CURRENT, [entry], [("FB_B", "TS_B")]))
    assert "project: 1 mutants, n/a | dead 0 |" in text
    assert text.endswith("  m_00000002 FB_B:9:2 ROR > -> >=: never-run\n")


def test_score_percent_has_one_decimal() -> None:
    entries = [MutantEntry(OWN, _v(S.DEAD), ("FB_B",))] * 2 + [
        MutantEntry(OWN, _v(S.LIVE), ("FB_B",))
    ]
    text = report_to_text(build_report("fake", ScoreMode.CURRENT, entries, []))
    assert "project: 3 mutants, 66.7 % |" in text


def test_report_text_lists_every_test_and_plan_case_of_a_kill() -> None:
    killed = Verdict(S.DEAD, run_id="r0001", killing_tests=("TS_A.T1", "TS_B.T2"))
    entry = MutantEntry(SHARED, killed, ("FB_A",), ("sha256:ab#c1", "sha256:ab#c2"))
    text = report_to_text(build_report("fake", ScoreMode.CURRENT, [entry], []))
    assert text.endswith(
        "  m_00000001 Fn_S:3:7 AOR * -> +: dead killed by TS_A.T1, TS_B.T2"
        " (plan cases sha256:ab#c1, sha256:ab#c2)\n"
    )
