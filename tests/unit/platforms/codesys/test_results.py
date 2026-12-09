"""Clean-room tests of ``mt4plc.platforms.codesys.results``
(contract: docs/contracts/codesys-results.md).

Reports are written by a small builder in the layout the contract describes; the recorded CoUnit
reports (``tests/fixtures/codesys_outputs/counit_r6_*.xml``) are used as they are.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from typing import NamedTuple
from xml.sax.saxutils import quoteattr

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from mt4plc.platforms.codesys.results import (
    CoUnitBaselineFailure,
    CoUnitResultParser,
    MutantStatus,
)

OUTPUTS = Path(__file__).resolve().parents[3] / "fixtures" / "codesys_outputs"
R6_EXPECTED = (
    Path(__file__).resolve().parents[3] / "fixtures" / "reference" / "R6_handmade" / "expected.toml"
)
PREFIX = "DEV.Application.MUT_RUNNER."

PARSER = CoUnitResultParser()


class Case(NamedTuple):
    """One testcase: ``outcome`` is ``pass``, ``fail`` or ``error``."""

    name: str | None
    outcome: str = "pass"
    message: str | None = ""
    classname: str | None = None  # None: the suite's


def real(k: int) -> str:
    return f"{PREFIX}fbTestSuiteReal_T{k}"


def mutant(mid: str, k: int) -> str:
    return f"{PREFIX}fbTestSuiteMutant_{mid}_T{k}"


def case_xml(classname: str, case: Case) -> str:
    attrs = []
    if case.name is not None:
        attrs.append(f"name={quoteattr(case.name)}")
    cn = case.classname if case.classname is not None else classname
    attrs.append(f"classname={quoteattr(cn)}")
    attrs.append(f'status="{"PASS" if case.outcome == "pass" else "FAIL"}"')
    inner = ""
    if case.outcome in ("fail", "error"):
        tag = "failure" if case.outcome == "fail" else "error"
        msg = "" if case.message is None else f" message={quoteattr(case.message)}"
        inner = f'<{tag}{msg} type="INT"/>'
    return f"<testcase {' '.join(attrs)}>{inner}</testcase>"


def report(*suites: tuple[str, list[Case]], root_attrs: str = "") -> str:
    parts = [f'<?xml version="1.0" encoding="UTF-8"?><testsuites {root_attrs}>']
    for i, (classname, cases) in enumerate(suites):
        parts.append(f'<testsuite id="{i}" name={quoteattr(classname)}>')
        parts.extend(case_xml(classname, c) for c in cases)
        parts.append("</testsuite>")
    parts.append("</testsuites>")
    return "".join(parts)


def write(tmp_path: Path, text: str, name: str = "r.xml") -> str:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return str(path)


PASS = [Case("t1")]
FAIL = [Case("t1", "fail", "bad")]
ERR = [Case("t1", "error", "boom")]


# ---------------------------------------------------------------------------- MutantStatus


def test_mutant_status_values() -> None:
    assert MutantStatus.LIVE.value == "live"
    assert MutantStatus.DEAD.value == "dead"
    assert MutantStatus.ERROR.value == "error"
    assert {s.value for s in MutantStatus} == {"live", "dead", "error"}
    assert isinstance(MutantStatus.LIVE, str)


# ---------------------------------------------------------------------------- statuses


class TestStatuses:
    def test_all_pass_is_live(self, tmp_path: Path) -> None:
        f = write(
            tmp_path, report((real(1), PASS), (mutant("m_0000000a", 1), [Case("a"), Case("b")]))
        )
        assert PARSER.parse_xunit_statuses(f) == {("m_0000000a", 1): MutantStatus.LIVE}

    def test_a_failure_is_dead(self, tmp_path: Path) -> None:
        f = write(
            tmp_path,
            report((real(1), PASS), (mutant("m_0000000a", 1), [Case("a"), Case("b", "fail", "x")])),
        )
        assert PARSER.parse_xunit_statuses(f) == {("m_0000000a", 1): MutantStatus.DEAD}

    def test_an_error_is_error(self, tmp_path: Path) -> None:
        f = write(
            tmp_path,
            report(
                (real(1), PASS), (mutant("m_0000000a", 1), [Case("a"), Case("b", "error", "x")])
            ),
        )
        assert PARSER.parse_xunit_statuses(f) == {("m_0000000a", 1): MutantStatus.ERROR}

    def test_error_wins_over_dead_wherever_it_is(self, tmp_path: Path) -> None:
        for cases in (
            [Case("a", "fail", "f"), Case("b", "error", "e")],
            [Case("a", "error", "e"), Case("b", "fail", "f")],
            [Case("a", "error", "e"), Case("b"), Case("c", "fail", "f")],
        ):
            f = write(tmp_path, report((real(1), PASS), (mutant("m_0000000a", 1), cases)))
            assert PARSER.parse_xunit_statuses(f)[("m_0000000a", 1)] is MutantStatus.ERROR

    def test_one_key_per_mutant_and_target(self, tmp_path: Path) -> None:
        f = write(
            tmp_path,
            report(
                (real(1), PASS),
                (real(2), PASS),
                (mutant("m_00000001", 1), PASS),
                (mutant("m_00000001", 2), FAIL),
                (mutant("m_00000002", 2), ERR),
                (mutant("m_00000003", 1), FAIL),
            ),
        )
        assert PARSER.parse_xunit_statuses(f) == {
            ("m_00000001", 1): MutantStatus.LIVE,
            ("m_00000001", 2): MutantStatus.DEAD,
            ("m_00000002", 2): MutantStatus.ERROR,
            ("m_00000003", 1): MutantStatus.DEAD,
        }

    def test_the_baseline_suites_are_not_in_the_result(self, tmp_path: Path) -> None:
        f = write(tmp_path, report((real(1), PASS), (real(2), PASS)))
        assert PARSER.parse_xunit_statuses(f) == {}

    def test_testcases_of_one_suite_in_several_testsuite_elements_are_combined(
        self, tmp_path: Path
    ) -> None:
        f = write(
            tmp_path,
            report(
                (real(1), PASS), (mutant("m_0000000a", 1), PASS), (mutant("m_0000000a", 1), FAIL)
            ),
        )
        assert PARSER.parse_xunit_statuses(f) == {("m_0000000a", 1): MutantStatus.DEAD}

    def test_a_suite_prefix_is_optional(self, tmp_path: Path) -> None:
        f = write(
            tmp_path,
            report(
                ("MUT_RUNNER.fbTestSuiteReal_T1", PASS),
                ("MUT_RUNNER.fbTestSuiteMutant_m_0000000a_T1", FAIL),
            ),
        )
        assert PARSER.parse_xunit_statuses(f) == {("m_0000000a", 1): MutantStatus.DEAD}

    def test_a_document_namespace_is_ignored(self, tmp_path: Path) -> None:
        text = report((real(1), PASS), (mutant("m_0000000a", 1), FAIL)).replace(
            "<testsuites ", '<testsuites xmlns="urn:example:junit" ', 1
        )
        f = write(tmp_path, text)
        assert PARSER.parse_xunit_statuses(f) == {("m_0000000a", 1): MutantStatus.DEAD}
        assert PARSER.baseline_targets(f) == {1}

    def test_testcases_deeper_in_the_tree_are_found(self, tmp_path: Path) -> None:
        cn = mutant("m_0000000a", 1)
        text = (
            f'<root><wrap><testsuite><testcase name="t" classname="{cn}"><failure message="x"/></testcase>'  # noqa: E501
            "</testsuite></wrap></root>"
        )
        assert PARSER.parse_xunit_statuses(write(tmp_path, text), check_baseline=False) == {
            ("m_0000000a", 1): MutantStatus.DEAD
        }

    def test_a_testcase_without_classname_is_ignored(self, tmp_path: Path) -> None:
        text = '<testsuites><testsuite><testcase name="t"><failure message="x"/></testcase></testsuite></testsuites>'  # noqa: E501
        f = write(tmp_path, text)
        assert PARSER.parse_xunit_statuses(f) == {}
        assert PARSER.baseline_targets(f) == set()

    def test_empty_document_has_no_results(self, tmp_path: Path) -> None:
        f = write(tmp_path, "<testsuites/>")
        assert PARSER.parse_xunit_statuses(f) == {}
        assert PARSER.parse_xunit_report(f) == {}
        assert PARSER.baseline_targets(f) == set()
        assert PARSER.baseline_failures(f) == {}


class TestSuiteNameMatching:
    """A suite name followed by a letter, digit or ``_`` is a different suite."""

    def test_longer_target_number_is_a_different_target(self, tmp_path: Path) -> None:
        f = write(
            tmp_path, report((mutant("m_0000000a", 12), FAIL), (mutant("m_0000000b", 1), PASS))
        )
        assert PARSER.parse_xunit_statuses(f, check_baseline=False) == {
            ("m_0000000a", 12): MutantStatus.DEAD,
            ("m_0000000b", 1): MutantStatus.LIVE,
        }

    @pytest.mark.parametrize("tail", ["x", "_", "7", "Z", "_x"])
    def test_a_suffix_after_the_target_number_is_no_match(self, tmp_path: Path, tail: str) -> None:
        f = write(tmp_path, report((f"{PREFIX}fbTestSuiteMutant_m_0000000a_T1{tail}", FAIL)))
        statuses = PARSER.parse_xunit_statuses(f, check_baseline=False)
        assert ("m_0000000a", 1) not in statuses
        assert all(k[1] != 1 or k[0] != "m_0000000a" for k in statuses)

    @pytest.mark.parametrize("tail", ["x", "_", "Z", "_x"])
    def test_a_suffix_after_the_baseline_target_is_no_match(
        self, tmp_path: Path, tail: str
    ) -> None:
        f = write(tmp_path, report((f"{PREFIX}fbTestSuiteReal_T1{tail}", [Case("t", "fail", "m")])))
        assert PARSER.baseline_targets(f) == set()
        assert PARSER.baseline_failures(f) == {}
        assert PARSER.parse_xunit_statuses(f) == {}

    def test_baseline_target_12_is_not_target_1(self, tmp_path: Path) -> None:
        f = write(tmp_path, report((real(12), [Case("t", "fail", "m")])))
        assert PARSER.baseline_targets(f) == {12}
        assert PARSER.baseline_failures(f) == {12: ("t: m",)}

    @pytest.mark.parametrize(
        "mid", ["m_0000000", "m_000000000", "m_0000000g", "0000000a", "m_ABCDEF01", "uuid_x"]
    )
    def test_ids_that_are_not_m_and_eight_lower_case_hex_digits_are_no_match(
        self, tmp_path: Path, mid: str
    ) -> None:
        f = write(tmp_path, report((f"{PREFIX}fbTestSuiteMutant_{mid}_T1", FAIL)))
        assert PARSER.parse_xunit_statuses(f, check_baseline=False) == {}

    def test_old_tool_suite_names_do_not_match(self, tmp_path: Path) -> None:
        f = write(
            tmp_path,
            report(
                ("Dev.Application.MUT_RUNNER.fbTestSuiteReal", [Case("t", "fail", "m")]),
                ("Dev.Application.MUT_RUNNER.fbTestSuiteMutant_2b3c4d5e_aaaa_bbbb_cccc_dddd", FAIL),
            ),
        )
        assert PARSER.parse_xunit_statuses(f) == {}
        assert PARSER.baseline_targets(f) == set()

    def test_other_suites_are_ignored(self, tmp_path: Path) -> None:
        f = write(
            tmp_path,
            report(("Other.Suite", FAIL), (mutant("m_0000000a", 1), PASS), (real(1), PASS)),
        )
        assert PARSER.parse_xunit_statuses(f) == {("m_0000000a", 1): MutantStatus.LIVE}


# ---------------------------------------------------------------------------- baseline


class TestBaseline:
    def test_a_failing_baseline_testcase_raises_first(self, tmp_path: Path) -> None:
        f = write(
            tmp_path,
            report((real(1), [Case("t_a", "fail", "wrong")]), (mutant("m_0000000a", 1), FAIL)),
        )
        with pytest.raises(CoUnitBaselineFailure) as exc:
            PARSER.parse_xunit_statuses(f)
        assert exc.value.failures == {1: ("t_a: wrong",)}

    def test_an_erroring_baseline_testcase_raises(self, tmp_path: Path) -> None:
        f = write(tmp_path, report((real(1), [Case("t_a", "error", "boom")])))
        with pytest.raises(CoUnitBaselineFailure) as exc:
            PARSER.parse_xunit_statuses(f)
        assert exc.value.failures == {1: ("t_a: boom",)}

    def test_check_baseline_false_skips_the_check(self, tmp_path: Path) -> None:
        f = write(
            tmp_path,
            report((real(1), [Case("t_a", "fail", "wrong")]), (mutant("m_0000000a", 1), PASS)),
        )
        assert PARSER.parse_xunit_statuses(f, check_baseline=False) == {
            ("m_0000000a", 1): MutantStatus.LIVE
        }

    def test_parse_xunit_report_checks_the_baseline(self, tmp_path: Path) -> None:
        f = write(
            tmp_path,
            report((real(2), [Case("t_a", "fail", "wrong")]), (mutant("m_0000000a", 2), PASS)),
        )
        with pytest.raises(CoUnitBaselineFailure):
            PARSER.parse_xunit_report(f)

    def test_the_message(self, tmp_path: Path) -> None:
        f = write(
            tmp_path,
            report(
                (real(2), [Case("tb", "error", "e-msg")]),
                (real(1), [Case("ta", "fail", "f-msg")]),
            ),
        )
        with pytest.raises(CoUnitBaselineFailure) as exc:
            PARSER.parse_xunit_statuses(f)
        assert str(exc.value) == (
            "Original CoUnit test suite failed; mutation results are invalid. "
            "2 baseline test(s) failed: T1: ta: f-msg; T2: tb: e-msg"
        )

    def test_the_message_counts_all_failing_testcases(self, tmp_path: Path) -> None:
        f = write(
            tmp_path,
            report((real(1), [Case("a", "fail", "x"), Case("b"), Case("c", "fail", "y")])),
        )
        with pytest.raises(CoUnitBaselineFailure) as exc:
            PARSER.parse_xunit_statuses(f)
        text = str(exc.value)
        assert text.startswith(
            "Original CoUnit test suite failed; mutation results are invalid. 2 baseline test(s) failed:"  # noqa: E501
        )
        assert "a: x" in text
        assert "c: y" in text
        assert "b" not in text.split("failed:", 1)[1].replace("baseline", "")

    def test_the_failure_class_is_built_from_a_dict(self) -> None:
        exc = CoUnitBaselineFailure({3: ("c",), 1: ("a: m",)})
        assert exc.failures == {3: ("c",), 1: ("a: m",)}
        assert isinstance(exc, Exception)
        assert str(exc) == (
            "Original CoUnit test suite failed; mutation results are invalid. "
            "2 baseline test(s) failed: T1: a: m; T3: c"
        )

    def test_a_passing_baseline_raises_nothing(self, tmp_path: Path) -> None:
        f = write(tmp_path, report((real(1), PASS), (real(2), PASS)))
        assert PARSER.parse_xunit_statuses(f) == {}

    def test_baseline_targets(self, tmp_path: Path) -> None:
        f = write(
            tmp_path,
            report(
                (real(3), PASS), (real(1), FAIL), (mutant("m_0000000a", 2), PASS), (real(1), PASS)
            ),
        )
        assert PARSER.baseline_targets(f) == {1, 3}

    def test_a_baseline_suite_without_testcases_is_not_a_target(self, tmp_path: Path) -> None:
        f = write(tmp_path, report((real(1), []), (real(2), PASS)))
        assert PARSER.baseline_targets(f) == {2}


class TestBaselineFailures:
    @pytest.mark.parametrize(
        ("case", "entry"),
        [
            (Case("t", "fail", "msg"), "t: msg"),
            (Case("t", "error", "msg"), "t: msg"),
            (Case("t", "fail", ""), "t"),
            (Case("t", "fail", None), "t"),
            (Case("t", "error", ""), "t"),
            (Case(None, "fail", ""), "<unnamed test>"),
            (Case(None, "fail", "msg"), "<unnamed test>: msg"),
        ],
    )
    def test_entry_formats(self, tmp_path: Path, case: Case, entry: str) -> None:
        f = write(tmp_path, report((real(1), [case])))
        assert PARSER.baseline_failures(f) == {1: (entry,)}

    def test_the_error_message_wins_over_the_failure_message(self, tmp_path: Path) -> None:
        cn = real(1)
        text = (
            f'<testsuites><testsuite><testcase name="t" classname="{cn}">'
            '<failure message="from failure"/><error message="from error"/></testcase></testsuite></testsuites>'  # noqa: E501
        )
        assert PARSER.baseline_failures(write(tmp_path, text)) == {1: ("t: from error",)}

    def test_the_failure_message_is_used_when_there_is_no_error(self, tmp_path: Path) -> None:
        cn = real(1)
        text = (
            f'<testsuites><testsuite><testcase name="t" classname="{cn}">'
            '<failure message="from failure"/></testcase></testsuite></testsuites>'
        )
        assert PARSER.baseline_failures(write(tmp_path, text)) == {1: ("t: from failure",)}

    def test_report_order_and_per_target_grouping(self, tmp_path: Path) -> None:
        f = write(
            tmp_path,
            report(
                (real(2), [Case("b1", "fail", "x"), Case("ok"), Case("b2", "error", "y")]),
                (real(1), [Case("a1", "fail", "z")]),
                (real(3), PASS),
            ),
        )
        failures = PARSER.baseline_failures(f)
        assert failures == {2: ("b1: x", "b2: y"), 1: ("a1: z",)}
        assert isinstance(failures[2], tuple)
        assert 3 not in failures

    def test_mutant_failures_are_not_baseline_failures(self, tmp_path: Path) -> None:
        f = write(tmp_path, report((real(1), PASS), (mutant("m_0000000a", 1), FAIL)))
        assert PARSER.baseline_failures(f) == {}

    def test_entries_of_one_target_in_one_message(self, tmp_path: Path) -> None:
        f = write(tmp_path, report((real(1), [Case("a", "fail", "x"), Case("b", "fail", "y")])))
        with pytest.raises(CoUnitBaselineFailure) as exc:
            PARSER.parse_xunit_statuses(f)
        assert exc.value.failures == {1: ("a: x", "b: y")}
        assert "2 baseline test(s) failed" in str(exc.value)


# ---------------------------------------------------------------------------- parse_xunit_report


class TestReportBools:
    def test_true_where_live(self, tmp_path: Path) -> None:
        f = write(
            tmp_path,
            report(
                (real(1), PASS),
                (mutant("m_00000001", 1), PASS),
                (mutant("m_00000002", 1), FAIL),
                (mutant("m_00000003", 1), ERR),
            ),
        )
        assert PARSER.parse_xunit_report(f) == {
            ("m_00000001", 1): True,
            ("m_00000002", 1): False,
            ("m_00000003", 1): False,
        }


# ---------------------------------------------------------------------------- unreadable input


class TestUnreadable:
    @pytest.mark.parametrize(
        "method",
        ["parse_xunit_statuses", "parse_xunit_report", "baseline_targets", "baseline_failures"],
    )
    def test_missing_file(self, tmp_path: Path, method: str) -> None:
        with pytest.raises(OSError, match="nope"):
            getattr(PARSER, method)(str(tmp_path / "nope.xml"))

    @pytest.mark.parametrize(
        "method",
        ["parse_xunit_statuses", "parse_xunit_report", "baseline_targets", "baseline_failures"],
    )
    @pytest.mark.parametrize("text", ["", "<testsuites><testsuite>", "not xml at all", "<a></b>"])
    def test_malformed_xml(self, tmp_path: Path, method: str, text: str) -> None:
        with pytest.raises(ET.ParseError):
            getattr(PARSER, method)(write(tmp_path, text))


# ---------------------------------------------------------------------------- recorded reports


@pytest.fixture(scope="module")
def run_all() -> dict[tuple[str, int], MutantStatus]:
    return PARSER.parse_xunit_statuses(str(OUTPUTS / "counit_r6_run_all.xml"))


class TestRecordedReports:
    def test_baseline_valve(self) -> None:
        path = str(OUTPUTS / "counit_r6_baseline_valve.xml")
        assert PARSER.baseline_targets(path) == {1}
        assert PARSER.baseline_failures(path) == {}
        assert PARSER.parse_xunit_statuses(path) == {}
        assert PARSER.parse_xunit_report(path) == {}

    def test_baseline_pump_with_the_unprefixed_suite_name(self) -> None:
        path = str(OUTPUTS / "counit_r6_baseline_pump.xml")
        assert PARSER.baseline_targets(path) == {1}
        assert PARSER.baseline_failures(path) == {}
        assert PARSER.parse_xunit_statuses(path) == {}

    def test_run_all_baseline(self) -> None:
        path = str(OUTPUTS / "counit_r6_run_all.xml")
        assert PARSER.baseline_targets(path) == {1, 2}
        assert PARSER.baseline_failures(path) == {}

    def test_run_all_suite_counts(self, run_all: dict[tuple[str, int], MutantStatus]) -> None:
        """SOURCE.md: 38 suites = 2 baseline + 36 mutant suites (24 for target 1, 12 for 2)."""
        assert len(run_all) == 36
        assert sum(1 for _, k in run_all if k == 1) == 24
        assert sum(1 for _, k in run_all if k == 2) == 12
        assert all(re.fullmatch(r"m_[0-9a-f]{8}", mid) for mid, _ in run_all)
        assert len({mid for mid, _ in run_all}) == 28  # 29 mutants minus the compile error (B9)

    def test_run_all_has_no_error_status(
        self, run_all: dict[tuple[str, int], MutantStatus]
    ) -> None:
        assert MutantStatus.ERROR not in run_all.values()

    def test_run_all_verdicts_per_mutant_match_the_hand_worked_counts(
        self, run_all: dict[tuple[str, int], MutantStatus]
    ) -> None:
        """R6 expected.toml: of the 28 evaluated mutants 22 are dead and 6 live (a mutant is dead if
        any evaluating suite has a failing test)."""
        counts = _expected_counts()
        per_mutant: dict[str, list[MutantStatus]] = defaultdict(list)
        for (mid, _k), status in run_all.items():
            per_mutant[mid].append(status)
        dead = sum(1 for v in per_mutant.values() if MutantStatus.DEAD in v)
        live = sum(1 for v in per_mutant.values() if all(s is MutantStatus.LIVE for s in v))
        assert (dead, live) == (counts["dead"], counts["live"])

    def test_run_all_failure_elements_total_49(self) -> None:
        """SOURCE.md: 49 ``<failure>`` elements, all in mutant suites."""
        text = (OUTPUTS / "counit_r6_run_all.xml").read_text(encoding="utf-8")
        assert len(re.findall(r"<failure\b", text)) == 49
        assert len(re.findall(r"<testcase\b", text)) == 139

    def test_the_boolean_report_agrees(self, run_all: dict[tuple[str, int], MutantStatus]) -> None:
        live = PARSER.parse_xunit_report(str(OUTPUTS / "counit_r6_run_all.xml"))
        assert live == {key: status is MutantStatus.LIVE for key, status in run_all.items()}


def _expected_counts() -> dict[str, int]:
    """``dead`` and ``live`` from R6's hand-worked ``[counts]`` table."""
    import tomllib

    data = tomllib.loads(R6_EXPECTED.read_text(encoding="utf-8"))
    return {"dead": int(data["counts"]["dead"]), "live": int(data["counts"]["live"])}


