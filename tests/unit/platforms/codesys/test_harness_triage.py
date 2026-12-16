"""Clean-room tests of the harness's mutation triage clauses H-T1 to H-T15.

docs/contracts/codesys-harness.md, "Mutation triage clauses (phase 4)". Every expected text is
written here from the contract's wording (exact strings where the contract gives them).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from mt4plc.platforms.codesys.harness import (
    Codesys4MutationError,
    RunnerTarget,
    copy_native_project,
    generate_native_artifacts,
    schedule_runner,
    write_runner,
)
from mt4plc.platforms.codesys.layout import Codesys4ProjectLayout, discover_codesys4_project
from tests.unit.platforms.codesys import test_harness
from tests.unit.platforms.codesys.test_harness import (
    APP,
    _tree,
    flat,
    make_project,
    mutant,
    names_in,
    read,
    runner_text,
    write_tasks,
)

helper_files = test_harness.TestHelperMutants


@pytest.fixture
def r6(tmp_path: Path) -> Codesys4ProjectLayout:
    destination = tmp_path / "r6" / "R6.fbsdev"
    shutil.copytree(test_harness.R6_FBSDEV, destination)
    return discover_codesys4_project(destination)


BOM = "\ufeff"


def suite_text(target: str, suite: str, extra: str = "") -> str:
    return (
        f"FUNCTION_BLOCK {suite} EXTENDS CoUnit.FB_TestSuite\n"
        f"VAR_INPUT\n    sut : {target};\nEND_VAR\n\n{extra}END_FUNCTION_BLOCK\n"
    )


# ============================================================================== H-T1 encoding

PRUEFUNG = "(* Pr\u00fcfung *)"

H1_FB = f"""\
FUNCTION_BLOCK FB_T
VAR_INPUT
    a : INT;
END_VAR
VAR_OUTPUT
    q : INT;
END_VAR
VAR
    loc : INT; {PRUEFUNG}
END_VAR

