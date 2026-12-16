"""report/model.py and report/render.py: scores (dead / (dead + live)), current vs last-known
(plan §3.3a), scores per target on the target's own verdicts, line scores, the kill matrix, and
the JSON and console renderers. Expected values are worked out by hand from the entries below.
"""

from __future__ import annotations

import dataclasses

import pytest

from mt4plc.model import Mutant, MutantStatus, SourceRef, Verdict
from mt4plc.report import (
    REPORT_SCHEMA,
    AnalysisInfo,
    KillMatrix,
    MutantEntry,
    Report,
    RunInfo,
    Score,
    ScoreMode,
    TestsEntry,
    build_report,
    report_to_json,
    report_to_text,
    tally,
)
from mt4plc.report.model import kill_matrix, line_scores, outcome_counts, own_verdict
from mt4plc.report.render import describe_tests, format_age, run_label, short_plan

S = MutantStatus


def _v(status: MutantStatus, *, stale: bool = False) -> Verdict:
    return Verdict(status, stale=stale)


# ====================================================================== scores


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


# ====================================================================== entries

# Fn_S is shared by FB_A and FB_B. TS_A kills SHARED; TS_B evaluated it and did not.
SHARED = Mutant("m_00000001", SourceRef("Fn_S", "a.st"), 3, 7, "AOR", "*", "+")
SHARED_2 = Mutant("m_00000003", SourceRef("Fn_S", "a.st"), 3, 9, "ROR", "<", "<=")
OWN = Mutant("m_00000002", SourceRef("FB_B", "b.st", "M"), 9, 2, "ROR", ">", ">=")

KILLED_BY_A = Verdict(
    S.DEAD, run_id="r0001", evaluated_by=("TS_A",), killing_tests=("TS_A.Test_1",), target="FB_A"
)
SURVIVED_B = Verdict(S.LIVE, run_id="r0001", evaluated_by=("TS_B",), target="FB_B")
SHARED_VERDICT = Verdict(
    S.DEAD,
    run_id="r0001",
    evaluated_by=("TS_A", "TS_B"),
    killing_tests=("TS_A.Test_1",),
    targets=(KILLED_BY_A, SURVIVED_B),
)
OWN_LIVE = Verdict(S.LIVE, stale=True, run_id="r0001", evaluated_by=("TS_B",), target="FB_B")
OWN_VERDICT = Verdict(
    S.LIVE, stale=True, run_id="r0001", evaluated_by=("TS_B",), targets=(OWN_LIVE,)
)
# SHARED_2: never run for FB_A, equivalent for FB_B.
NEVER_A = Verdict(S.NEVER_RUN, target="FB_A")
EQUIVALENT_B = Verdict(S.EQUIVALENT, target="FB_B", analysis="v0001")
SHARED_2_VERDICT = Verdict(S.NEVER_RUN, targets=(NEVER_A, EQUIVALENT_B))


def _entries() -> list[MutantEntry]:
    return [
        MutantEntry(
            SHARED,
            SHARED_VERDICT,
            ("FB_A", "FB_B"),
            plan_cases=("sha256:ab#c1",),
            source="x := a * b;",
            mutated="x := a + b;",
        ),
        MutantEntry(OWN, OWN_VERDICT, ("FB_B",)),
        MutantEntry(
            SHARED_2,
            SHARED_2_VERDICT,
            ("FB_A", "FB_B"),
            analyses=(AnalysisInfo("v0001", "FB_B", "equivalent", 1.5),),
        ),
    ]


def test_build_report_scores_each_target_on_its_own_verdicts() -> None:
    report = build_report(
        "fake", ScoreMode.LAST_KNOWN, _entries(), [("FB_A", "TS_A"), ("fb_b", "plan:p.csv")]
    )
    assert report.project == Score(total=3, dead=1, live=1, never_run=1, stale=1)
    a, b = report.targets
    # FB_A owns SHARED (killed by TS_A) and SHARED_2 (never run for FB_A).
    assert (a.fb, a.tests, a.score) == ("FB_A", "TS_A", Score(total=2, dead=1, never_run=1))
    # FB_B: SHARED survived TS_B, OWN live (stale), SHARED_2 equivalent. Names match
    # case-insensitively (IEC identifiers).
    assert (b.fb, b.tests, b.score) == (
        "fb_b",
        "plan:p.csv",
        Score(total=3, live=2, equivalent=1, stale=1),
    )


def test_own_verdict_falls_back_to_the_mutants_verdict() -> None:
    excluded = MutantEntry(OWN, Verdict(S.EXCLUDED), ("FB_B",))
    assert own_verdict(excluded, "FB_B") == Verdict(S.EXCLUDED)
    shared = _entries()[0]
    assert own_verdict(shared, "fb_a") is KILLED_BY_A
    assert own_verdict(shared, "FB_C") is SHARED_VERDICT