# ---------------------------------------------------------------------------- properties

ids = st.text(alphabet="0123456789abcdef", min_size=8, max_size=8).map(lambda h: f"m_{h}")
outcomes = st.lists(st.sampled_from(["pass", "fail", "error"]), min_size=1, max_size=4)


@settings(deadline=None, max_examples=40)
@given(
    plan=st.dictionaries(
        st.tuples(ids, st.integers(min_value=1, max_value=14)), outcomes, max_size=8
    ),
)
def test_status_is_the_strongest_outcome_of_the_suite(
    plan: dict[tuple[str, int], list[str]],
) -> None:
    import tempfile

    suites: list[tuple[str, list[Case]]] = [(real(k), PASS) for k in {k for _, k in plan} or {1}]
    for (mid, k), outs in plan.items():
        suites.append((mutant(mid, k), [Case(f"t{i}", o, "m") for i, o in enumerate(outs)]))
    with tempfile.TemporaryDirectory() as d:
        path = write(Path(d), report(*suites))
        statuses = PARSER.parse_xunit_statuses(path)
        bools = PARSER.parse_xunit_report(path)
    expected = {}
    for key, outs in plan.items():
        if "error" in outs:
            expected[key] = MutantStatus.ERROR
        elif "fail" in outs:
            expected[key] = MutantStatus.DEAD
        else:
            expected[key] = MutantStatus.LIVE
    assert statuses == expected
    assert bools == {key: s is MutantStatus.LIVE for key, s in expected.items()}