q := a + 1; {PRUEFUNG}
q := Fn_H(q);
END_FUNCTION_BLOCK
"""
H1_METHOD = (
    f"METHOD M : INT\nVAR_INPUT\n    k : INT;\nEND_VAR\n\nM := k + 1; {PRUEFUNG}\nEND_METHOD\n"
)
H1_SUITE = suite_text("FB_T", "TS_T", f"{PRUEFUNG}\n")
H1_SUITE_METHOD = f"METHOD Test_A\n{PRUEFUNG}\nsut();\nEND_METHOD\n"
H1_HELPER = (
    "FUNCTION Fn_H : INT\nVAR_INPUT\n    x : INT;\nEND_VAR\n\n"
    f"Fn_H := x + 1; {PRUEFUNG}\nEND_FUNCTION\n"
)
# Hand-counted positions: `q := a + 1;` is line 12 of H1_FB and its `+` is column 8;
# `M := k + 1;` is line 6 of H1_METHOD, `+` at column 8; `Fn_H := x + 1;` is line 6 of H1_HELPER,
# `+` at column 11.
H1_MUTANTS = (
    mutant("m_000000e1", "FB_T", "FB_T.fb.st", 12, 8, "+", "-"),
    mutant("m_000000e2", "FB_T", "FB_T.fb.st^/M.meth.st", 6, 8, "+", "-", child="M"),
)
H1_HELPER_MUTANT = mutant("m_000000e3", "Fn_H", "Fn_H.fn.st", 6, 11, "+", "-")

H1_FILES_WITH_THE_TEXT = (
    "Mutants/FB_T_Mut_m_000000e1.fb.st",  # the declaration of T
    "Mutants/FB_T_Mut_m_000000e1.fb.st^/Call.meth.st",  # the body of T
    "Mutants/FB_T_Mut_m_000000e1.fb.st^/M.meth.st",  # a METHOD of T
    "Mutants/FB_T_Mut_m_000000e2.fb.st^/M.meth.st",  # the mutated METHOD of T
    "TS_T_Shadow.fb.st",  # the suite S
    "TS_T_Shadow.fb.st^/Test_A.meth.st",  # a METHOD of S
    "Mutants/Fn_H_HMut_m_000000e3.fn.st",  # a helper
)


def h1_project(tmp_path: Path, bom: str = "") -> Codesys4ProjectLayout:
    return make_project(
        tmp_path,
        {
            "FB_T.fb.st": bom + H1_FB,
            "FB_T.fb.st^/M.meth.st": bom + H1_METHOD,
            "TS_T.fb.st": bom + H1_SUITE,
            "TS_T.fb.st^/Test_A.meth.st": bom + H1_SUITE_METHOD,
            "Fn_H.fn.st": bom + H1_HELPER,
        },
    )


def h1_generate(layout: Codesys4ProjectLayout) -> dict[str, bytes]:
    before = set(_tree(layout))
    target = generate_native_artifacts(
        layout,
        layout.project_root,
        "FB_T",
        "TS_T",
        list(H1_MUTANTS),
        [("Fn_H", [H1_HELPER_MUTANT])],
    )
    write_runner(layout.project_root, [target])
    return {k.replace("\\", "/"): v for k, v in _tree(layout).items() if k not in before}


@pytest.mark.usefixtures("windows_text_defaults")
class TestEncodingUnderWindowsDefaults:
    def test_non_ascii_text_is_written_as_utf8_and_there_is_no_cr(self, tmp_path: Path) -> None:
        generated = h1_generate(h1_project(tmp_path))
        assert len(generated) > 20
        for rel in H1_FILES_WITH_THE_TEXT:
            assert PRUEFUNG.encode("utf-8") in generated[rel], rel
        assert [k for k, v in generated.items() if b"\r" in v] == []

    def test_a_bom_in_a_source_is_not_copied(self, tmp_path: Path) -> None:
        generated = h1_generate(h1_project(tmp_path, BOM))
        for rel in H1_FILES_WITH_THE_TEXT:
            assert PRUEFUNG.encode("utf-8") in generated[rel], rel
        assert [k for k, v in generated.items() if b"\xef\xbb\xbf" in v] == []
        assert [k for k, v in generated.items() if b"\r" in v] == []

    def test_a_bom_leaves_the_positions_of_the_mutants_alone(self, tmp_path: Path) -> None:
        plain = h1_generate(h1_project(tmp_path / "plain"))
        with_bom = h1_generate(h1_project(tmp_path / "bom", BOM))
        assert with_bom == plain

    def test_the_task_configuration_is_read_and_written_as_utf8(self, tmp_path: Path) -> None:
        data = {
            "taskGroups": [
                {"groupName": "G", "tasks": {"T\u00e2che": {"calls": ["PLC_PRG"], "priority": 1}}}
            ]
        }
        root = tmp_path / "S.fbsdev"
        (root / APP).mkdir(parents=True)
        path = root / APP / "TaskConfiguration.json"
        path.write_bytes(json.dumps(data, ensure_ascii=False).encode("utf-8"))
        schedule_runner(root)
        expected = {
            "taskGroups": [
                {
                    "groupName": "G",
                    "tasks": {"T\u00e2che": {"calls": ["MUT_RUNNER"], "priority": 1}},
                }
            ]
        }
        written = path.read_bytes()
        assert written == (json.dumps(expected, indent=2) + "\n").encode("utf-8")
        assert b"T\\u00e2che" in written  # json.dumps escapes to ASCII
        assert json.loads(written.decode("utf-8")) == expected

    def test_the_runner_has_no_cr(self, tmp_path: Path) -> None:
        text = runner_text(tmp_path, [RunnerTarget("FB_A", "FB_A_W", "TS_A_S", ("m_1",))])
        assert "\r" not in text


# ============================================================================== H-T2 MUT_RUNNER

SINGLE_RUNNER = "\n".join(
    [
        "PROGRAM MUT_RUNNER",
        "VAR",
        "    iState : INT := 0;",
        "    bStart : BOOL := TRUE;",
        "    fbReal_T1 : FB_Valve_Wrapper;",
        "    fbTestSuiteReal_T1 : TS_Valve_Shadow;",
        "    bBaselinePassed_T1 : BOOL;",
        "    fbMutant_m_00000001_T1 : FB_Valve_Mut_m_00000001;",
        "    fbTestSuiteMutant_m_00000001_T1 : TS_Valve_Shadow;",
        "    bMutant_m_00000001_T1Killed : BOOL;",
        "    stResults : CoUnit.ST_TestSuiteResults;",
        "    i : UINT;",
        "END_VAR",
        "",
        "CASE iState OF",
        "0:",
        "    IF bStart THEN",
        "        bStart := FALSE;",
        "            bMutant_m_00000001_T1Killed := FALSE;",
        "            fbTestSuiteReal_T1(sut := fbReal_T1);",
        "            fbTestSuiteMutant_m_00000001_T1(sut := fbMutant_m_00000001_T1);",
        "        iState := 10;",
        "    END_IF;",
        "10:",
        "    IF CoUnit.GVL_coUnit.coUnitRunner.AllTestSuitesFinished THEN",
        "        iState := 11;",
        "    END_IF;",
        "11:",
        "    stResults := CoUnit.GVL_coUnit.coUnitRunner.TestResults.TestSuiteResults;",
        "    iState := 12;",
        "12:",
        "    FOR i := 1 TO CoUnit.GVL_coUnit.NumberOfInitializedTestSuites DO",
        "        IF RIGHT(stResults.TestSuiteResults[i].Name, 18) = 'fbTestSuiteReal_T1' THEN",
        "            bBaselinePassed_T1 := (stResults.TestSuiteResults[i].NumberOfFailedTests = 0);",  # noqa: E501
        "        END_IF;",
        "        IF RIGHT(stResults.TestSuiteResults[i].Name, 31) = 'fbTestSuiteMutant_m_00000001_T1' THEN",  # noqa: E501
        "            bMutant_m_00000001_T1Killed := (stResults.TestSuiteResults[i].NumberOfFailedTests > 0);",  # noqa: E501
        "        END_IF;",
        "    END_FOR;",
        "END_CASE;",
        "CoUnit.RUN();",
        "END_PROGRAM",
        "",
    ]
)

TWO_RUNNER_TARGETS = [
    RunnerTarget("FB_A", "FB_A_Wrapper", "TS_A_Shadow", ("m_01", "m_02")),
    RunnerTarget("FB_B", "FB_B_Wrapper", "TS_B_Shadow", ("m_03",)),
]

# Hand-written from the contract's ordering rule: the declarations per target (its three lines,
# then three per mutant); in state 0 all `Killed := FALSE` lines of all targets, then all suite
# bindings (per target: the real suite, then its mutants); in state 12 the checks per target.
MULTI_RUNNER = "\n".join(
    [
        "PROGRAM MUT_RUNNER",
        "VAR",
        "    iState : INT := 0;",
        "    bStart : BOOL := TRUE;",
        "    fbReal_T1 : FB_A_Wrapper;",
        "    fbTestSuiteReal_T1 : TS_A_Shadow;",
        "    bBaselinePassed_T1 : BOOL;",
        "    fbMutant_m_01_T1 : FB_A_Mut_m_01;",
        "    fbTestSuiteMutant_m_01_T1 : TS_A_Shadow;",
        "    bMutant_m_01_T1Killed : BOOL;",
        "    fbMutant_m_02_T1 : FB_A_Mut_m_02;",
        "    fbTestSuiteMutant_m_02_T1 : TS_A_Shadow;",
        "    bMutant_m_02_T1Killed : BOOL;",
        "    fbReal_T2 : FB_B_Wrapper;",
        "    fbTestSuiteReal_T2 : TS_B_Shadow;",
        "    bBaselinePassed_T2 : BOOL;",
        "    fbMutant_m_03_T2 : FB_B_Mut_m_03;",
        "    fbTestSuiteMutant_m_03_T2 : TS_B_Shadow;",
        "    bMutant_m_03_T2Killed : BOOL;",
        "    stResults : CoUnit.ST_TestSuiteResults;",
        "    i : UINT;",
        "END_VAR",
        "",
        "CASE iState OF",
        "0:",
        "    IF bStart THEN",
        "        bStart := FALSE;",
        "            bMutant_m_01_T1Killed := FALSE;",
        "            bMutant_m_02_T1Killed := FALSE;",
        "            bMutant_m_03_T2Killed := FALSE;",
        "            fbTestSuiteReal_T1(sut := fbReal_T1);",
        "            fbTestSuiteMutant_m_01_T1(sut := fbMutant_m_01_T1);",
        "            fbTestSuiteMutant_m_02_T1(sut := fbMutant_m_02_T1);",
        "            fbTestSuiteReal_T2(sut := fbReal_T2);",
        "            fbTestSuiteMutant_m_03_T2(sut := fbMutant_m_03_T2);",
        "        iState := 10;",
        "    END_IF;",
        "10:",
        "    IF CoUnit.GVL_coUnit.coUnitRunner.AllTestSuitesFinished THEN",
        "        iState := 11;",
        "    END_IF;",
        "11:",
        "    stResults := CoUnit.GVL_coUnit.coUnitRunner.TestResults.TestSuiteResults;",
        "    iState := 12;",
        "12:",
        "    FOR i := 1 TO CoUnit.GVL_coUnit.NumberOfInitializedTestSuites DO",
        "        IF RIGHT(stResults.TestSuiteResults[i].Name, 18) = 'fbTestSuiteReal_T1' THEN",
        "            bBaselinePassed_T1 := (stResults.TestSuiteResults[i].NumberOfFailedTests = 0);",  # noqa: E501
        "        END_IF;",
        "        IF RIGHT(stResults.TestSuiteResults[i].Name, 25) = 'fbTestSuiteMutant_m_01_T1' THEN",  # noqa: E501
        "            bMutant_m_01_T1Killed := (stResults.TestSuiteResults[i].NumberOfFailedTests > 0);",  # noqa: E501
        "        END_IF;",
        "        IF RIGHT(stResults.TestSuiteResults[i].Name, 25) = 'fbTestSuiteMutant_m_02_T1' THEN",  # noqa: E501
        "            bMutant_m_02_T1Killed := (stResults.TestSuiteResults[i].NumberOfFailedTests > 0);",  # noqa: E501
        "        END_IF;",
        "        IF RIGHT(stResults.TestSuiteResults[i].Name, 18) = 'fbTestSuiteReal_T2' THEN",
        "            bBaselinePassed_T2 := (stResults.TestSuiteResults[i].NumberOfFailedTests = 0);",  # noqa: E501
        "        END_IF;",
        "        IF RIGHT(stResults.TestSuiteResults[i].Name, 25) = 'fbTestSuiteMutant_m_03_T2' THEN",  # noqa: E501
        "            bMutant_m_03_T2Killed := (stResults.TestSuiteResults[i].NumberOfFailedTests > 0);",  # noqa: E501
        "        END_IF;",
        "    END_FOR;",
        "END_CASE;",
        "CoUnit.RUN();",
        "END_PROGRAM",
        "",
    ]
)


class TestRunnerText:
    def test_the_file_of_one_target_is_exactly_the_contracts_text(self, tmp_path: Path) -> None:
        target = RunnerTarget("FB_Valve", "FB_Valve_Wrapper", "TS_Valve_Shadow", ("m_00000001",))
        assert runner_text(tmp_path, [target]) == SINGLE_RUNNER

    def test_several_targets_and_mutants_keep_the_contracts_order(self, tmp_path: Path) -> None:
        assert runner_text(tmp_path, TWO_RUNNER_TARGETS) == MULTI_RUNNER


# ============================================================================== helpers for T


def fb_project(
    tmp_path: Path,
    fb: str,
    extra: dict[str, str] | None = None,
    name: str = "FB_T",
    suite: str = "TS_T",
) -> Codesys4ProjectLayout:
    files = {f"{name}.fb.st": fb, f"{suite}.fb.st": suite_text(name, suite)}
    files.update(extra or {})
    return make_project(tmp_path, files)


def rewrite(layout: Codesys4ProjectLayout, rel: str, text: str) -> None:
    """Replace a source file after discovery (the layout rejects a header repeated in a comment)."""
    (layout.application_root / rel).write_bytes(text.encode("utf-8"))


def generate(
    layout: Codesys4ProjectLayout,
    mutants: list[Any] | None = None,
    helpers: list[Any] | None = None,
    target: str = "FB_T",
    suite: str = "TS_T",
) -> RunnerTarget:
    return generate_native_artifacts(
        layout, layout.project_root, target, suite, mutants or [], helpers
    )


def tm(mutant_id: str, line: int, col: int, original: str, replacement: str) -> Any:
    """A mutant located in the main text of FB_T."""
    return mutant(mutant_id, "FB_T", "FB_T.fb.st", line, col, original, replacement)


FB_IO = """\
FUNCTION_BLOCK FB_T
VAR_INPUT
    a : INT;