def test_line_scores_group_the_mutants_of_a_line() -> None:
    texts = {("a.st", 3): "x := a * b < c;"}
    lines = line_scores(_entries(), ScoreMode.CURRENT, texts)
    first, second = lines
    # sorted by file, then line: a.st:3 before b.st:9
    assert (first.file, first.line, first.pou, first.child) == ("a.st", 3, "Fn_S", None)
    assert first.text == "x := a * b < c;"
    assert first.mutants == ("m_00000001", "m_00000003")
    assert first.score == Score(total=2, dead=1, never_run=1)
    assert dict(first.operators) == {
        "AOR": Score(total=1, dead=1),
        "ROR": Score(total=1, never_run=1),
    }
    assert (second.file, second.line, second.child, second.text) == ("b.st", 9, "M", None)
    # current mode: OWN's stale verdict is counted but not scored, per operator too
    assert second.score == Score(total=1, stale=1)
    assert dict(second.operators) == {"ROR": Score(total=1, stale=1)}


def test_kill_matrix() -> None:
    matrix = kill_matrix(_entries())
    # SHARED_2 was never run: no column.
    assert matrix.tests == ("TS_A.Test_1",)
    assert matrix.mutants == ("m_00000001", "m_00000002")
    assert dict(matrix.kills) == {"TS_A.Test_1": ("m_00000001",)}
    assert dict(matrix.evaluated) == {"TS_A": ("m_00000001",), "TS_B": ("m_00000001", "m_00000002")}
    assert matrix.cell("TS_A.Test_1", "m_00000001") == "killed"
    assert matrix.cell("TS_A.Test_1", "m_00000002") == ""
    other = KillMatrix(evaluated={"TS_B": ("m_00000002",)})
    assert other.cell("TS_B.Test_9", "m_00000002") == "survived"


def test_outcome_counts_are_by_outcome() -> None:
    entries = [
        *_entries(),
        MutantEntry(
            OWN,
            OWN_VERDICT,
            ("FB_B",),
            analyses=(
                AnalysisInfo("v0001", "FB_B", "counterexample"),
                AnalysisInfo("v0002", None, "equivalent"),
            ),
        ),
    ]
    assert outcome_counts(entries) == {"counterexample": 1, "equivalent": 2}
    assert list(outcome_counts(entries)) == ["counterexample", "equivalent"]


def test_report_run_lookup() -> None:
    runs = (RunInfo("r0001", "2026-12-07T10:00:00+00:00", 30.0),)
    report = build_report("fake", ScoreMode.CURRENT, [], [], runs=runs)
    assert report.run("r0001") == runs[0]
    assert report.run("r0002") is None
    assert report.run(None) is None


# ====================================================================== console helpers


@pytest.mark.parametrize(
    ("seconds", "text"),
    [
        (None, "?"),
        (0.0, "<1 min"),
        (59.9, "<1 min"),
        (60.0, "1 min"),
        (3599.0, "59 min"),
        (3600.0, "1 h"),
        (86399.0, "23 h"),
        (86400.0, "1 d"),
        (3 * 86400.0 + 5, "3 d"),
    ],
)
def test_format_age(seconds: float | None, text: str) -> None:
    assert format_age(seconds) == text


def test_short_plan() -> None:
    assert short_plan("sha256:807e84cf8213fbc9") == "807e84cf"  # pragma: allowlist secret - plan id
    assert short_plan("807e84cf8213") == "807e84cf"  # pragma: allowlist secret - plan id


def test_describe_tests() -> None:
    fb = TestsEntry("FB_A", "TS_A", Score(), configured=True)
    assert describe_tests(fb) == "TS_A [configured]"
    plan = TestsEntry(
        "FB_A", "sha256:807e84cf82", Score(), plan="sha256:807e84cf82", origin={"source": "llm"}
    )
    assert describe_tests(plan) == "plan 807e84cf (llm)"
    bare = TestsEntry("FB_A", "sha256:807e84cf82", Score(), plan="sha256:807e84cf82")
    assert describe_tests(bare) == "plan 807e84cf"
    two = dataclasses.replace(plan, origin={"source": "llm", "model": "gpt-5.5"})
    assert describe_tests(two) == "plan 807e84cf (llm:gpt-5.5)"


def test_run_label() -> None:
    runs = (
        RunInfo("r0001", "t", 120.0),
        RunInfo("r0002", "t", None, override="sha256:807e84cf82"),
    )
    report = build_report("fake", ScoreMode.CURRENT, [], [], runs=runs)
    assert run_label(report, None) == ""
    assert run_label(report, "r0001") == "r0001, 2 min ago"
    assert run_label(report, "r0002") == "r0002, ? ago, plan 807e84cf"
    assert run_label(report, "r0009") == "r0009"


# ====================================================================== JSON