@settings(deadline=None, max_examples=30)
@given(
    ks=st.dictionaries(
        st.integers(min_value=1, max_value=15),
        st.lists(st.text(alphabet="abcXYZ_ 09", min_size=1, max_size=6), min_size=1, max_size=3),
        min_size=1,
        max_size=4,
    )
)
def test_baseline_failures_match_what_was_written(ks: dict[int, list[str]]) -> None:
    import tempfile

    suites = [(real(k), [Case(n, "fail", "bad") for n in names]) for k, names in ks.items()]
    with tempfile.TemporaryDirectory() as d:
        path = write(Path(d), report(*suites))
        failures = PARSER.baseline_failures(path)
        targets = PARSER.baseline_targets(path)
        with pytest.raises(CoUnitBaselineFailure) as exc:
            PARSER.parse_xunit_statuses(path)
    assert failures == {k: tuple(f"{n}: bad" for n in names) for k, names in ks.items()}
    assert targets == set(ks)
    assert exc.value.failures == failures
    total = sum(len(v) for v in ks.values())
    assert f"{total} baseline test(s) failed" in str(exc.value)


# ------------------------------------------------------------------ mutation triage clauses


NS = 'xmlns="urn:x"'


def namespaced(text: str) -> str:
    return text.replace("<testsuites ", f"<testsuites {NS} ", 1)