END_VAR
VAR_OUTPUT
    q : INT;
END_VAR

q := a + 1;
END_FUNCTION_BLOCK
"""
# `q := a + 1;` is line 9, `+` is column 8
PLUS = tm("m_000000f1", 9, 8, "+", "-")


# ============================================================================== H-T3 fixed files

FB_INIT_TEXT = (
    "METHOD FB_Init : BOOL\n"
    "VAR_INPUT\n"
    "    bInitRetains : BOOL;\n"
    "    bInCopyCode : BOOL;\n"
    "END_VAR\n"
    "END_METHOD\n"
)


class TestFixedGeneratedFiles:
    def test_every_fb_init_is_exactly_the_six_lines(self, tmp_path: Path) -> None:
        layout = fb_project(tmp_path, FB_IO)
        generate(layout, [PLUS, tm("m_000000f2", 9, 6, "a", "1")])
        assert read(layout, "FB_T_Wrapper.fb.st^/FB_Init.meth.st") == FB_INIT_TEXT
        for mutant_id in ("m_000000f1", "m_000000f2"):
            assert (
                read(layout, f"Mutants/FB_T_Mut_{mutant_id}.fb.st^/FB_Init.meth.st") == FB_INIT_TEXT
            )

    def test_the_wrappers_call_is_exact(self, tmp_path: Path) -> None:
        layout = fb_project(tmp_path, FB_IO)
        generate(layout)
        assert read(layout, "FB_T_Wrapper.fb.st^/Call.meth.st") == (
            "METHOD Call\nVAR_INPUT\nEND_VAR\n\nfbReal();\nEND_METHOD\n"
        )

    def test_a_mutants_call_is_the_body_between_fixed_lines(self, tmp_path: Path) -> None:
        layout = fb_project(tmp_path, FB_IO)
        generate(layout, [PLUS])
        text = read(layout, "Mutants/FB_T_Mut_m_000000f1.fb.st^/Call.meth.st")
        assert text.startswith("METHOD Call\nVAR_INPUT\nEND_VAR\n\n")
        assert text.endswith("\nEND_METHOD\n")
        middle = text[len("METHOD Call\nVAR_INPUT\nEND_VAR\n\n") : -len("\nEND_METHOD\n")]
        # the contract does not say whether the blank line after END_VAR is part of the body
        assert middle.strip() == "_mut_q := _mut_a - 1;"

    @pytest.mark.parametrize("ending", ["", "\n", "\n\n  \n"])
    def test_without_an_implementation_the_body_is_empty(self, tmp_path: Path, ending: str) -> None:
        fb = "FUNCTION_BLOCK FB_E\nVAR_INPUT\n    a : INT;\nEND_VAR" + ending
        helper = "FUNCTION Fn_N : INT\nVAR_INPUT\n    x : INT;\nEND_VAR\n\nFn_N := x + 1;\nEND_FUNCTION\n"  # noqa: E501
        layout = fb_project(tmp_path, fb, {"Fn_N.fn.st": helper}, name="FB_E", suite="TS_E")
        # `Fn_N := x + 1;` is line 6: `+` is column 11. FB_E never calls Fn_N: its copy is
        # unmutated and has no implementation.
        m = mutant("m_000000f3", "Fn_N", "Fn_N.fn.st", 6, 11, "+", "-")
        generate(layout, helpers=[("Fn_N", [m])], target="FB_E", suite="TS_E")
        assert read(layout, "Mutants/FB_E_Mut_m_000000f3.fb.st^/Call.meth.st") == (
            "METHOD Call\nVAR_INPUT\nEND_VAR\n\n\nEND_METHOD\n"
        )


# ============================================================================== H-T4 wrapper files

SUM_SIGNATURE = (
    "METHOD Sum : INT\nVAR_INPUT\n    k : INT;\nEND_VAR\nVAR_OUTPUT\n    ok : BOOL;\nEND_VAR"
)


class TestWrapperMethodAndPropertyFiles:
    @pytest.mark.parametrize(
        "after_signature",
        [
            "\nSum := k;\nEND_METHOD\n",
            "   \n\n\n\nSum := k;\n\nEND_METHOD\n",
            "\t \nVAR\n    tmp : INT;\nEND_VAR\n\n\ntmp := k;\nSum := tmp;\nEND_METHOD\n",
        ],
        ids=["body", "blank lines and spaces", "local var section"],
    )
    def test_the_wrapper_method_file_is_exactly_signature_blank_line_statement(
        self, tmp_path: Path, after_signature: str
    ) -> None:
        layout = fb_project(
            tmp_path, FB_IO, {"FB_T.fb.st^/Sum.meth.st": SUM_SIGNATURE + after_signature}
        )
        generate(layout)
        assert read(layout, "FB_T_Wrapper.fb.st^/Sum.meth.st") == (
            SUM_SIGNATURE + "\n\n    Sum := fbReal.Sum(k := k, ok => ok);\nEND_METHOD\n"
        )

    def test_a_method_without_a_return_type(self, tmp_path: Path) -> None:
        method = "METHOD Reset\nVAR_INPUT\n    k : INT;\nEND_VAR\n\n\nq := k;\nEND_METHOD\n"
        layout = fb_project(tmp_path, FB_IO, {"FB_T.fb.st^/Reset.meth.st": method})
        generate(layout)
        assert read(layout, "FB_T_Wrapper.fb.st^/Reset.meth.st") == (
            "METHOD Reset\nVAR_INPUT\n    k : INT;\nEND_VAR\n\n    fbReal.Reset(k := k);\nEND_METHOD\n"  # noqa: E501
        )

    BOTH = (
        "PROPERTY_GET Level : INT\nLevel := a;\nEND_PROPERTY\n\n"
        "PROPERTY_SET Level : INT\na := Level;\nEND_PROPERTY\n"
    )
    SET_FIRST = (
        "PROPERTY_SET Level : INT\na := Level;\nEND_PROPERTY\n\n"
        "PROPERTY_GET Level : INT\nLevel := a;\nEND_PROPERTY\n"
    )

    def test_a_wrapper_property_with_both_accessors(self, tmp_path: Path) -> None:
        layout = fb_project(tmp_path, FB_IO, {"FB_T.fb.st^/Level.prop.st": self.BOTH})
        generate(layout)
        assert read(layout, "FB_T_Wrapper.fb.st^/Level.prop.st") == (
            "PROPERTY_GET Level : INT\n    Level := fbReal.Level;\nEND_PROPERTY\n\n"
            "PROPERTY_SET Level : INT\n    fbReal.Level := Level;\nEND_PROPERTY\n"
        )

    def test_the_accessors_keep_the_order_of_the_users_file(self, tmp_path: Path) -> None:
        layout = fb_project(tmp_path, FB_IO, {"FB_T.fb.st^/Level.prop.st": self.SET_FIRST})
        generate(layout)
        assert read(layout, "FB_T_Wrapper.fb.st^/Level.prop.st") == (
            "PROPERTY_SET Level : INT\n    fbReal.Level := Level;\nEND_PROPERTY\n\n"
            "PROPERTY_GET Level : INT\n    Level := fbReal.Level;\nEND_PROPERTY\n"
        )


# ============================================================================= H-T5 letter case


class TestGeneratedChildrenAreRecognisedInAnyCase:
    USER_CALL = "METHOD CALL\nVAR_INPUT\n    zz : INT;\nEND_VAR\n\nq := zz;\nEND_METHOD\n"
    USER_INIT = "METHOD fb_init : BOOL\nVAR_INPUT\n    yy : INT;\nEND_VAR\n\nq := yy;\nEND_METHOD\n"
    OPEN = "METHOD Open : BOOL\nVAR_INPUT\n    k : INT;\nEND_VAR\n\nOpen := k > 0;\nEND_METHOD\n"
    LEVEL = "PROPERTY_GET Level : INT\nLevel := a;\nEND_PROPERTY\n"

    def project(self, tmp_path: Path) -> Codesys4ProjectLayout:
        return fb_project(
            tmp_path,
            FB_IO,
            {
                "FB_T.fb.st^/CALL.meth.st": self.USER_CALL,
                "FB_T.fb.st^/fb_init.meth.st": self.USER_INIT,
                "FB_T.fb.st^/Open.meth.st": self.OPEN,
                "FB_T.fb.st^/Level.prop.st": self.LEVEL,
            },
        )

    def test_they_get_no_interface_method_and_are_not_copied(self, tmp_path: Path) -> None:
        layout = self.project(tmp_path)
        generate(layout, [PLUS])
        interface = {n.lower() for n in names_in(layout, "ITF_T.itf^")}
        assert interface == {
            "a.prop",
            "q.prop",
            "call.meth",
            "fb_init.meth",
            "open.meth",
            "level.prop",
        }
        assert "zz" not in read(layout, "ITF_T.itf^/Call.meth")
        assert "yy" not in read(layout, "ITF_T.itf^/FB_Init.meth")
        for base in ("FB_T_Wrapper.fb.st^", "Mutants/FB_T_Mut_m_000000f1.fb.st^"):
            assert read(layout, f"{base}/FB_Init.meth.st") == FB_INIT_TEXT
            assert "zz" not in read(layout, f"{base}/Call.meth.st")

    def test_later_methods_and_properties_still_get_interface_files_and_are_carried(
        self, tmp_path: Path
    ) -> None:
        layout = self.project(tmp_path)
        generate(layout, [PLUS])
        assert flat(read(layout, "ITF_T.itf^/Open.meth")) == (
            "METHOD Open : BOOL VAR_INPUT k : INT; END_VAR END_METHOD"
        )
        assert "PROPERTY_GET Level : INT" in flat(read(layout, "ITF_T.itf^/Level.prop"))
        assert "fbReal.Open(k := k)" in read(layout, "FB_T_Wrapper.fb.st^/Open.meth.st")
        assert "fbReal.Level" in read(layout, "FB_T_Wrapper.fb.st^/Level.prop.st")
        copy = "Mutants/FB_T_Mut_m_000000f1.fb.st^"
        assert "Open := k > 0;" in flat(read(layout, f"{copy}/Open.meth.st"))
        assert "_mut_a" in read(layout, f"{copy}/Level.prop.st")

    def test_a_method_after_the_init_method_in_the_layouts_order(self, tmp_path: Path) -> None:
        # `FB_Init.meth.st` sorts before `Open.meth.st` and `Zeta.meth.st`
        layout = fb_project(
            tmp_path,
            FB_IO,
            {
                "FB_T.fb.st^/FB_Init.meth.st": self.USER_INIT.replace("fb_init", "FB_Init"),
                "FB_T.fb.st^/Open.meth.st": self.OPEN,
                "FB_T.fb.st^/Zeta.meth.st": self.OPEN.replace("Open", "Zeta"),
            },
        )
        generate(layout, [PLUS])
        interface = names_in(layout, "ITF_T.itf^")
        assert {"Open.meth", "Zeta.meth"} <= interface
        assert {"Open.meth.st", "Zeta.meth.st"} <= names_in(
            layout, "Mutants/FB_T_Mut_m_000000f1.fb.st^"
        )
        assert read(layout, "FB_T_Wrapper.fb.st^/FB_Init.meth.st") == FB_INIT_TEXT


# ============================================================================== H-T6 VAR_IN_OUT

FB_INOUT = """\
FUNCTION_BLOCK FB_T
VAR_INPUT
    a : INT;
