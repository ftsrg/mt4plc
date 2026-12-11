"""Clean-room tests of the harness's "Checkpoint 3 clean-up" clauses H-U1 to H-U7.

docs/contracts/codesys-harness.md, "Checkpoint 3 clean-up". Every expected text is written here
from the contract's wording or worked out by hand (lengths of names counted in the comments).
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import types
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from mt4plc.platforms.codesys import harness
from mt4plc.platforms.codesys.harness import (
    RunnerTarget,
    copy_native_project,
    generate_native_artifacts,
    schedule_runner,
)
from mt4plc.platforms.codesys.layout import (
    Codesys4ProjectError,
    Codesys4ProjectLayout,
    to_extended_path,
)
from tests.unit.platforms.codesys.test_harness import (
    APP,
    make_project,
    mutant,
    read,
    runner_text,
)
from tests.unit.platforms.codesys.test_harness_triage import fb_project, rewrite

# ============================================================================== H-U1 state 12

INDENT = " " * 8  # the contract's condition line: eight spaces, then IF RIGHT(...


def condition(instance: str, size: int) -> str:
    return f"{INDENT}IF RIGHT(stResults.TestSuiteResults[i].Name, {size}) = '{instance}' THEN"


def twelve_targets() -> list[RunnerTarget]:
    return [
        RunnerTarget(f"FB_N{n}", f"FB_N{n}_Wrapper", f"TS_N{n}_Shadow", (f"m_{n:08x}",))
        for n in range(1, 13)
    ]


def lines_of(text: str) -> list[str]:
    return text.replace("\r\n", "\n").split("\n")


class TestHU1StateTwelveMatchesTheEndOfTheName:
    def test_the_three_lengths_of_the_contract(self, tmp_path: Path) -> None:
        # len("fbTestSuiteReal_T1") = 18 (fb 2 + Test 4 + Suite 5 + Real 4 + _T1 3),
        # len("fbTestSuiteReal_T10") = 19,
        # len("fbTestSuiteMutant_m_00000001_T1") = 31
        # (fbTestSuite 11 + Mutant 6 + _m_00000001 11 + _T1 3)
        targets = [RunnerTarget("FB_A", "FB_A_Wrapper", "TS_A_Shadow", ("m_00000001",))]
        text = lines_of(runner_text(tmp_path, targets))
        assert condition("fbTestSuiteReal_T1", 18) in text
        assert condition("fbTestSuiteMutant_m_00000001_T1", 31) in text

    def test_with_twelve_targets_the_t1_t10_t11_conditions_are_three_different_lines(
        self, tmp_path: Path
    ) -> None:
        text = lines_of(runner_text(tmp_path, twelve_targets()))
        t1 = condition("fbTestSuiteReal_T1", 18)
        t10 = condition("fbTestSuiteReal_T10", 19)
        t11 = condition("fbTestSuiteReal_T11", 19)
        assert len({t1, t10, t11}) == 3
        for line in (t1, t10, t11):
            assert text.count(line) == 1, line

    def test_every_size_is_the_length_of_its_instance_name_and_names_are_unique(
        self, tmp_path: Path
    ) -> None:
        text = runner_text(tmp_path, twelve_targets())
        quoted = re.findall(r"RIGHT\([^,]*, (\d+)\) = '([^']*)'", text)
        assert quoted
        for size, instance in quoted:
            assert int(size) == len(instance)
        names = [instance for _, instance in quoted]
        assert len(names) == len(set(names))  # one condition per instance

    def test_no_find_remains_anywhere_in_the_runner(self, tmp_path: Path) -> None:
        text = runner_text(tmp_path, twelve_targets())
        assert "FIND(" not in text.upper()

    def test_the_condition_is_followed_by_the_assignment_and_end_if(self, tmp_path: Path) -> None:
        targets = [RunnerTarget("FB_A", "FB_A_Wrapper", "TS_A_Shadow", ("m_00000001",))]
        text = lines_of(runner_text(tmp_path, targets))
        i = text.index(condition("fbTestSuiteReal_T1", 18))
        results = "stResults.TestSuiteResults[i].NumberOfFailedTests"
        assert text[i + 1 : i + 3] == [
            f"{INDENT}    bBaselinePassed_T1 := ({results} = 0);",
            f"{INDENT}END_IF;",
        ]
        j = text.index(condition("fbTestSuiteMutant_m_00000001_T1", 31))
        assert text[j + 1 : j + 3] == [
            f"{INDENT}    bMutant_m_00000001_T1Killed := ({results} > 0);",
            f"{INDENT}END_IF;",
        ]

    def test_a_mutant_of_two_targets_has_one_condition_per_target(self, tmp_path: Path) -> None:
        targets = [
            RunnerTarget("FB_A", "FB_A_Wrapper", "TS_A_Shadow", ("m_0000000b",)),
            RunnerTarget("FB_B", "FB_B_Wrapper", "TS_B_Shadow", ("m_0000000b",)),
        ]
        text = lines_of(runner_text(tmp_path, targets))
        # len("fbTestSuiteMutant_m_0000000b_T1") = 31 as well
        assert text.count(condition("fbTestSuiteMutant_m_0000000b_T1", 31)) == 1
        assert text.count(condition("fbTestSuiteMutant_m_0000000b_T2", 31)) == 1

    def test_the_declarations_and_state_zero_are_unchanged(self, tmp_path: Path) -> None:
        targets = [RunnerTarget("FB_A", "FB_A_Wrapper", "TS_A_Shadow", ("m_00000001",))]
        text = runner_text(tmp_path, targets)
        assert "fbTestSuiteReal_T1(sut := fbReal_T1);" in text
        assert "fbTestSuiteMutant_m_00000001_T1(sut := fbMutant_m_00000001_T1);" in text
        assert text.count("CoUnit.RUN();") == 1
        assert "CoUnit.GVL_coUnit.coUnitRunner.AllTestSuitesFinished" in text


# H-U1, at module level: mutmut runs pytest several times in one process, and Hypothesis fails a
# @given method called from a second instance of its class (HealthCheck.differing_executors).
@given(
    counts=st.lists(st.integers(min_value=0, max_value=3), min_size=1, max_size=12),
    digits=st.integers(min_value=1, max_value=8),
)
@settings(max_examples=40, deadline=None)
def test_every_instance_has_exactly_one_right_condition_of_its_own_length(
    tmp_path_factory: pytest.TempPathFactory, counts: list[int], digits: int
) -> None:
    targets = [
        RunnerTarget(
            f"FB_N{k}",
            f"FB_N{k}_Wrapper",
            f"TS_N{k}_Shadow",
            tuple(f"m_{(k * 10 + m):0{digits}x}" for m in range(count)),
        )
        for k, count in enumerate(counts, 1)
    ]
    text = lines_of(runner_text(tmp_path_factory.mktemp("rt"), targets))
    instances = []
    for k, target in enumerate(targets, 1):
        instances.append(f"fbTestSuiteReal_T{k}")
        instances.extend(f"fbTestSuiteMutant_{mid}_T{k}" for mid in target.mutant_ids)
    for instance in instances:
        assert text.count(condition(instance, len(instance))) == 1, instance
    assert sum("IF RIGHT(" in line for line in text) == len(instances)
    assert not any("FIND(" in line for line in text)


# ============================================================================== H-U2 Call body

FB_U2 = (
    "FUNCTION_BLOCK FB_T\n"
    "VAR_INPUT\n  a:INT;\nEND_VAR\n"
    "\n  x := 1;\n\n  y := 2;\n"
    "END_FUNCTION_BLOCK\n"
)
CALL_HEAD = "METHOD Call\nVAR_INPUT\nEND_VAR\n\n"
CALL_TAIL = "\nEND_METHOD\n"


class TestHU2CallBody:
    def call_file(self, tmp_path: Path, fb: str, m: Any) -> str:
        layout = fb_project(tmp_path, fb)
        generate_native_artifacts(layout, layout.project_root, "FB_T", "TS_T", [m])
        return read(layout, f"Mutants/FB_T_Mut_{m.id}.fb.st^/Call.meth.st")

    # The four examples of H-U2 (the clause's expected `<body>`), each with a one-token mutant.
    # The mutant changes one digit of a statement; the expected body is the clause's body with that
    # digit changed. Columns are counted by hand: in `  y := 2;` the digit is at column 8.

    def test_example_1_blank_lines_and_indentation_are_kept(self, tmp_path: Path) -> None:
        # line 8 is `  y := 2;`
        assert FB_U2.splitlines()[7] == "  y := 2;"
        m = mutant("m_000000a1", "FB_T", "FB_T.fb.st", 8, 8, "2", "3")
        body = "\n  x := 1;\n\n  y := 3;\n"
        assert self.call_file(tmp_path, FB_U2, m) == CALL_HEAD + body + CALL_TAIL

    def test_example_2_an_end_function_block_line_in_the_middle_goes_with_its_break(
        self, tmp_path: Path
    ) -> None:
        fb = FB_U2.replace("  x := 1;\n", "  x := 1;\n  end_Function_Block  \n")
        assert fb.splitlines()[8] == "  y := 2;"  # line 9
        m = mutant("m_000000a2", "FB_T", "FB_T.fb.st", 9, 8, "2", "3")
        # clause: "\n  x := 1;\n\n  y := 2;\n", not "\n  x := 1;\n\n\n  y := 2;\n"
        body = "\n  x := 1;\n\n  y := 3;\n"
        assert self.call_file(tmp_path, fb, m) == CALL_HEAD + body + CALL_TAIL

    def test_example_3_the_blank_lines_above_the_word_go_too(self, tmp_path: Path) -> None:
        fb = (
            "FUNCTION_BLOCK FB_T\nVAR_INPUT\n  a:INT;\nEND_VAR\n"
            "  x := 1;\n\n\n  END_FUNCTION_BLOCK\n  y := 1;\n"
        )
        assert fb.splitlines()[8] == "  y := 1;"  # line 9
        m = mutant("m_000000a8", "FB_T", "FB_T.fb.st", 9, 8, "1", "2")
        # clause: "\n  x := 1;\n\n  y := 1;\n"
        body = "\n  x := 1;\n\n  y := 2;\n"
        assert self.call_file(tmp_path, fb, m) == CALL_HEAD + body + CALL_TAIL

    def test_example_4_without_end_var_the_header_line_is_part_of_the_body(
        self, tmp_path: Path
    ) -> None:
        fb = "FUNCTION_BLOCK FB_T\n  x := 1;\nEND_FUNCTION_BLOCK\n"
        m = mutant("m_000000a3", "FB_T", "FB_T.fb.st", 2, 8, "1", "2")
        # clause: "FUNCTION_BLOCK T\n  x := 1;\n" (T is FB_T here)
        body = "FUNCTION_BLOCK FB_T\n  x := 2;\n"
        assert self.call_file(tmp_path, fb, m) == CALL_HEAD + body + CALL_TAIL

    def test_an_end_function_block_line_in_the_body_is_deleted_in_any_case(
        self, tmp_path: Path
    ) -> None:
        # the end-of-the-text rule: the final END_FUNCTION_BLOCK line (any case) with all the
        # trailing whitespace goes, one break stays after the last statement
        fb = FB_U2.replace("END_FUNCTION_BLOCK\n", "  end_function_block  \n\n\n")
        m = mutant("m_000000a9", "FB_T", "FB_T.fb.st", 8, 8, "2", "3")
        body = "\n  x := 1;\n\n  y := 3;\n"
        assert self.call_file(tmp_path, fb, m) == CALL_HEAD + body + CALL_TAIL


# ============================================================================== H-U3 path text


class TestHU3SchedulerPath:
    def test_the_path_is_the_extended_task_configuration_path(self, tmp_path: Path) -> None:
        root = tmp_path / "S.fbsdev"
        (root / APP).mkdir(parents=True)
        with pytest.raises(FileNotFoundError) as caught:
            schedule_runner(root)
        expected = str(to_extended_path(root) / "Application.iecapp^" / "TaskConfiguration.json")
        assert str(caught.value) == f"Native task configuration not found: {expected}"

    @pytest.mark.skipif(sys.platform != "win32", reason="the \\\\?\\ prefix is Windows only")
    def test_on_windows_the_path_is_absolute_with_the_extended_prefix(self, tmp_path: Path) -> None:
        root = tmp_path / "S.fbsdev"
        (root / APP).mkdir(parents=True)
        with pytest.raises(FileNotFoundError) as caught:
            schedule_runner(root)
        shown = str(caught.value).removeprefix("Native task configuration not found: ")
        assert shown.startswith("\\\\?\\")
        assert shown.endswith("\\Application.iecapp^\\TaskConfiguration.json")

    @pytest.mark.skipif(sys.platform != "win32", reason="the \\\\?\\ prefix is Windows only")
    def test_a_relative_project_root_is_made_absolute(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (tmp_path / "S.fbsdev" / APP).mkdir(parents=True)
        monkeypatch.chdir(tmp_path)
        with pytest.raises(FileNotFoundError) as caught:
            schedule_runner("S.fbsdev")
        shown = str(caught.value).removeprefix("Native task configuration not found: ")
        assert shown == str(
            to_extended_path(Path("S.fbsdev")) / "Application.iecapp^" / "TaskConfiguration.json"
        )
        assert shown.startswith("\\\\?\\" + str(tmp_path.resolve()).replace("/", "\\")[:2])


# ============================================================================ H-U4 header


class TestHU4HeaderRepeatedInAComment:
    def test_discovery_rejects_a_header_repeated_in_a_block_comment(self, tmp_path: Path) -> None:
        text = "FUNCTION_BLOCK FB_T\n(*\nFUNCTION_BLOCK FB_T\n*)\nEND_FUNCTION_BLOCK\n"
        with pytest.raises(Codesys4ProjectError) as caught:
            make_project(tmp_path, {"FB_T.fb.st": text})
        message = str(caught.value)
        assert message.startswith(
            "Multiple POU/object declarations are not supported in one source file: "
        )
        assert message.endswith("(FUNCTION_BLOCK FB_T, FUNCTION_BLOCK FB_T)")

    def test_only_the_first_header_line_is_changed_after_the_file_changed(
        self, tmp_path: Path
    ) -> None:
        # the layout was discovered with a clean file; the file then gets a second header line
        layout = fb_project(tmp_path, FB_U2)
        rewrite(
            layout,
            "FB_T.fb.st",
            FB_U2.replace("END_VAR\n", "(*\nFUNCTION_BLOCK FB_T\n*)\nEND_VAR\n", 1),
        )
        # a second header line inside the declaration; the lines moved by 3, `  y := 2;` is 11
        m = mutant("m_000000a4", "FB_T", "FB_T.fb.st", 11, 8, "2", "3")
        generate_native_artifacts(layout, layout.project_root, "FB_T", "TS_T", [m])
        copy = read(layout, "Mutants/FB_T_Mut_m_000000a4.fb.st")
        assert copy.startswith("FUNCTION_BLOCK FB_T_Mut_m_000000a4 IMPLEMENTS ITF_T")
        assert copy.count("FUNCTION_BLOCK FB_T\n") == 1  # the later header line is kept


# ============================================================================== H-U5 comments


class TestHU5CommentLinesAreRenamedToo:
    def test_a_comment_line_of_a_method_file_is_renamed(self, tmp_path: Path) -> None:
        fb = (
            "FUNCTION_BLOCK FB_T\nVAR_INPUT\n    a : INT;\nEND_VAR\nVAR_OUTPUT\n    q : INT;\n"
            "END_VAR\n\nq := a;\nEND_FUNCTION_BLOCK\n"
        )
        method = "// a comment\nMETHOD Foo : INT\n// a second comment\nFoo := a;\nEND_METHOD\n"
        layout = fb_project(tmp_path, fb, {"FB_T.fb.st^/Foo.meth.st": method})
        m = mutant("m_000000a5", "FB_T", "FB_T.fb.st", 9, 6, "a", "1")
        generate_native_artifacts(layout, layout.project_root, "FB_T", "TS_T", [m])
        text = read(layout, "Mutants/FB_T_Mut_m_000000a5.fb.st^/Foo.meth.st")
        lines = text.splitlines()
        assert "// _mut_a comment" in lines  # before the header
        assert "// _mut_a second comment" in lines  # after the header
        assert "Foo := _mut_a;" in lines
        assert "METHOD Foo : INT" in lines  # the METHOD line itself is copied unchanged


# ============================================================================== H-U6 nt branch


class TestHU6RobocopyBranchOnAnyOs:
    @pytest.fixture
    def cached(self, tmp_path: Path) -> Codesys4ProjectLayout:
        layout = make_project(tmp_path, {"FB_T.fb.st": FB_U2})
        (layout.project_root / ".library-cache").mkdir()
        (layout.project_root / ".library-cache" / "a.library").write_bytes(b"A")
        return layout

    @staticmethod
    def spy(monkeypatch: pytest.MonkeyPatch, result: Any) -> list[tuple[Any, dict[str, Any]]]:
        calls: list[tuple[Any, dict[str, Any]]] = []

        def fake(command: Any, *args: Any, **kwargs: Any) -> Any:
            calls.append((command, kwargs))
            if isinstance(result, BaseException):
                raise result
            return subprocess.CompletedProcess(command, result[0], result[1], result[2])

        monkeypatch.setattr(subprocess, "run", fake)
        return calls

    @staticmethod
    def as_windows(monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(harness, "os", types.SimpleNamespace(name="nt"))

    def test_the_command_line_is_built_for_nt(
        self, cached: Codesys4ProjectLayout, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls = self.spy(monkeypatch, (1, "", ""))
        self.as_windows(monkeypatch)
        output = tmp_path / "out"
        copy_native_project(cached, output)
        assert len(calls) == 1
        command, kwargs = calls[0]
        assert command[0] == "robocopy"
        assert command[3:] == [
            "/E", "/COPY:DAT", "/R:0", "/W:0", "/NFL", "/NDL", "/NJH", "/NJS",
        ]  # fmt: skip
        assert os.path.normcase(os.path.realpath(command[1])) == os.path.normcase(
            os.path.realpath(cached.project_root / ".library-cache")
        )
        assert os.path.normcase(os.path.realpath(command[2])) == os.path.normcase(
            os.path.realpath(output / ".library-cache")
        )
        assert not command[1].startswith("\\\\?\\")
        assert not command[2].startswith("\\\\?\\")
        assert kwargs == {"check": False, "capture_output": True, "text": True}

    @pytest.mark.parametrize("code", [0, 1, 3, 7])
    def test_exit_codes_below_eight_are_success(
        self,
        cached: Codesys4ProjectLayout,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        code: int,
    ) -> None:
        self.spy(monkeypatch, (code, "", ""))
        self.as_windows(monkeypatch)
        assert copy_native_project(cached, tmp_path / "out") == tmp_path / "out"

    @pytest.mark.parametrize(
        ("stdout", "stderr", "shown"), [("OUT", "ERR", "ERR"), ("OUT", "", "OUT")]
    )
    def test_exit_code_8_is_a_runtime_error(
        self,
        cached: Codesys4ProjectLayout,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        stdout: str,
        stderr: str,
        shown: str,
    ) -> None:
        self.spy(monkeypatch, (8, stdout, stderr))
        self.as_windows(monkeypatch)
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
        self.as_windows(monkeypatch)
        with pytest.raises(RuntimeError) as caught:
            copy_native_project(cached, tmp_path / "out")
        assert str(caught.value) == "Unable to copy the CODESYS library cache"
        assert caught.value.__cause__ is cause


# ============================================================================== H-U7 VAR flag

FB_U7 = (
    "FUNCTION_BLOCK FB_T\nVAR_INPUT\n    nSpeed : INT;\nEND_VAR\n"
    "VAR_OUTPUT\n    q : INT;\nEND_VAR\n"
    "\nq := nSpeed;\nEND_FUNCTION_BLOCK\n"
)


class TestHU7VarSections:
    def test_every_line_of_every_var_section_is_kept_and_the_body_is_renamed(
        self, tmp_path: Path
    ) -> None:
        method = (
            "METHOD Foo : INT\n"
            "VAR_INPUT\n    k : INT;\n    j : INT; (* was nSpeed *)\nEND_VAR\n"
            "VAR\n    t : INT; (* nSpeed *)\nEND_VAR\n"
            "Foo := nSpeed; (* nSpeed *)\n"
            "END_METHOD\n"
        )
        layout = fb_project(tmp_path, FB_U7, {"FB_T.fb.st^/Foo.meth.st": method})
        m = mutant("m_000000a6", "FB_T", "FB_T.fb.st", 9, 6, "nSpeed", "0")
        generate_native_artifacts(layout, layout.project_root, "FB_T", "TS_T", [m])
        lines = read(layout, "Mutants/FB_T_Mut_m_000000a6.fb.st^/Foo.meth.st").splitlines()
        assert "    j : INT; (* was nSpeed *)" in lines
        assert "    t : INT; (* nSpeed *)" in lines
        assert "Foo := _mut_nSpeed; (* _mut_nSpeed *)" in lines
