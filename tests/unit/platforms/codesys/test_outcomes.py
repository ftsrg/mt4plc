"""Reading tool outputs: c4-cli diagnostics (recorded logs), xUnit verdicts, versions, inventory.

Expected values are read off the recorded logs by hand (``tests/fixtures/codesys_outputs``,
``SOURCE.md``) or follow from the CoUnit report layout (plan §3.3a).
"""

from __future__ import annotations

import textwrap
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from mt4plc.errors import ToolFailure
from mt4plc.model import MutantResult, MutantStatus
from mt4plc.platforms.codesys.outcomes import (
    RunTarget,
    code_generator,
    diagnostics,
    evaluate,
    gate_errors,
    inventory,
)

OUTPUTS = Path(__file__).parents[3] / "fixtures" / "codesys_outputs"
SUITE = "CODESYS_Control_Win_V3_x64_v3_5_21_5.Application.MUT_RUNNER."


def _read(name: str) -> str:
    return (OUTPUTS / name).read_text(encoding="utf-8")


# ---------------------------------------------------------------------- c4-cli diagnostics
def test_r4_gate_log_has_twelve_type_errors_with_unwrapped_locations() -> None:
    found = diagnostics(_read("c4cli_r4_gate_type_errors.log"))
    assert len(found) == 12  # "Build complete -- 12 errors"
    pattern = ["UDINT/TIME", "TIME/UDINT", "TIME/UDINT"] * 4
    for diagnostic, kinds in zip(found, pattern, strict=True):
        source, target = kinds.split("/")
        assert diagnostic.message == f"Cannot convert type '{source}' to type '{target}'"
        assert len(diagnostic.locations) == 1
    first = found[0].locations[0]
    assert first.endswith(
        "\\Mutants\\GEN_SIN_Mut_ec4c3409_82de_4db4_a008_3e7ecf762be0.fb.st^\\Call.meth.st"
        " (6, 2, length: 2)"
    )
    assert str(found[0]) == "Call.meth.st line 6: Cannot convert type 'UDINT' to type 'TIME'"
    assert str(found[-1]) == "Call.meth.st line 25: Cannot convert type 'TIME' to type 'UDINT'"


def test_old_tool_ids_are_not_mutant_ids() -> None:
    by_mutant, unmapped = gate_errors(_read("c4cli_r4_gate_type_errors.log"))
    assert by_mutant == {}
    assert len(unmapped) == 12


def _with_mt4plc_ids(log: str) -> str:
    """The R4 log as mt4plc would see it: old object ids replaced by mt4plc ids, rewrapped at 80."""
    ids = {
        "ec4c3409_82de_4db4_a008_3e7ecf762be0": "m_000000a1",
        "9ddb78bf_711f_40f8_a1db_20e21e3cdcdf": "m_000000a2",
        "2983a716_f7a3_4a70_a657_409a1e75f357": "m_000000a3",
        "41fbc91e_5444_4764_ab8e_fb9caa5f1da5": "m_000000a4",
    }
    out: list[str] = []
    logical: list[str] = []
    previous = 0
    for line in log.splitlines():
        if logical and previous == 80:
            logical[-1] += line
        else:
            logical.append(line)
        previous = len(line)
    for line in logical:
        renamed = line
        for old, new in ids.items():
            renamed = renamed.replace(f"GEN_SIN_Mut_{old}", f"GEN_SIN_Mut_{new}")
        out.extend(renamed[i : i + 80] for i in range(0, max(len(renamed), 1), 80))
    return "\n".join(out)


def test_r4_type_errors_map_to_their_four_mutants() -> None:
    by_mutant, unmapped = gate_errors(_with_mt4plc_ids(_read("c4cli_r4_gate_type_errors.log")))
    assert unmapped == ()
    both = (
        "Cannot convert type 'UDINT' to type 'TIME'",
        "Cannot convert type 'TIME' to type 'UDINT'",
    )
    assert by_mutant == {f"m_000000a{n}": both for n in (1, 2, 3, 4)}