END_VAR
VAR_IN_OUT
    shared : INT;
END_VAR
VAR_INPUT
    b : INT;
END_VAR
VAR_OUTPUT
    q : INT;
END_VAR

q := a + b + shared;
END_FUNCTION_BLOCK
"""


def test_a_var_in_out_keeps_its_name_and_later_inputs_are_still_renamed(tmp_path: Path) -> None:
    layout = fb_project(tmp_path, FB_INOUT)
    # `q := a + b + shared;` is line 15, the first `+` is column 8
    generate(layout, [tm("m_000000f4", 15, 8, "+", "-")])
    copy = flat(read(layout, "Mutants/FB_T_Mut_m_000000f4.fb.st"))
    assert "VAR_IN_OUT shared : INT; END_VAR" in copy
    assert "_mut_shared" not in copy
    assert "VAR_INPUT _mut_a : INT; END_VAR" in copy
    assert "VAR_INPUT _mut_b : INT; END_VAR" in copy
    assert "VAR_OUTPUT _mut_q : INT; END_VAR" in copy
    assert flat(read(layout, "Mutants/FB_T_Mut_m_000000f4.fb.st^/Call.meth.st")) == (
        "METHOD Call VAR_INPUT END_VAR _mut_q := _mut_a - _mut_b + shared; END_METHOD"
    )


# ============================================================================== H-T7 header


class TestMutantCopyHeader:
    BODY = (
        "VAR_INPUT\n    a : INT;\nEND_VAR\nVAR_OUTPUT\n    q : INT;\nEND_VAR\n\n"
        "q := a + 1;\nEND_FUNCTION_BLOCK\n"
    )

    @pytest.mark.parametrize(
        ("header", "keyword", "extra_lines"),
        [
            ("function_block fb_t", "function_block", 0),
            ("Function_Block FB_T", "Function_Block", 0),
            ("FUNCTION_BLOCK FB_T", "FUNCTION_BLOCK", 0),
            ("{attribute 'no_check'}\nFUNCTION_BLOCK FB_T", "FUNCTION_BLOCK", 1),
            ("// note\nfunction_block FB_T", "function_block", 1),
            ("(* header comment *)\nFunction_Block fb_t", "Function_Block", 1),
        ],
    )
    def test_the_header_becomes_the_implements_line_keeping_the_keyword(
        self, tmp_path: Path, header: str, keyword: str, extra_lines: int
    ) -> None:
        layout = fb_project(tmp_path, header + "\n" + self.BODY)
        # after the header line(s): 6 lines of sections, a blank line, then the body line
        line = extra_lines + 1 + 6 + 1 + 1
        generate(layout, [tm("m_000000f5", line, 8, "+", "-")])
        lines = read(layout, "Mutants/FB_T_Mut_m_000000f5.fb.st").splitlines()
        assert lines[extra_lines] == f"{keyword} FB_T_Mut_m_000000f5 IMPLEMENTS ITF_T"
        assert lines[:extra_lines] == header.splitlines()[:extra_lines]

    def test_only_the_first_header_line_is_changed(self, tmp_path: Path) -> None:
        fb = (
            "FUNCTION_BLOCK FB_T\n(*\nFUNCTION_BLOCK FB_T\n*)\n"
            "VAR_INPUT\n    a : INT;\nEND_VAR\nVAR_OUTPUT\n    q : INT;\nEND_VAR\n\n"
            "q := a + 1;\nEND_FUNCTION_BLOCK\n"
        )
        layout = fb_project(tmp_path, FB_IO)
        rewrite(layout, "FB_T.fb.st", fb)  # the layout rejects a repeated header: edit afterwards
        generate(layout, [tm("m_000000f6", 12, 8, "+", "-")])
        text = read(layout, "Mutants/FB_T_Mut_m_000000f6.fb.st")
        assert text.splitlines()[0] == "FUNCTION_BLOCK FB_T_Mut_m_000000f6 IMPLEMENTS ITF_T"
        assert "\nFUNCTION_BLOCK FB_T\n" in text
        assert text.count("IMPLEMENTS") == 1


# ============================================================================== H-T8 types


def test_the_property_type_is_cut_at_the_first_assignment(tmp_path: Path) -> None:
    fb = (
        "FUNCTION_BLOCK FB_T\nVAR_INPUT\n    arr : ARRAY [1..3] OF INT := [1, 2, 3];\n"
        "    p : ST_Point := (x := 1, y := 2);\nEND_VAR\nVAR_OUTPUT\n    q : INT;\nEND_VAR\n\n"
        "q := 1;\nEND_FUNCTION_BLOCK\n"
    )
    layout = fb_project(tmp_path, fb)
    # `q := 1;` is line 10: the `1` is column 6
    generate(layout, [tm("m_000000f7", 10, 6, "1", "2")])
    assert flat(read(layout, "ITF_T.itf^/arr.prop")) == (
        "PROPERTY_GET arr : ARRAY [1..3] OF INT END_PROPERTY "
        "PROPERTY_SET arr : ARRAY [1..3] OF INT END_PROPERTY"
    )
    assert flat(read(layout, "ITF_T.itf^/p.prop")) == (
        "PROPERTY_GET p : ST_Point END_PROPERTY PROPERTY_SET p : ST_Point END_PROPERTY"
    )
    for base in ("FB_T_Wrapper.fb.st^", "Mutants/FB_T_Mut_m_000000f7.fb.st^"):
        assert "PROPERTY_GET arr : ARRAY [1..3] OF INT\n" in read(layout, f"{base}/arr.prop.st")
        assert "PROPERTY_SET arr : ARRAY [1..3] OF INT\n" in read(layout, f"{base}/arr.prop.st")
        assert "PROPERTY_GET p : ST_Point\n" in read(layout, f"{base}/p.prop.st")
        assert "PROPERTY_SET p : ST_Point\n" in read(layout, f"{base}/p.prop.st")


# ============================================================================== H-T9 renaming


def test_renaming_is_case_insensitive_and_drops_only_leading_underscores(tmp_path: Path) -> None:
    fb = (
        "FUNCTION_BLOCK FB_T\nVAR_INPUT\n    nSpeed : INT;\n    XPos : INT;\n    __a : INT;\n"
        "END_VAR\nVAR_OUTPUT\n    q : INT;\nEND_VAR\n\n"
        "q := NSPEED + XPOS + __A + xpos;\nEND_FUNCTION_BLOCK\n"
    )
    layout = fb_project(tmp_path, fb)
    # line 11 `q := NSPEED + XPOS + __A + xpos;`: q=1, `:=`=3, NSPEED=6-11, space, `+`=13
    generate(layout, [tm("m_000000f8", 11, 13, "+", "-")])
    base = "Mutants/FB_T_Mut_m_000000f8.fb.st"
    assert flat(read(layout, f"{base}^/Call.meth.st")) == (
        "METHOD Call VAR_INPUT END_VAR _mut_q := _mut_nSpeed - _mut_XPos + _mut_a + _mut_XPos; "
        "END_METHOD"
    )
    assert "_mut_nSpeed : INT; _mut_XPos : INT; _mut_a : INT;" in flat(read(layout, base))


# ============================================================================== H-T10 bodies


class TestMethodAndPropertyBodies:
    FB = (
        "FUNCTION_BLOCK FB_T\nVAR_INPUT\n    nSpeed : INT;\nEND_VAR\n"
        "VAR_OUTPUT\n    q : INT;\nEND_VAR\n\nq := nSpeed;\nEND_FUNCTION_BLOCK\n"
    )

    @pytest.mark.parametrize("gap", ["\n", ""], ids=["blank line", "directly"])
    def test_method_lines_in_var_sections_and_the_header_are_copied_unchanged(
        self, tmp_path: Path, gap: str
    ) -> None:
        method = (
            "METHOD Open : BOOL (* uses nSpeed *)\n"
            "VAR\n    a : INT;\n    b : INT; (* was nSpeed *)\nEND_VAR\n"
            f"{gap}Open := nSpeed > 0;\nEND_METHOD\n"
        )
        layout = fb_project(tmp_path, self.FB, {"FB_T.fb.st^/Open.meth.st": method})
        # `q := nSpeed;` is line 9, `nSpeed` at column 6
        generate(layout, [tm("m_000000f9", 9, 6, "nSpeed", "1")])
        assert flat(read(layout, "Mutants/FB_T_Mut_m_000000f9.fb.st^/Open.meth.st")) == (
            "METHOD Open : BOOL (* uses nSpeed *) VAR a : INT; b : INT; (* was nSpeed *) END_VAR "
            "Open := _mut_nSpeed > 0; END_METHOD"
        )

    def test_property_lines_in_var_sections_are_copied_unchanged(self, tmp_path: Path) -> None:
        prop = (
            "PROPERTY_GET IsOpen : BOOL\n"
            "VAR\n    t : INT;\n    u : INT; (* was nSpeed *)\nEND_VAR\n"
            "IsOpen := nSpeed > 0;\nEND_PROPERTY\n"
        )
        layout = fb_project(tmp_path, self.FB, {"FB_T.fb.st^/IsOpen.prop.st": prop})
        generate(layout, [tm("m_000000fa", 9, 6, "nSpeed", "1")])
        assert flat(read(layout, "Mutants/FB_T_Mut_m_000000fa.fb.st^/IsOpen.prop.st")) == (
            "PROPERTY_GET IsOpen : BOOL VAR t : INT; u : INT; (* was nSpeed *) END_VAR "
            "IsOpen := _mut_nSpeed > 0; END_PROPERTY"
        )


# ============================================================================== H-T11 helpers


class TestHelperRedirection:
    CLAMP = (
        "FUNCTION Fn_Clamp : INT\nVAR_INPUT\n    x : INT;\nEND_VAR\n\n"
        "FN_CLAMP := x + 1;\nEND_FUNCTION\n"
    )
    CALLER = (
        "FUNCTION_BLOCK FB_T\nVAR_INPUT\n    a : INT;\nEND_VAR\nVAR_OUTPUT\n    q : INT;\nEND_VAR\n\n"  # noqa: E501
        "q := fn_clamp(a) + FN_CLAMP (a) + Fn_Clamp(a);\nEND_FUNCTION_BLOCK\n"
    )

    def test_calls_in_any_case_are_redirected_and_the_result_is_renamed(
        self, tmp_path: Path
    ) -> None:
        layout = fb_project(tmp_path, self.CALLER, {"Fn_Clamp.fn.st": self.CLAMP})
        # `FN_CLAMP := x + 1;` is line 6: FN_CLAMP=1-8, `:=`=10, x=13, `+`=15
        m = mutant("m_000000fc", "Fn_Clamp", "Fn_Clamp.fn.st", 6, 15, "+", "-")
        generate(layout, helpers=[("Fn_Clamp", [m])])
        call = read(layout, "Mutants/FB_T_Mut_m_000000fc.fb.st^/Call.meth.st")
        assert len(re.findall(r"Fn_Clamp_HMut_m_000000fc\s*\(", call)) == 3
        assert re.findall(r"\bfn_clamp\s*\(", call, re.IGNORECASE) == []
        helper = read(layout, "Mutants/Fn_Clamp_HMut_m_000000fc.fn.st")
        assert "Fn_Clamp_HMut_m_000000fc := x - 1;" in flat(helper)
        assert re.search(r"\bfn_clamp\b", helper, re.IGNORECASE) is None

    def test_an_fb_helper_declared_in_the_fb_and_in_one_of_its_methods(
        self, tmp_path: Path
    ) -> None:
        method = (
            "METHOD Use : INT\nVAR\n    h2 : FB_Help;\nEND_VAR\n\nh2(x := 1);\nUse := h2.y;\n"
            "END_METHOD\n"
        )
        layout = make_project(
            tmp_path, {**helper_files.FILES, "FB_Main.fb.st^/Use.meth.st": method}
        )
        # FB_Help line 9 `y := x + 1;`: `+` is column 8
        m = mutant("m_000000fd", "FB_Help", "FB_Help.fb.st", 9, 8, "+", "-")
        generate(layout, target="FB_Main", suite="TS_Main", helpers=[("FB_Help", [m])])
        assert "h : FB_Help_HMut_m_000000fd;" in flat(
            read(layout, "Mutants/FB_Main_Mut_m_000000fd.fb.st")
        )
        assert "h2 : FB_Help_HMut_m_000000fd;" in flat(
            read(layout, "Mutants/FB_Main_Mut_m_000000fd.fb.st^/Use.meth.st")
        )

    def test_in_an_fb_helper_copy_only_the_header_line_is_renamed(self, tmp_path: Path) -> None:
        helper = (
            "FUNCTION_BLOCK FB_Help\n(*\nFUNCTION_BLOCK FB_Help\n*)\n"
            "VAR_INPUT\n    x : INT;\nEND_VAR\nVAR_OUTPUT\n    y : INT;\nEND_VAR\n\n"
            "y := x + 1;\nEND_FUNCTION_BLOCK\n"
        )
        layout = make_project(tmp_path, helper_files.FILES)
        rewrite(layout, "FB_Help.fb.st", helper)  # the layout rejects a repeated header
        m = mutant("m_000000fe", "FB_Help", "FB_Help.fb.st", 12, 8, "+", "-")
        generate(layout, target="FB_Main", suite="TS_Main", helpers=[("FB_Help", [m])])
        text = read(layout, "Mutants/FB_Help_HMut_m_000000fe.fb.st")
        assert text.splitlines()[0] == "FUNCTION_BLOCK FB_Help_HMut_m_000000fe"
        assert "\nFUNCTION_BLOCK FB_Help\n" in text
        assert "y := x - 1;" in text


# ============================================================================== H-T12 shadow


class TestShadowSuiteHeader:
    def test_the_header_is_replaced_in_any_case_and_only_once(self, tmp_path: Path) -> None:
        suite = (
            "function_block ts_t EXTENDS CoUnit.FB_TestSuite\n"
            "VAR_INPUT\n    sut : FB_T;\nEND_VAR\n"
            "(*\nFUNCTION_BLOCK TS_T\n*)\n"
            "END_FUNCTION_BLOCK\n"
        )
        layout = fb_project(
            tmp_path, FB_IO, {"TS_T.fb.st": suite.replace("FUNCTION_BLOCK TS_T", "")}
        )
        rewrite(layout, "TS_T.fb.st", suite)  # the layout rejects a repeated header
        generate(layout)
        text = read(layout, "TS_T_Shadow.fb.st")
        assert text.splitlines()[0] == "FUNCTION_BLOCK TS_T_Shadow EXTENDS coUnit.FB_TestSuite"
        assert "\nFUNCTION_BLOCK TS_T\n" in text
        assert text.upper().count("EXTENDS") == 1
        assert "sut : ITF_T;" in text

    @pytest.mark.parametrize("header", ["Function_Block TS_T", "FUNCTION_BLOCK ts_t"])
    def test_other_spellings(self, tmp_path: Path, header: str) -> None:
        suite = (
            f"{header} EXTENDS CoUnit.FB_TestSuite\n"
            "VAR_INPUT\n    sut : FB_T;\nEND_VAR\n\nEND_FUNCTION_BLOCK\n"
        )
        layout = fb_project(tmp_path, FB_IO, {"TS_T.fb.st": suite})
        generate(layout)
        assert read(layout, "TS_T_Shadow.fb.st").splitlines()[0] == (
            "FUNCTION_BLOCK TS_T_Shadow EXTENDS coUnit.FB_TestSuite"
        )


# ============================================================================== H-T13 positions


class TestApplyingAMutantAtAPosition:
    """The FB's locals are not interface variables, so its body is copied as written."""

    HEAD = (
        "FUNCTION_BLOCK FB_T\nVAR_INPUT\n    i : INT;\nEND_VAR\n"
        "VAR\n    x : INT;\n    y : INT;\n    a : INT;\n    b : INT;\n    c : INT;\n"
        "    aaa : INT;\n    a_b : INT;\n    _x : INT;\nEND_VAR\n\n"
    )
    HEAD_LINES = 15  # the lines of HEAD; the first body line is line 16

    def body_of(
        self,
        tmp_path: Path,
        lines: list[str],
        end: str,
        m_line: int,
        col: int,
        original: str,
        replacement: str,
    ) -> str:
        layout = fb_project(tmp_path, self.HEAD + "\n".join(lines) + end)
        generate(layout, [tm("m_000000d1", self.HEAD_LINES + m_line, col, original, replacement)])
        call = read(layout, "Mutants/FB_T_Mut_m_000000d1.fb.st^/Call.meth.st")
        prefix = "METHOD Call\nVAR_INPUT\nEND_VAR\n\n"
        suffix = "\nEND_METHOD\n"
        assert call.startswith(prefix)
        assert call.endswith(suffix)
        return call[len(prefix) : -len(suffix)].strip("\n")

    def test_a_line_one_past_the_end_is_an_error_with_the_exact_text(self, tmp_path: Path) -> None:
        text = self.HEAD + "x := 1;\nEND_FUNCTION_BLOCK\n"
        layout = fb_project(tmp_path, text)
        last = text.count("\n")
        assert last == self.HEAD_LINES + 2
        with pytest.raises(Codesys4MutationError) as caught:
            generate(layout, [tm("m_000000d2", last + 1, 1, "x", "y")])
        assert str(caught.value) == f"Mutation line is outside source file: FB_T (line {last + 1})"

    def test_the_last_line_itself_is_inside_the_file(self, tmp_path: Path) -> None:
        text = self.HEAD + "x := 1;\nEND_FUNCTION_BLOCK\n"
        layout = fb_project(tmp_path, text)
        with pytest.raises(Codesys4MutationError, match="Mutation token mismatch"):
            generate(layout, [tm("m_000000d2", text.count("\n"), 1, "x", "y")])

    def test_without_a_final_newline_the_count_is_the_same(self, tmp_path: Path) -> None:
        text = self.HEAD + "x := 1;"
        layout = fb_project(tmp_path, text)
        last = text.count("\n") + 1
        with pytest.raises(Codesys4MutationError) as caught:
            generate(layout, [tm("m_000000d2", last + 1, 1, "x", "y")])
        assert str(caught.value) == f"Mutation line is outside source file: FB_T (line {last + 1})"

    def test_the_text_at_the_column_wins_over_a_nearby_equal_token(self, tmp_path: Path) -> None:
        end = "\nEND_FUNCTION_BLOCK\n"
        assert self.body_of(tmp_path, ["x := aaa;"], end, 1, 7, "aa", "--") == "x := a--;"

    def test_a_token_that_ends_the_line_is_found(self, tmp_path: Path) -> None:
        end = "\nEND_FUNCTION_BLOCK\n"
        assert self.body_of(tmp_path, ["y := a + b"], end, 1, 1, "b", "c") == "y := a + c"

    def test_a_token_at_the_end_of_a_file_without_a_final_newline(self, tmp_path: Path) -> None:
        body = self.body_of(tmp_path, ["x := 1;", "y := a"], "", 2, 1, "a", "b")
        assert body.splitlines()[-1] == "y := b"

    @pytest.mark.parametrize(
        ("line", "col", "original", "replacement", "expected"),
        [
            ("x := a;", 6, "a", "b", "x := b;"),
            ("x := a ;", 6, "a", "b", "x := b ;"),
            ("x:=a;", 4, "a", "b", "x:=b;"),
            ("a_b := 1;", 1, "a", "c", "c _b := 1;"),
            ("a_b := 1;", 3, "b", "c", "a_ c := 1;"),
            ("_x := 1;", 2, "x", "y", "_ y := 1;"),
        ],
    )
    def test_spaces_next_to_spaces_symbols_and_underscores(
        self, tmp_path: Path, line: str, col: int, original: str, replacement: str, expected: str
    ) -> None:
        assert line[col - 1] == original
        end = "\nEND_FUNCTION_BLOCK\n"
        assert self.body_of(tmp_path, [line], end, 1, col, original, replacement) == expected

    def test_a_replacement_at_column_one_gets_no_leading_space(self, tmp_path: Path) -> None:
        end = "\nEND_FUNCTION_BLOCK\n"
        assert self.body_of(tmp_path, ["a := b;"], end, 1, 1, "a", "c") == "c := b;"

    def test_a_replacement_at_column_one_of_the_last_line_without_a_newline(
        self, tmp_path: Path
    ) -> None:
        body = self.body_of(tmp_path, ["x := 1;", "a := b"], "", 2, 1, "a", "c")
        assert body.splitlines()[-1] == "c := b"