class TestRT1NamespacedReports:
    SUITES = (
        (real(1), PASS),
        (real(2), PASS),
        (mutant("m_00000001", 1), PASS),
        (mutant("m_00000002", 1), FAIL),
        (mutant("m_00000003", 2), ERR),
        (mutant("m_00000004", 2), [Case("a"), Case("b", "fail", "x"), Case("c", "error", "y")]),
    )

    def test_statuses_are_the_same_with_and_without_the_namespace(self, tmp_path: Path) -> None:
        plain = write(tmp_path, report(*self.SUITES), "plain.xml")
        ns = write(tmp_path, namespaced(report(*self.SUITES)), "ns.xml")
        expected = {
            ("m_00000001", 1): MutantStatus.LIVE,
            ("m_00000002", 1): MutantStatus.DEAD,
            ("m_00000003", 2): MutantStatus.ERROR,
            ("m_00000004", 2): MutantStatus.ERROR,
        }
        assert PARSER.parse_xunit_statuses(plain) == expected
        assert PARSER.parse_xunit_statuses(ns) == expected

    def test_baseline_targets_are_the_same_with_and_without_the_namespace(
        self, tmp_path: Path
    ) -> None:
        ns = write(tmp_path, namespaced(report(*self.SUITES)))
        assert PARSER.baseline_targets(ns) == {1, 2}

    def test_the_boolean_report_agrees_under_a_namespace(self, tmp_path: Path) -> None:
        ns = write(tmp_path, namespaced(report(*self.SUITES)))
        assert PARSER.parse_xunit_report(ns) == {
            ("m_00000001", 1): True,
            ("m_00000002", 1): False,
            ("m_00000003", 2): False,
            ("m_00000004", 2): False,
        }

    def test_a_prefixed_namespace_is_ignored_too(self, tmp_path: Path) -> None:
        text = (
            '<x:testsuites xmlns:x="urn:x"><x:testsuite>'
            f'<x:testcase name="t" classname="{mutant("m_0000000a", 1)}">'
            '<x:failure message="m"/></x:testcase></x:testsuite></x:testsuites>'
        )
        f = write(tmp_path, text)
        assert PARSER.parse_xunit_statuses(f, check_baseline=False) == {
            ("m_0000000a", 1): MutantStatus.DEAD
        }

    def test_quirk_a_namespaced_failure_in_a_baseline_testcase_is_not_seen(
        self, tmp_path: Path
    ) -> None:
        f = write(tmp_path, namespaced(report((real(1), [Case("t", "fail", "m")]))))
        assert PARSER.baseline_failures(f) == {}
        assert PARSER.parse_xunit_statuses(f) == {}  # the baseline check does not raise
        assert PARSER.baseline_targets(f) == {1}

    def test_quirk_a_namespaced_error_in_a_baseline_testcase_is_not_seen(
        self, tmp_path: Path
    ) -> None:
        f = write(tmp_path, namespaced(report((real(1), [Case("t", "error", "m")]))))
        assert PARSER.baseline_failures(f) == {}

    def test_a_baseline_failure_without_a_namespace_counts_in_a_namespaced_report(
        self, tmp_path: Path
    ) -> None:
        cn = real(1)
        text = (
            f'<testsuites {NS}><testsuite><testcase name="t" classname="{cn}">'
            '<failure xmlns="" message="m"/></testcase></testsuite></testsuites>'
        )
        f = write(tmp_path, text)
        assert PARSER.baseline_failures(f) == {1: ("t: m",)}
        with pytest.raises(CoUnitBaselineFailure) as exc:
            PARSER.parse_xunit_statuses(f)
        assert exc.value.failures == {1: ("t: m",)}

    def test_a_no_namespace_error_beats_the_failure_in_a_namespaced_report(
        self, tmp_path: Path
    ) -> None:
        cn = real(1)
        text = (
            f'<testsuites {NS}><testsuite><testcase name="t" classname="{cn}">'
            '<failure xmlns="" message="f"/><error xmlns="" message="e"/></testcase>'
            "</testsuite></testsuites>"
        )
        assert PARSER.baseline_failures(write(tmp_path, text)) == {1: ("t: e",)}