def test_r6_probe_errors_are_not_in_mutants() -> None:
    log = _read("c4cli_r6_probe_errors.log")
    found = diagnostics(log)
    assert len(found) == 20  # "Build complete -- 20 errors"
    assert str(found[0]) == "PLC_PRG.prg.st line 11: 'G1.x' is no valid assignment target"
    assert str(found[1]) == "PLC_PRG.prg.st line 11: Identifier 'G1' not defined"
    related = found[15]
    assert related.message == "'A1' is no component of 'FB_Valve'"
    assert related.locations[1].startswith("Related position ")
    by_mutant, unmapped = gate_errors(log)
    assert by_mutant == {}
    assert len(unmapped) == 20


def test_a_successful_compile_has_no_diagnostics() -> None:
    assert diagnostics(_read("c4cli_r6_harness_ok.log")) == ()


def test_helper_copies_map_to_their_mutant() -> None:
    output = (
        "Cannot convert type 'BOOL' to type 'INT' \n"
        "C:\\w\\g1.fbsdev\\Application.iecapp^\\Mutants\\Fn_Clamp_HMut_m_0000beef.fn.st (9, 4, len"
        "gth: 2)\n"
    )
    assert gate_errors(output) == (
        {"m_0000beef": ("Cannot convert type 'BOOL' to type 'INT'",)},
        (),
    )


def test_a_diagnostic_without_a_position_prints_its_message() -> None:
    found = diagnostics("Something odd \nRelated position C:\\x\\Y.fb.st\n")
    assert [str(d) for d in found] == ["Something odd"]


def test_code_generator_reads_the_wrapped_version_line() -> None:
    assert code_generator(_read("c4cli_r6_harness_ok.log")) == (
        "CODESYS.C4.Codex86-64.Ap.Codex86-64.Impl 3.5.22.30"
    )
    assert code_generator(_read("c4cli_r4_gate_type_errors.log")) is None


# Review fix H1: c4-cli word-wraps; no line length may be assumed.
R6_GATE = (
    {
        "m_ed131edd": (
            "Cannot convert type 'UDINT' to type 'TIME'",
            "Cannot convert type 'TIME' to type 'UDINT'",
        )
    },
    (),
)


def _rewrapped_r6_gate(name_length: int) -> str:
    """The recorded R6 gate log for a user name of ``name_length`` characters, wrapped anew.

    In the recorded log each location is one 80-character line and its rest (checked by hand);
    the wrapping model is ``textwrap`` at 80 columns, breaking words longer than a line.
    """
    physical = _read("c4cli_r6_gate_type_errors.log").splitlines()
    logical: list[str] = []
    joining = False
    for line in physical:
        if joining:
            logical[-1] += line
        else:
            logical.append(line)
        joining = len(line) == 80
    out: list[str] = []
    for line in logical:
        renamed = line.replace("\\Users\\xxxxx\\", "\\Users\\" + "x" * name_length + "\\")
        out.extend(textwrap.wrap(renamed, width=80, break_on_hyphens=False) or [""])
    return "\n".join(out)


@pytest.mark.parametrize("name_length", range(5, 41))
def test_rewrapped_r6_gate_maps_the_time_mutant_for_any_user_name(name_length: int) -> None:
    log = _rewrapped_r6_gate(name_length)
    assert gate_errors(log) == R6_GATE
    assert [str(d) for d in diagnostics(log)] == [
        "Call.meth.st line 12: Cannot convert type 'UDINT' to type 'TIME'",
        "Call.meth.st line 12: Cannot convert type 'TIME' to type 'UDINT'",
        "Call.meth.st line 12: Cannot convert type 'TIME' to type 'UDINT'",
    ]