# ============================================================================== H-T14 errors


class TestExactErrorTexts:
    def test_an_existing_output(self, r6: Codesys4ProjectLayout, tmp_path: Path) -> None:
        (tmp_path / "taken").mkdir()
        resolved = str((tmp_path / "taken").resolve())
        if sys.platform == "win32":
            resolved = "\\\\?\\" + resolved
        with pytest.raises(FileExistsError) as caught:
            copy_native_project(r6, tmp_path / "taken")
        assert str(caught.value) == f"Native project output already exists: {resolved}"

    def test_a_mutant_in_a_file_the_target_does_not_have(self, r6: Codesys4ProjectLayout) -> None:
        missing = mutant(
            "m_000000d3",
            "FB_Valve",
            "FB_Valve.fb.st^/Missing.meth.st",
            3,
            1,
            "x",
            "y",
            child="Missing",
        )
        with pytest.raises(Codesys4MutationError) as caught:
            generate_native_artifacts(r6, r6.project_root, "FB_Valve", "TS_Valve", [missing])
        assert str(caught.value) == (
            "Mutant m_000000d3: no METHOD or PROPERTY file FB_Valve.fb.st^/Missing.meth.st"
        )

    @pytest.mark.parametrize(
        ("helper_name", "helper_text", "main_decl"),
        [
            (
                "Fn_Bad",
                "FUNCTION Fn_Other : INT\nVAR_INPUT\n    x : INT;\nEND_VAR\n\n"
                "Fn_Other := x + 1;\nEND_FUNCTION\n",
                "",
            ),
            (
                "FB_Bad",
                "FUNCTION_BLOCK FB_Other\nVAR_INPUT\n    x : INT;\nEND_VAR\n\n"
                "y := x + 1;\nEND_FUNCTION_BLOCK\n",
                "VAR\n    h : FB_Bad;\nEND_VAR\n",
            ),
        ],
    )
    def test_a_helper_whose_file_does_not_declare_it(
        self, tmp_path: Path, helper_name: str, helper_text: str, main_decl: str
    ) -> None:
        main = (
            "FUNCTION_BLOCK FB_T\nVAR_INPUT\n    a : INT;\nEND_VAR\n"
            f"VAR_OUTPUT\n    q : INT;\nEND_VAR\n{main_decl}\nq := a;\nEND_FUNCTION_BLOCK\n"
        )
        ext = "fn" if helper_name.startswith("Fn_") else "fb"
        layout = fb_project(tmp_path, main, {f"{helper_name}.{ext}.st": helper_text})
        # line 6: the `+` is at column 20 (Fn_Other := x + 1) or 8 (y := x + 1)
        col = 20 if ext == "fn" else 8
        line = 6
        m = mutant("m_000000d4", helper_name, f"{helper_name}.{ext}.st", line, col, "+", "-")
        with pytest.raises(Codesys4MutationError) as caught:
            generate(layout, helpers=[(helper_name, [m])])
        assert str(caught.value) == f"Could not rename native declaration for {helper_name}"

    def test_a_missing_task_configuration(self, tmp_path: Path) -> None:
        root = tmp_path / "S.fbsdev"
        (root / APP).mkdir(parents=True)
        with pytest.raises(FileNotFoundError) as caught:
            schedule_runner(root)
        assert str(caught.value).startswith("Native task configuration not found: ")
        assert str(caught.value).endswith(os.path.join(APP, "TaskConfiguration.json"))

    @pytest.mark.parametrize(
        "data", [{"taskGroups": []}, {"taskGroups": [{"groupName": "G", "tasks": {}}]}, {}]
    )
    def test_no_tasks(self, tmp_path: Path, data: Any) -> None:
        root = write_tasks(tmp_path, data)
        with pytest.raises(ValueError, match=r"^Native task configuration contains no tasks$") as e:
            schedule_runner(root)
        assert str(e.value) == "Native task configuration contains no tasks"

    def test_a_group_without_a_tasks_key_is_skipped(self, tmp_path: Path) -> None:
        data = {
            "taskGroups": [
                {"groupName": "G0"},
                {
                    "groupName": "G1",
                    "tasks": {
                        "First": {"calls": ["PLC_PRG"], "priority": 1},
                        "Second": {"calls": ["Other"], "priority": 2},
                    },
                },
            ]
        }
        root = write_tasks(tmp_path, data)
        schedule_runner(root)
        result = json.loads((root / APP / "TaskConfiguration.json").read_bytes().decode("utf-8"))
        assert result["taskGroups"][0] == {"groupName": "G0"}
        assert result["taskGroups"][1]["tasks"]["First"]["calls"] == ["MUT_RUNNER"]
        assert result["taskGroups"][1]["tasks"]["Second"]["calls"] == []


