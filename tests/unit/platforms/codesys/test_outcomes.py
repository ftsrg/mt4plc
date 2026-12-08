"""Reading tool outputs: c4-cli diagnostics (recorded logs), xUnit verdicts, versions, inventory.

Expected values are read off the recorded logs by hand (``tests/fixtures/codesys_outputs``,
``SOURCE.md``) or follow from the CoUnit report layout (plan §3.3a).
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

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