@pytest.mark.parametrize("total", [80, 160, 240])
def test_a_location_of_exactly_80_k_characters_ends_there(total: int) -> None:
    tail = "Mutants\\FB_Mut_m_0000000a.fb.st^\\Call.meth.st (3, 0, length: 2)"
    location = "C:\\" + "w" * (total - 3 - len(tail) - 1) + "\\" + tail
    assert len(location) == total
    wrapped = [location[i : i + 80] for i in range(0, total, 80)]
    output = "\n".join(
        [
            "Generate code...",
            "Cannot convert type 'BOOL' to type 'INT' ",
            *wrapped,
            "Identifier 'x' not defined ",
            "C:\\w\\Mutants\\FB_Mut_m_0000000b.fb.st^\\Call.meth.st (4, 0, length: 1)",
            "Build complete -- 2 errors, 0 warnings : No download possible",
        ]
    )
    assert gate_errors(output) == (
        {
            "m_0000000a": ("Cannot convert type 'BOOL' to type 'INT'",),
            "m_0000000b": ("Identifier 'x' not defined",),
        },
        (),
    )


def test_a_location_whose_position_is_wrapped_inside_is_one_location() -> None:
    output = (
        "Identifier 'x' not defined \n"
        "C:\\w\\Mutants\\FB_Mut_m_0000000a.fb.st^\\Call.meth.st (12, \n"
        "0, length: \n"
        "11)\n"
    )
    found = diagnostics(output)
    assert [str(d) for d in found] == ["Call.meth.st line 12: Identifier 'x' not defined"]
    assert found[0].mutant_ids == frozenset({"m_0000000a"})


def test_a_wrapped_message_is_joined_and_progress_lines_stay_out() -> None:
    first = "Program name, function or function block instance expected instead of "
    second = "'a_rather_long_instance_name.Member' "
    output = "\n".join(
        [
            "Generate code...",
            first,
            second,
            "C:\\w\\PLC_PRG.prg.st (18, 0, length: 4)",
        ]
    )
    assert [d.message for d in diagnostics(output)] == [(first + second).strip()]


def test_recorded_conversion_errors_are_five_errors_in_no_mutant() -> None:
    # The phase 4 review probe (SOURCE.md): implicit narrowing conversions are errors in c4-cli.
    log = _read("c4cli_r6_conversion_errors.log")
    assert [d.message for d in diagnostics(log)] == [
        "Cannot convert type 'DINT' to type 'INT'",
        "Cannot convert type 'INT' to type 'BYTE'",
        "Cannot convert type 'REAL' to type 'INT'",
        "Cannot convert type 'Unknown type: 'noSuchVariable'' to type 'INT'",
        "Identifier 'noSuchVariable' not defined",
    ]
    by_mutant, unmapped = gate_errors(log)
    assert by_mutant == {}
    assert len(unmapped) == 5  # "Build complete -- 5 errors, 0 warnings"


# Review fix H2: only errors count, and c4-cli's error count must match.
def test_a_message_reported_in_future_versions_is_not_an_error() -> None:
    output = (
        "An error will be reported in future versions: implicit conversion \n"
        "C:\\w\\Mutants\\FB_Mut_m_0000000a.fb.st^\\Call.meth.st (3, 0, length: 2)\n"
        "Build complete -- 0 errors, 1 warnings : Ready for download\n"
    )
    assert gate_errors(output) == ({}, ())


@pytest.mark.parametrize(
    "summary",
    [
        "Build complete -- 1 errors, 1 warnings : No download possible",
        "Build complete -- 3 errors, 0 warnings : No download possible",
    ],
)
def test_an_error_count_that_does_not_match_is_a_tool_failure(summary: str) -> None:
    output = (
        "Implicit conversion may lose data \n"
        "C:\\w\\FB.fb.st (3, 0, length: 2)\n"
        "Cannot convert type 'BOOL' to type 'INT' \n"
        "C:\\w\\Mutants\\FB_Mut_m_0000000a.fb.st^\\Call.meth.st (3, 0, length: 2)\n"
        f"{summary}\n"
    )
    with pytest.raises(ToolFailure, match="warnings cannot be told from errors"):
        gate_errors(output)


# ---------------------------------------------------------------------- xUnit
def _case(suite: str, name: str, *, failure: bool = False, error: bool = False) -> str:
    inner = '<failure message="m" type="BOOL"/>' if failure else ""
    inner += '<error message="e"/>' if error else ""
    return f'<testcase name="{name}" classname="{SUITE}{suite}" status="X">{inner}</testcase>'