def _report() -> Report:
    return build_report(
        "fake",
        ScoreMode.CURRENT,
        _entries(),
        [("FB_A", "TS_A")],
        generated_at="2026-12-07T10:00:00+00:00",
        scope=("FB_A",),
        tests=(TestsEntry("FB_A", "TS_A", Score(total=1, dead=1), configured=True),),
        runs=(RunInfo("r0001", "2026-12-07T09:58:00+00:00", 120.0),),
        texts={("a.st", 3): "x := a * b < c;"},
    )


ZERO = {
    "compile_error": 0,
    "equivalent": 0,
    "excluded": 0,
    "never_run": 0,
    "obsolete": 0,
    "stale": 0,
}


def test_report_json_top_level() -> None:
    data = report_to_json(_report())
    assert REPORT_SCHEMA == "mt4plc.report/1"
    assert list(data) == [
        "schema",
        "platform",
        "scores",
        "generated_at",
        "scope",
        "project",
        "targets",
        "tests",
        "runs",
        "plcverif",
        "lines",
        "sources",
        "kill_matrix",
        "mutants",
    ]
    assert (data["schema"], data["platform"], data["scores"]) == (REPORT_SCHEMA, "fake", "current")
    assert (data["generated_at"], data["scope"]) == ("2026-12-07T10:00:00+00:00", ["FB_A"])


def test_report_json_scores() -> None:
    data = report_to_json(_report())
    # current mode: SHARED dead; OWN stale (counted, not scored); SHARED_2 never run.
    assert data["project"] == {
        "score": 1.0,
        "total": 3,
        "dead": 1,
        "live": 0,
        **ZERO,
        "never_run": 1,
        "stale": 1,
    }
    assert data["targets"] == [
        {"fb": "FB_A", "tests": "TS_A", "score": 1.0, "total": 2, "dead": 1, "live": 0,
         **ZERO, "never_run": 1}
    ]  # fmt: skip
    assert data["tests"] == [
        {"target": "FB_A", "tests": "TS_A", "plan": None, "origin": {}, "configured": True,
         "score": 1.0, "total": 1, "dead": 1, "live": 0, **ZERO}
    ]  # fmt: skip
    assert data["runs"] == [
        {
            "id": "r0001",
            "started_at": "2026-12-07T09:58:00+00:00",
            "age_s": 120.0,
            "override": None,
        }
    ]
    assert data["plcverif"] == {"equivalent": 1}


def test_report_json_lines_sources_and_matrix() -> None:
    data = report_to_json(_report())
    lines = data["lines"]
    assert isinstance(lines, list)
    assert lines[0] == {
        "file": "a.st",
        "line": 3,
        "pou": "Fn_S",
        "child": None,
        "text": "x := a * b < c;",
        "mutants": ["m_00000001", "m_00000003"],
        "score": 1.0,
        "total": 2,
        "dead": 1,
        "live": 0,
        **ZERO,
        "never_run": 1,
        "operators": {
            "AOR": {"score": 1.0, "total": 1, "dead": 1, "live": 0, **ZERO},
            "ROR": {"score": None, "total": 1, "dead": 0, "live": 0, **ZERO, "never_run": 1},
        },
    }
    assert data["sources"] == []  # none given
    assert data["kill_matrix"] == {
        "tests": ["TS_A.Test_1"],
        "mutants": ["m_00000001", "m_00000002"],
        "kills": {"TS_A.Test_1": ["m_00000001"]},
        "evaluated": {"TS_A": ["m_00000001"], "TS_B": ["m_00000001", "m_00000002"]},
    }


def test_report_json_mutants() -> None:
    data = report_to_json(_report())
    mutants = data["mutants"]
    assert isinstance(mutants, list)
    assert mutants[0] == {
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
        "by_target": [
            {"target": "FB_A", "status": "dead", "stale": False, "run": "r0001", "plan": None,
             "analysis": None, "killing_tests": ["TS_A.Test_1"]},
            {"target": "FB_B", "status": "live", "stale": False, "run": "r0001", "plan": None,
             "analysis": None, "killing_tests": []},
        ],
        "analyses": [],
        "source": "x := a * b;",
        "mutated": "x := a + b;",
    }  # fmt: skip
    assert mutants[2]["analyses"] == [
        {"id": "v0001", "target": "FB_B", "outcome": "equivalent", "runtime_s": 1.5}
    ]
    assert (mutants[1]["source"], mutants[1]["mutated"]) == (None, None)


# ====================================================================== console text