# ============================================================================== H-T15 robocopy


@pytest.mark.skipif(sys.platform != "win32", reason="robocopy is a Windows tool")
class TestRobocopyCall:
    @pytest.fixture
    def cached(self, r6: Codesys4ProjectLayout) -> Codesys4ProjectLayout:
        (r6.project_root / ".library-cache").mkdir()
        (r6.project_root / ".library-cache" / "a.library").write_bytes(b"A")
        return r6

    @staticmethod
    def spy(monkeypatch: pytest.MonkeyPatch, result: Any) -> list[tuple[Any, dict[str, Any]]]:
        calls: list[tuple[Any, dict[str, Any]]] = []
        real_run = subprocess.run

        def fake(command: Any, *args: Any, **kwargs: Any) -> Any:
            first = command[0] if isinstance(command, (list, tuple)) else command
            if str(first).lower() == "robocopy":
                calls.append((command, kwargs))
                if isinstance(result, BaseException):
                    raise result
                return subprocess.CompletedProcess(command, result[0], result[1], result[2])
            return real_run(command, *args, **kwargs)

        monkeypatch.setattr(subprocess, "run", fake)
        return calls

    def test_the_command_line_and_the_options(
        self, cached: Codesys4ProjectLayout, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls = self.spy(monkeypatch, (1, "", ""))
        output = tmp_path / "out"
        copy_native_project(cached, output)
        assert len(calls) == 1
        command, kwargs = calls[0]
        assert isinstance(command, list)
        assert command[0] == "robocopy"
        assert command[3:] == [
            "/E",
            "/COPY:DAT",
            "/R:0",
            "/W:0",
            "/NFL",
            "/NDL",
            "/NJH",
            "/NJS",
        ]
        assert not command[1].startswith("\\\\?\\")
        assert not command[2].startswith("\\\\?\\")
        assert os.path.normcase(os.path.realpath(command[1])) == os.path.normcase(
            os.path.realpath(cached.project_root / ".library-cache")
        )
        assert os.path.normcase(os.path.realpath(command[2])) == os.path.normcase(
            os.path.realpath(output / ".library-cache")
        )
        assert kwargs == {"check": False, "capture_output": True, "text": True}

    def test_exit_code_7_is_success(
        self, cached: Codesys4ProjectLayout, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self.spy(monkeypatch, (7, "", ""))
        assert copy_native_project(cached, tmp_path / "out") == tmp_path / "out"

    @pytest.mark.parametrize(
        ("stdout", "stderr", "shown"), [("OUT", "ERR", "ERR"), ("OUT", "", "OUT"), ("", "", "")]
    )
    def test_exit_code_8_is_a_runtime_error_with_stderr_else_stdout(
        self,
        cached: Codesys4ProjectLayout,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        stdout: str,
        stderr: str,
        shown: str,
    ) -> None:
        self.spy(monkeypatch, (8, stdout, stderr))
        with pytest.raises(RuntimeError) as caught:
            copy_native_project(cached, tmp_path / "out")
        assert str(caught.value) == (
            "Unable to copy the CODESYS library cache with robocopy:\n" + shown
        )

    def test_an_os_error_is_a_runtime_error_with_the_cause(
        self, cached: Codesys4ProjectLayout, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        cause = OSError("no robocopy")
        self.spy(monkeypatch, cause)
        with pytest.raises(RuntimeError) as caught:
            copy_native_project(cached, tmp_path / "out")
        assert str(caught.value) == "Unable to copy the CODESYS library cache"
        assert caught.value.__cause__ is cause