def _write(tmp_path: Path, *cases: str) -> Path:
    path = tmp_path / "counit.xml"
    path.write_text(
        '<?xml version="1.0" encoding="UTF-8"?><testsuites disabled="" failures="0" tests="0">'
        f'<testsuite name="s">{"".join(cases)}</testsuite></testsuites>',
        encoding="utf-8",
    )
    return path


def test_evaluate_two_targets_with_a_shared_mutant(tmp_path: Path) -> None:
    report = _write(
        tmp_path,
        _case("fbTestSuiteReal_T1", "T_a"),
        _case("fbTestSuiteReal_T1", "T_b"),
        _case("fbTestSuiteReal_T2", "T_c"),
        _case("fbTestSuiteMutant_m_00000001_T1", "T_a", failure=True),
        _case("fbTestSuiteMutant_m_00000001_T1", "T_b", failure=True),
        _case("fbTestSuiteMutant_m_00000002_T1", "T_a"),
        _case("fbTestSuiteMutant_m_00000002_T1", "T_b"),
        _case("fbTestSuiteMutant_m_00000002_T2", "T_c", failure=True),
        _case("fbTestSuiteMutant_m_00000003_T2", "T_c"),
    )
    targets = [
        RunTarget("TS_A", ("m_00000001", "m_00000002")),
        RunTarget("TS_B", ("m_00000002", "m_00000003")),
    ]
    result = evaluate(report, targets)
    assert result.baseline == {"TS_A": True, "TS_B": True}
    assert result.failures == {"TS_A": (), "TS_B": ()}
    assert result.results == {
        "m_00000001": MutantResult(MutantStatus.DEAD, ("TS_A",), ("TS_A.T_a", "TS_A.T_b")),
        "m_00000002": MutantResult(MutantStatus.DEAD, ("TS_A", "TS_B"), ("TS_B.T_c",)),
        "m_00000003": MutantResult(MutantStatus.LIVE, ("TS_B",), ()),
    }
    assert result.missing == ()


def test_evaluate_baseline_failures_per_target(tmp_path: Path) -> None:
    report = _write(
        tmp_path,
        _case("fbTestSuiteReal_T1", "T_a", failure=True),
        _case("fbTestSuiteReal_T1", "T_b", error=True),
        _case("fbTestSuiteReal_T1", "T_c"),
    )
    result = evaluate(report, [RunTarget("TS_A", ()), RunTarget("TS_B", ())])
    assert result.baseline == {"TS_A": False, "TS_B": False}
    assert result.failures == {
        "TS_A": ("T_a", "T_b"),
        "TS_B": ("no result for the unmutated tests",),
    }
    assert result.no_baseline == ("TS_B",)  # TS_A failed, but it has a result


def test_evaluate_lists_every_test_fb_without_a_baseline_result_in_target_order(
    tmp_path: Path,
) -> None:
    report = _write(tmp_path, _case("fbTestSuiteReal_T2", "T_a"))
    targets = [RunTarget("TS_C", ()), RunTarget("TS_A", ()), RunTarget("TS_B", ())]
    result = evaluate(report, targets)
    assert result.no_baseline == ("TS_C", "TS_B")
    assert result.baseline == {"TS_C": False, "TS_A": True, "TS_B": False}


def test_evaluate_names_a_test_fb_once_when_two_targets_share_it(tmp_path: Path) -> None:
    report = _write(tmp_path, _case("fbTestSuiteReal_T3", "T_a"))
    targets = [RunTarget("TS_A", ()), RunTarget("TS_A", ()), RunTarget("TS_B", ())]
    assert evaluate(report, targets).no_baseline == ("TS_A",)


def test_evaluate_gives_no_verdict_when_a_suite_is_missing(tmp_path: Path) -> None:
    report = _write(
        tmp_path,
        _case("fbTestSuiteReal_T1", "T_a"),
        _case("fbTestSuiteReal_T2", "T_c"),
        _case("fbTestSuiteMutant_m_00000002_T1", "T_a", failure=True),
    )
    targets = [RunTarget("TS_A", ("m_00000002", "m_00000004")), RunTarget("TS_B", ("m_00000002",))]
    result = evaluate(report, targets)
    assert result.results == {}
    assert result.missing == ("m_00000002", "m_00000004")