def test_report_text() -> None:
    assert report_to_text(_report()) == (
        "mt4plc report (fake), scores: current, targets: FB_A\n"
        "project: 3 mutants, 100.0 % | dead 1 | live 0 | compile_error 0 | equivalent 0"
        " | excluded 0 | never-run 1 | obsolete 0 | stale 1\n"
        "target FB_A (TS_A): 2 mutants, 100.0 % | dead 1 | live 0 | compile_error 0"
        " | equivalent 0 | excluded 0 | never-run 1 | obsolete 0 | stale 0\n"
        "tests and plans:\n"
        "  FB_A TS_A [configured]: 1 mutants, 100.0 % | dead 1 | live 0 | never-run 0\n"
        "plcverif: equivalent 1\n"
        "lines:\n"
        "  a.st:3 2 mutants, 100.0 %  x := a * b < c;\n"
        "  b.st:9 1 mutants, n/a\n"
        "mutants:\n"
        "  m_00000001 Fn_S:3:7 AOR * -> +: dead killed by TS_A.Test_1"
        " (plan cases sha256:ab#c1) [r0001, 2 min ago]\n"
        "      targets: FB_A: dead; FB_B: live\n"
        "  m_00000002 FB_B.M:9:2 ROR > -> >=: live (stale) [r0001, 2 min ago]\n"
        "  m_00000003 Fn_S:3:9 ROR < -> <=: never-run\n"
        "      targets: FB_A: never-run; FB_B: equivalent\n"
        "      plcverif v0001 (FB_B): equivalent\n"
    )


def test_report_text_without_a_score_or_sections() -> None:
    entry = MutantEntry(OWN, Verdict(S.NEVER_RUN), ("FB_B",))
    text = report_to_text(build_report("fake", ScoreMode.CURRENT, [entry], [("FB_B", "TS_B")]))
    assert text.startswith("mt4plc report (fake), scores: current, targets: all\n")
    assert "project: 1 mutants, n/a | dead 0 |" in text
    assert "tests and plans:" not in text
    assert "plcverif:" not in text
    assert text.endswith("mutants:\n  m_00000002 FB_B.M:9:2 ROR > -> >=: never-run\n")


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
    # r0001 is not among the report's runs: its id alone
    assert text.endswith(
        "  m_00000001 Fn_S:3:7 AOR * -> +: dead killed by TS_A.T1, TS_B.T2"
        " (plan cases sha256:ab#c1, sha256:ab#c2) [r0001]\n"
    )


# ====================================================================== mutation triage (phase 6)


def test_build_report_scores_targets_in_the_reports_mode() -> None:
    """As ``test_build_report_scores_each_target_on_its_own_verdicts``, in current mode: FB_B's
    stale verdict on OWN is counted but not scored."""
    report = build_report("fake", ScoreMode.CURRENT, _entries(), [("FB_B", "TS_B")])
    (b,) = report.targets
    assert b.score == Score(total=3, live=1, equivalent=1, stale=1)


def test_build_report_without_a_time_has_an_empty_one() -> None:
    assert build_report("fake", ScoreMode.CURRENT, [], []).generated_at == ""


def test_kill_matrix_columns_are_the_mutants_with_a_run_verdict_or_an_evaluator() -> None:
    """A column needs a run or an evaluating test FB; SHARED_2 has neither. OWN's verdict has a run
    but no evaluator (a schema 1 result), SHARED's an evaluator but no run."""
    entries = [
        MutantEntry(SHARED_2, SHARED_2_VERDICT, ("FB_A",)),
        MutantEntry(OWN, Verdict(S.DEAD, run_id="r0001", killing_tests=("TS_B.T",)), ("FB_B",)),
        MutantEntry(SHARED, Verdict(S.LIVE, evaluated_by=("TS_A",)), ("FB_A",)),
    ]
    matrix = kill_matrix(entries)
    assert matrix.mutants == ("m_00000002", "m_00000001")
    assert dict(matrix.kills) == {"TS_B.T": ("m_00000002",)}
    assert dict(matrix.evaluated) == {"TS_A": ("m_00000001",)}


def test_kill_matrix_cell_takes_the_test_fb_before_the_first_dot() -> None:
    """``qualified_by``: a killing test is ``<test FB>.<test>``; the test's own name may hold a
    dot. A test whose FB evaluated nothing gives empty cells."""
    matrix = KillMatrix(
        tests=("TS_A.Group.Case", "TS_X.T"),
        mutants=("m_1", "m_2"),
        kills={"TS_A.Group.Case": ("m_1",), "TS_X.T": ("m_1",)},
        evaluated={"TS_A": ("m_1", "m_2")},
    )
    assert matrix.cell("TS_A.Group.Case", "m_2") == "survived"
    assert matrix.cell("TS_X.T", "m_1") == "killed"
    assert matrix.cell("TS_X.T", "m_2") == ""


def test_report_text_names_every_target_of_the_scope() -> None:
    report = build_report("fake", ScoreMode.CURRENT, [], [], scope=("FB_A", "FB_B"))
    assert report_to_text(report).startswith(
        "mt4plc report (fake), scores: current, targets: FB_A, FB_B\n"
    )