class TestRT2OtherTestcasesDoNotHideBaselineFailures:
    @pytest.mark.parametrize(
        "before",
        [
            [(mutant("m_0000000a", 1), PASS)],
            [(mutant("m_0000000a", 1), FAIL)],
            [("Other.Suite", FAIL)],
            [(real(2), PASS)],
            [(mutant("m_0000000a", 1), FAIL), (mutant("m_0000000b", 2), ERR), ("Other", PASS)],
        ],
    )
    def test_baseline_failures_after_other_suites_are_reported(
        self, tmp_path: Path, before: list[tuple[str, list[Case]]]
    ) -> None:
        f = write(tmp_path, report(*before, (real(1), [Case("t", "fail", "m")])))
        assert PARSER.baseline_failures(f) == {1: ("t: m",)}
        with pytest.raises(CoUnitBaselineFailure):
            PARSER.parse_xunit_statuses(f)

    def test_testcases_without_a_classname_before_a_failing_baseline_testcase(
        self, tmp_path: Path
    ) -> None:
        cn = real(1)
        text = (
            '<testsuites><testsuite><testcase name="orphan"><failure message="o"/></testcase>'
            '<testcase name="orphan2"/>'
            f'<testcase name="t" classname="{cn}"><failure message="m"/></testcase>'
            "</testsuite></testsuites>"
        )
        assert PARSER.baseline_failures(write(tmp_path, text)) == {1: ("t: m",)}

    def test_other_testcases_between_failing_baseline_testcases(self, tmp_path: Path) -> None:
        f = write(
            tmp_path,
            report(
                (real(1), [Case("a", "fail", "x")]),
                (mutant("m_0000000a", 1), FAIL),
                (real(1), [Case("b", "error", "y")]),
                ("Other", FAIL),
                (real(3), [Case("c", "fail", "z")]),
            ),
        )
        assert PARSER.baseline_failures(f) == {1: ("a: x", "b: y"), 3: ("c: z",)}

    def test_a_passing_baseline_testcase_in_between_changes_nothing(self, tmp_path: Path) -> None:
        f = write(
            tmp_path,
            report((real(1), [Case("ok"), Case("a", "fail", "x"), Case("ok2")])),
        )
        assert PARSER.baseline_failures(f) == {1: ("a: x",)}