def test_evaluate_ignores_other_suites_and_similar_names(tmp_path: Path) -> None:
    report = _write(
        tmp_path,
        _case("fbTestSuiteReal_T1", "T_a"),
        f'<testcase name="x" classname="{SUITE.replace("MUT_RUNNER.", "PLC_PRG.")}suiteValve"/>',
        _case("fbTestSuiteReal_T12", "T_z", failure=True),
        _case("fbTestSuiteMutant_m_00000001_T1x", "T_a", failure=True),
        '<other classname="fbTestSuiteReal_T1"><failure/></other>',
    )
    result = evaluate(report, [RunTarget("TS_A", ("m_00000001",))])
    assert result.baseline == {"TS_A": True}
    assert result.missing == ("m_00000001",)


def test_evaluate_a_test_fb_used_twice_needs_both_baselines(tmp_path: Path) -> None:
    report = _write(
        tmp_path,
        _case("fbTestSuiteReal_T1", "T_a"),
        _case("fbTestSuiteReal_T2", "T_a", failure=True),
    )
    result = evaluate(report, [RunTarget("TS_A", ()), RunTarget("TS_A", ())])
    assert result.baseline == {"TS_A": False}
    assert result.failures == {"TS_A": ("T_a",)}


def test_unparsable_report_is_an_error(tmp_path: Path) -> None:
    path = tmp_path / "bad.xml"
    path.write_text("<testsuites", encoding="utf-8")
    with pytest.raises(ET.ParseError):
        evaluate(path, [])


# ---------------------------------------------------------------------- inventory
def test_inventory_reads_names_once_in_order(tmp_path: Path) -> None:
    path = tmp_path / "inventory.txt"
    path.write_text(
        "Device\nPlc Logic\n\nApplication\n  FB_Valve \nOpen\nFB_Valve\n", encoding="utf-8"
    )
    assert inventory(path) == ("Device", "Plc Logic", "Application", "FB_Valve", "Open")


@pytest.mark.parametrize(
    ("report", "test_fb"),
    [("counit_r6_baseline_valve.xml", "TS_Valve"), ("counit_r6_baseline_pump.xml", "TS_Pump")],
)
def test_recorded_r6_baselines_pass_with_and_without_the_suite_prefix(
    report: str, test_fb: str
) -> None:
    # Recorded on the virtual PLC (SOURCE.md): every test case has status="PASS"; the valve report
    # names its suite with the device/application prefix, the pump report without it.
    result = evaluate(OUTPUTS / report, [RunTarget(test_fb, ())])
    assert result.baseline == {test_fb: True}
    assert result.failures == {test_fb: ()}
    assert result.results == {}
    assert result.missing == ()


def test_recorded_r6_gate_maps_the_time_mutant() -> None:
    # Recorded gate of the first real R6 run (SOURCE.md): R6's B9 (`Ramp + T#50MS` -> `*`) in the
    # mutant copy's Call.meth.st, line 12, three errors, paths wrapped at 80 columns.
    log = _read("c4cli_r6_gate_type_errors.log")
    found = diagnostics(log)
    assert [str(d) for d in found] == [
        "Call.meth.st line 12: Cannot convert type 'UDINT' to type 'TIME'",
        "Call.meth.st line 12: Cannot convert type 'TIME' to type 'UDINT'",
        "Call.meth.st line 12: Cannot convert type 'TIME' to type 'UDINT'",
    ]
    assert gate_errors(log) == (
        {
            "m_ed131edd": (
                "Cannot convert type 'UDINT' to type 'TIME'",
                "Cannot convert type 'TIME' to type 'UDINT'",
            )
        },
        (),
    )


# ---------------------------------------------------------------------- mutation triage (phase 4)
# Expected values follow the docstrings of outcomes.py, worked out by hand for each input.


def test_a_namespaced_report_is_read_by_local_tag_names(tmp_path: Path) -> None:
    # ElementTree names a namespaced tag "{uri}testcase"; the namespace is not part of the name.
    path = tmp_path / "ns.xml"
    path.write_text(
        '<testsuites xmlns="urn:counit"><testsuite>'
        + _case("fbTestSuiteReal_T1", "T_a")
        + _case("fbTestSuiteMutant_m_00000001_T1", "T_a", failure=True)
        + "</testsuite></testsuites>",
        encoding="utf-8",
    )
    result = evaluate(path, [RunTarget("TS_A", ("m_00000001",))])
    assert result.baseline == {"TS_A": True}
    assert result.results == {
        "m_00000001": MutantResult(MutantStatus.DEAD, ("TS_A",), ("TS_A.T_a",))
    }


def test_testcases_of_other_programs_and_without_a_classname_are_skipped(tmp_path: Path) -> None:
    report = _write(
        tmp_path,
        '<testcase name="x"><failure/></testcase>',  # no classname
        f'<testcase name="y" classname="{SUITE.replace("MUT_RUNNER.", "PLC_PRG.")}suite"/>',
        _case("fbTestSuiteReal_T1", "T_a"),
        _case("fbTestSuiteMutant_m_00000001_T1", "T_a"),
    )
    result = evaluate(report, [RunTarget("TS_A", ("m_00000001",))])
    assert result.baseline == {"TS_A": True}
    assert result.results == {"m_00000001": MutantResult(MutantStatus.LIVE, ("TS_A",), ())}


def test_a_failing_testcase_without_a_name_is_named_unnamed(tmp_path: Path) -> None:
    from mt4plc.platforms.codesys.outcomes import UNNAMED

    report = _write(
        tmp_path,
        _case("fbTestSuiteReal_T1", "T_a"),
        f'<testcase classname="{SUITE}fbTestSuiteMutant_m_00000001_T1"><failure/></testcase>',
    )
    result = evaluate(report, [RunTarget("TS_A", ("m_00000001",))])
    assert result.results["m_00000001"].killing_tests == (f"TS_A.{UNNAMED}",)


def test_evaluate_a_test_fb_used_twice_fails_when_its_first_baseline_fails(tmp_path: Path) -> None:
    report = _write(
        tmp_path,
        _case("fbTestSuiteReal_T1", "T_a", failure=True),
        _case("fbTestSuiteReal_T2", "T_b"),
    )
    result = evaluate(report, [RunTarget("TS_A", ()), RunTarget("TS_A", ())])
    assert result.baseline == {"TS_A": False}
    assert result.failures == {"TS_A": ("T_a",)}


def test_evaluate_a_missing_suite_does_not_hide_the_next_mutants(tmp_path: Path) -> None:
    report = _write(
        tmp_path,
        _case("fbTestSuiteReal_T1", "T_a"),
        _case("fbTestSuiteReal_T2", "T_c"),
        # target 1: m_00000001 has no suite, m_00000002 and m_00000003 have one
        _case("fbTestSuiteMutant_m_00000002_T1", "T_a", failure=True),
        _case("fbTestSuiteMutant_m_00000003_T1", "T_a"),
        # target 2: m_00000002 has no suite (so it is incomplete), m_00000004 has one
        _case("fbTestSuiteMutant_m_00000004_T2", "T_c"),
    )
    targets = [
        RunTarget("TS_A", ("m_00000001", "m_00000002", "m_00000003")),
        RunTarget("TS_B", ("m_00000002", "m_00000004")),
    ]
    result = evaluate(report, targets)
    assert result.missing == ("m_00000001", "m_00000002")
    assert result.results == {
        "m_00000003": MutantResult(MutantStatus.LIVE, ("TS_A",), ()),
        "m_00000004": MutantResult(MutantStatus.LIVE, ("TS_B",), ()),
    }


def test_a_diagnostic_without_locations_prints_its_message() -> None:
    from mt4plc.platforms.codesys.outcomes import Diagnostic

    assert str(Diagnostic("Build failed", ())) == "Build failed"


def test_a_line_that_starts_a_new_location_ends_an_unfinished_one() -> None:
    # The first path line never reaches "(line, column, length: n)": the next line starts a path
    # of its own, so only that one is a location, and the message is the line before it.
    output = "Identifier 'X' not defined\nC:\\a\\b.st\nC:\\c\\d.st (1, 0, length: 1)\n"
    (found,) = diagnostics(output)
    assert found.locations == ("C:\\c\\d.st (1, 0, length: 1)",)
    assert found.message == "C:\\a\\b.st"


def test_locations_after_a_related_position_belong_to_the_same_message() -> None:
    output = (
        "Duplicate definition 'X'\n"
        "C:\\a\\b.st (1, 0, length: 1)\n"
        "Related position C:\\a\\c.st\n"
        "C:\\a\\d.st (2, 0, length: 1)\n"
    )
    (found,) = diagnostics(output)
    assert found.message == "Duplicate definition 'X'"
    assert found.locations == (
        "C:\\a\\b.st (1, 0, length: 1)",
        "Related position C:\\a\\c.st",
        "C:\\a\\d.st (2, 0, length: 1)",
    )


def test_locations_with_no_message_before_them_are_no_diagnostic() -> None:
    output = "C:\\a\\b.st (1, 0, length: 1)\nC:\\a\\c.st (2, 0, length: 1)\n"
    assert diagnostics(output) == ()


@pytest.mark.parametrize(
    ("word", "continues"),
    [("b" * 9, False), ("b" * 10, True)],  # 70 + blank + 9 = 80 fits; 70 + blank + 10 does not
)
def test_a_line_continues_only_when_the_next_word_did_not_fit_in_80_columns(
    word: str, continues: bool
) -> None:
    from mt4plc.platforms.codesys.outcomes import WRAP, _continues

    assert WRAP == 80
    assert _continues("a" * 70, f"{word} rest of it") is continues
    assert _continues("a" * 70 + "  ", f"{word} rest of it") is continues  # trailing blanks


def test_a_wrapped_message_is_joined_back_only_as_far_as_it_wraps() -> None:
    # Two progress lines, then a message wrapped over two lines (its second line's first word
    # did not fit after the 77-character first line, whose wrapping blank stays at its end),
    # then its location.
    first = "Cannot convert " + "x" * 59 + " to "
    output = (
        f"Typify code...\nGenerate code...\n{first}\nTIME_TYPE \nC:\\a\\b.st (1, 0, length: 1)\n"
    )
    (found,) = diagnostics(output)
    assert found.message == f"{first}TIME_TYPE"
    assert found.message.startswith("Cannot convert ")


def test_an_error_count_mismatch_names_both_counts() -> None:
    output = (
        "Identifier 'X' not defined\nC:\\a\\b.st (1, 0, length: 1)\n"
        "Build complete -- 2 errors, 3 warnings : No download possible\n"
    )
    with pytest.raises(ToolFailure) as failure:
        gate_errors(output)
    assert str(failure.value) == (
        "c4-cli reported 2 errors and 3 warnings, but 1 messages with a location were read; "
        "warnings cannot be told from errors"
    )


def test_errors_in_no_mutant_are_listed_by_file_line_and_message() -> None:
    output = "Identifier 'X' not defined\nC:\\a\\PLC_PRG.prg.st (4, 0, length: 1)\n"
    assert gate_errors(output) == ({}, ("PLC_PRG.prg.st line 4: Identifier 'X' not defined",))


def test_code_generator_reads_a_line_wrapped_between_words() -> None:
    output = "Code \ngenerator: CODESYS.Native, \nVersion=3.5.22.30\n"
    assert code_generator(output) == "CODESYS.Native 3.5.22.30"


def test_inventory_is_read_as_utf8(tmp_path: Path, windows_text_defaults: None) -> None:
    path = tmp_path / "inventory.txt"
    path.write_bytes("Application\nPr\u00fcfstand\n".encode())
    assert inventory(path) == ("Application", "Pr\u00fcfstand")
