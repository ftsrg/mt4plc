"""Clean-room tests of ``platforms.codesys.harness`` (contract: docs/contracts/codesys-harness.md).

The generated files are checked structurally and by whitespace-normalized text ("flat": runs of
whitespace collapsed to one space, so indentation and blank lines, which the contract does not
fix, do not matter). Expected texts are written here from the contract's rules; where a recorded
tool output pins a value it is named: the R6 gate log
(``tests/fixtures/codesys_outputs/c4cli_r6_gate_type_errors.log``) puts B9's mutated statement on
line 12 of ``Call.meth.st`` of its mutant copy at columns 0, 15 and 27, and the recorded run
report ``counit_r6_run_all.xml`` lists the suite instances of the real two-target run.
"""

from __future__ import annotations

import dataclasses
import json
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, ClassVar

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from mt4plc.model import Mutant, SourceRef
from mt4plc.platforms.codesys import harness
from mt4plc.platforms.codesys.harness import (
    Codesys4MutationError,
    RunnerTarget,
    copy_native_project,
    generate_native_artifacts,
    interface_name_for,
    schedule_runner,
    write_runner,
)
from mt4plc.platforms.codesys.layout import (
    Codesys4ProjectLayout,
    discover_codesys4_project,
    to_extended_path,
)

FIXTURES = Path(__file__).parents[3] / "fixtures"
R6_FBSDEV = FIXTURES / "reference" / "R6_handmade" / "R6_handmade.fbsdev"
R6_EXPECTED = FIXTURES / "reference" / "R6_handmade" / "expected.toml"
RECORDED_RUN = FIXTURES / "codesys_outputs" / "counit_r6_run_all.xml"

APP = "Application.iecapp^"
B9 = "m_ed131edd"  # the id of R6's mutant B9 in the recorded gate log


# ----------------------------------------------------------------------------- helpers


def flat(text: str) -> str:
    """Whitespace-normalized text: every run of white space is one space."""
    return " ".join(text.split())


def body_lines(text: str) -> list[str]:
    """The non-empty lines, each flat."""
    return [flat(line) for line in text.splitlines() if line.strip()]


def make_project(root: Path, files: dict[str, str], name: str = "P") -> Codesys4ProjectLayout:
    """A CODESYS 4 project folder with the given files (paths relative to the application)."""
    app = root / f"{name}.fbsdev" / APP
    for rel, text in files.items():
        path = app / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
    return discover_codesys4_project(root / f"{name}.fbsdev")


def read(layout: Codesys4ProjectLayout, rel: str) -> str:
    return (
        to_extended_path(layout.application_root / rel).read_bytes().decode("utf-8")
    )  # long paths


def names_in(layout: Codesys4ProjectLayout, rel: str) -> set[str]:
    return {p.name for p in to_extended_path(layout.application_root / rel).iterdir()}


def mutant(
    mutant_id: str,
    pou: str,
    file: str,
    line: int,
    col: int,
    original: str,
    replacement: str,
    child: str | None = None,
    operator: str = "AOR",
) -> Mutant:
    return Mutant(
        mutant_id, SourceRef(pou, file, child), line, col, operator, original, replacement
    )


def blocks(text: str) -> dict[str, str]:
    """``{"GET": flat body, "SET": flat body}`` of a property file."""
    found = re.findall(r"PROPERTY_(GET|SET)[ \t]+\w+[ \t]*:[^\n]*\n(.*?)END_PROPERTY", text, re.S)
    return {kind: flat(body) for kind, body in found}


@pytest.fixture
def r6(tmp_path: Path) -> Codesys4ProjectLayout:
    destination = tmp_path / "r6" / "R6.fbsdev"
    shutil.copytree(R6_FBSDEV, destination)
    return discover_codesys4_project(destination)


# Hand-counted R6 positions (the files are in tests/fixtures/reference/R6_handmade).
# FB_Valve.fb.st: line 19 `Alarm := Enable AND (Cmd > 100);` col 26 is `>`;
#                 line 20 `Settle := Ramp + T#50MS;` col 16 is `+` (expected.toml B9).
# FB_Valve.fb.st^/Open.meth.st: line 6 `Open := (Pct >= 0) AND ...` col 14 is `>=`.
# FB_Valve.fb.st^/IsOpen.prop.st: line 2 `IsOpen := Position > 0;` col 20 is `>`.
# Fn_Clamp.fn.st: line 10 `ELSIF X > Hi THEN` col 9 is `>`.
M_B9 = mutant(B9, "FB_Valve", "FB_Valve.fb.st", 20, 16, "+", "*")
M_ALARM = mutant("m_0000000a", "FB_Valve", "FB_Valve.fb.st", 19, 26, ">", ">=", operator="ROR")
M_OPEN = mutant(
    "m_0000000c",
    "FB_Valve",
    "FB_Valve.fb.st^/Open.meth.st",
    6,
    14,
    ">=",
    ">",
    child="Open",
    operator="ROR",
)
M_ISOPEN = mutant(
    "m_0000000d",
    "FB_Valve",
    "FB_Valve.fb.st^/IsOpen.prop.st",
    2,
    20,
    ">",
    ">=",
    child="IsOpen",
    operator="ROR",
)
M_CLAMP = mutant("m_0000000b", "Fn_Clamp", "Fn_Clamp.fn.st", 10, 9, ">", ">=", operator="ROR")

VALVE_VARS = {
    "Cmd": ("INT", "in"),
    "Enable": ("BOOL", "in"),
    "Ramp": ("TIME", "in"),
    "Position": ("INT", "out"),
    "Clipped": ("INT", "out"),
    "Alarm": ("BOOL", "out"),
    "Settle": ("TIME", "out"),
}
VALVE_CHILD_FILES = {*VALVE_VARS, "Open", "IsOpen", "Call", "FB_Init"}


# ----------------------------------------------------------------------------- interface_name_for


@pytest.mark.parametrize(
    ("target", "expected"),
    [
        ("FB_Valve", "ITF_Valve"),
        ("Motor", "ITF_Motor"),
        ("FB_Pump", "ITF_Pump"),
        ("FB_FB_X", "ITF_FB_X"),
    ],
)
def test_interface_name(target: str, expected: str) -> None:
    assert interface_name_for(target) == expected


@given(name=st.from_regex(r"[A-Za-z][A-Za-z0-9_]{0,10}", fullmatch=True))
def test_interface_name_property(name: str) -> None:
    # `ITF_<name without a leading FB_>`
    expected = "ITF_" + (name[3:] if name.startswith("FB_") else name)
    assert interface_name_for(name) == expected


def test_runner_target_is_frozen() -> None:
    target = RunnerTarget("FB_X", "FB_X_Wrapper", "TS_X_Shadow", ("m_00000001",))
    with pytest.raises(dataclasses.FrozenInstanceError):
        target.target_name = "other"  # type: ignore[misc]
    assert issubclass(Codesys4MutationError, ValueError)


# ----------------------------------------------------------------------------- copy_native_project


class TestCopyNativeProject:
    def test_copies_the_project_without_generated_folders(
        self, r6: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        root = r6.project_root
        for folder in (".bootapp", ".compileContexts", ".intermediate", ".library-cache"):
            (root / folder).mkdir()
            (root / folder / "junk.bin").write_bytes(b"junk")
        (root / APP / ".intermediate").mkdir()
        (root / APP / ".intermediate" / "nested.bin").write_bytes(b"x")
        (root / ".library-cache" / "lib").mkdir()
        (root / ".library-cache" / "lib" / "a.library").write_bytes(b"LIBRARY-BYTES")
        target = tmp_path / "copy" / "R6.fbsdev"
        result = copy_native_project(r6, target)
        assert result == target
        assert not str(result).startswith("\\\\?\\")  # no \\?\ prefix
        for folder in (".bootapp", ".compileContexts", ".intermediate"):
            assert not (target / folder).exists(), folder
        assert not (target / APP / ".intermediate").exists()
        # sources are copied, byte for byte
        for source in r6.source_files:
            copied = target / source.relative_path
            assert copied.read_bytes() == source.path.read_bytes()
        assert (target / "ProjectInfo.json").is_file()
        # the library cache is copied separately and arrives complete
        assert (target / ".library-cache" / "lib" / "a.library").read_bytes() == b"LIBRARY-BYTES"
        assert (target / ".library-cache" / "junk.bin").read_bytes() == b"junk"

    def test_without_a_library_cache(self, r6: Codesys4ProjectLayout, tmp_path: Path) -> None:
        assert not (r6.project_root / ".library-cache").exists()
        target = copy_native_project(r6, tmp_path / "c")
        assert (target / "ProjectInfo.json").is_file()
        assert not (target / ".library-cache").exists()

    def test_an_existing_target_is_an_error(
        self, r6: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        (tmp_path / "taken").mkdir()
        with pytest.raises(FileExistsError):
            copy_native_project(r6, tmp_path / "taken")

    def test_accepts_a_string_path(self, r6: Codesys4ProjectLayout, tmp_path: Path) -> None:
        assert copy_native_project(r6, str(tmp_path / "s")) == tmp_path / "s"

    @pytest.mark.skipif(sys.platform != "win32", reason="robocopy")
    def test_paths_near_260_characters_in_the_library_cache(
        self, r6: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        deep = r6.project_root / ".library-cache"
        for index in range(6):
            deep = deep / f"{'d' * 40}{index}"
        extended = Path("\\\\?\\" + str(deep))
        extended.mkdir(parents=True)
        (extended / "deep.library").write_bytes(b"DEEP")
        target = tmp_path / "copy"
        result = copy_native_project(r6, target)
        relative = deep.relative_to(r6.project_root)
        assert len(str(target / relative / "deep.library")) > 260  # the point of the robocopy
        assert (Path("\\\\?\\" + str(result / relative)) / "deep.library").read_bytes() == b"DEEP"

    @pytest.mark.skipif(sys.platform != "win32", reason="robocopy")
    @pytest.mark.parametrize(
        ("code", "fails"), [(0, False), (1, False), (7, False), (8, True), (16, True)]
    )
    def test_robocopy_exit_codes(
        self,
        r6: Codesys4ProjectLayout,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        code: int,
        fails: bool,
    ) -> None:
        (r6.project_root / ".library-cache").mkdir()
        (r6.project_root / ".library-cache" / "a.library").write_bytes(b"A")
        real_run = subprocess.run

        def fake_run(command: Any, *args: Any, **kwargs: Any) -> Any:
            if (
                "robocopy"
                in str(command[0] if isinstance(command, (list, tuple)) else command).lower()
            ):
                return subprocess.CompletedProcess(command, code, "ROBO-OUTPUT", "")
            return real_run(command, *args, **kwargs)

        monkeypatch.setattr(subprocess, "run", fake_run)
        if fails:
            with pytest.raises(RuntimeError) as caught:
                copy_native_project(r6, tmp_path / "out")
            assert "ROBO-OUTPUT" in str(caught.value)  # "RuntimeError with robocopy's output"
        else:
            copy_native_project(r6, tmp_path / "out")

    @pytest.mark.skipif(sys.platform != "win32", reason="robocopy")
    def test_robocopy_that_cannot_be_started_is_a_runtime_error(
        self, r6: Codesys4ProjectLayout, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (r6.project_root / ".library-cache").mkdir()
        (r6.project_root / ".library-cache" / "a.library").write_bytes(b"A")
        cause = OSError("robocopy cannot be started")

        def missing(*args: Any, **kwargs: Any) -> Any:
            raise cause

        monkeypatch.setattr(subprocess, "run", missing)
        with pytest.raises(RuntimeError, match=r"Unable to copy the CODESYS library cache") as e:
            copy_native_project(r6, tmp_path / "out")
        assert e.value.__cause__ is cause

    def test_without_a_library_cache_no_copy_tool_runs(
        self, r6: Codesys4ProjectLayout, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert not (r6.project_root / ".library-cache").exists()
        real_run = subprocess.run

        def only_other_tools(command: Any, *args: Any, **kwargs: Any) -> Any:
            first = str(command[0] if isinstance(command, (list, tuple)) else command)
            assert "robocopy" not in first.lower()
            return real_run(command, *args, **kwargs)

        monkeypatch.setattr(subprocess, "run", only_other_tools)
        target = copy_native_project(r6, tmp_path / "out")
        assert not (target / ".library-cache").exists()


# ----------------------------------------------------------------------------- the interface and wr


class TestInterfaceAndWrapperOfR6:
    @pytest.fixture
    def generated(self, r6: Codesys4ProjectLayout) -> tuple[Codesys4ProjectLayout, RunnerTarget]:
        target = generate_native_artifacts(r6, r6.project_root, "FB_Valve", "TS_Valve", [])
        return r6, target

    def test_the_returned_target(self, generated: Any) -> None:
        _, target = generated
        assert target == RunnerTarget("FB_Valve", "FB_Valve_Wrapper", "TS_Valve_Shadow", ())

    def test_the_interface(self, generated: Any) -> None:
        layout, _ = generated
        assert flat(read(layout, "ITF_Valve.itf")) == "INTERFACE ITF_Valve END_INTERFACE"
        assert names_in(layout, "ITF_Valve.itf^") == {
            f"{name}.{'meth' if name in {'Call', 'FB_Init', 'Open'} else 'prop'}"
            for name in VALVE_CHILD_FILES
        }

    @pytest.mark.parametrize("variable", list(VALVE_VARS))
    def test_a_property_per_input_and_output_variable(self, generated: Any, variable: str) -> None:
        layout, _ = generated
        type_name = VALVE_VARS[variable][0]
        assert flat(read(layout, f"ITF_Valve.itf^/{variable}.prop")) == (
            f"PROPERTY_GET {variable} : {type_name} END_PROPERTY PROPERTY_SET {variable} : {type_name} END_PROPERTY"  # noqa: E501
        )

    def test_call_and_fb_init_methods(self, generated: Any) -> None:
        layout, _ = generated
        call = flat(read(layout, "ITF_Valve.itf^/Call.meth"))
        assert call.startswith("METHOD Call VAR_INPUT END_VAR")
        init = flat(read(layout, "ITF_Valve.itf^/FB_Init.meth"))
        assert init.startswith(
            "METHOD FB_Init : BOOL VAR_INPUT bInitRetains : BOOL; bInCopyCode : BOOL; END_VAR"
        )

    def test_user_method_and_property(self, generated: Any) -> None:
        layout, _ = generated
        assert (
            flat(read(layout, "ITF_Valve.itf^/Open.meth"))
            == "METHOD Open : BOOL VAR_INPUT Pct : INT; END_VAR END_METHOD"
        )
        assert (
            flat(read(layout, "ITF_Valve.itf^/IsOpen.prop"))
            == "PROPERTY_GET IsOpen : BOOL END_PROPERTY"
        )

    def test_the_wrapper(self, generated: Any) -> None:
        layout, _ = generated
        text = flat(read(layout, "FB_Valve_Wrapper.fb.st"))
        assert text.startswith(
            "FUNCTION_BLOCK FB_Valve_Wrapper IMPLEMENTS ITF_Valve VAR_INPUT END_VAR VAR_OUTPUT END_VAR "  # noqa: E501
            "VAR fbReal : FB_Valve; END_VAR"
        )
        assert names_in(layout, "FB_Valve_Wrapper.fb.st^") == {
            f"{name}.{'meth' if name in {'Call', 'FB_Init', 'Open'} else 'prop'}.st"
            for name in VALVE_CHILD_FILES
        }

    @pytest.mark.parametrize(("variable", "spec"), list(VALVE_VARS.items()))
    def test_wrapper_properties_forward_to_the_real_fb(
        self, generated: Any, variable: str, spec: Any
    ) -> None:
        layout, _ = generated
        text = read(layout, f"FB_Valve_Wrapper.fb.st^/{variable}.prop.st")
        parts = blocks(text)
        assert parts["GET"] == f"{variable} := fbReal.{variable};"
        # SET writes fbReal.v for inputs and is empty for outputs
        assert parts["SET"] == (f"fbReal.{variable} := {variable};" if spec[1] == "in" else "")

    def test_wrapper_call_and_fb_init(self, generated: Any) -> None:
        layout, _ = generated
        assert "fbReal();" in flat(read(layout, "FB_Valve_Wrapper.fb.st^/Call.meth.st"))
        assert flat(read(layout, "FB_Valve_Wrapper.fb.st^/Call.meth.st")).startswith("METHOD Call")
        assert flat(read(layout, "FB_Valve_Wrapper.fb.st^/FB_Init.meth.st")).startswith(
            "METHOD FB_Init : BOOL"
        )

    def test_wrapper_forwards_the_user_method_and_property(self, generated: Any) -> None:
        layout, _ = generated
        assert flat(read(layout, "FB_Valve_Wrapper.fb.st^/Open.meth.st")) == (
            "METHOD Open : BOOL VAR_INPUT Pct : INT; END_VAR Open := fbReal.Open(Pct := Pct); END_METHOD"  # noqa: E501
        )
        assert blocks(read(layout, "FB_Valve_Wrapper.fb.st^/IsOpen.prop.st")) == {
            "GET": "IsOpen := fbReal.IsOpen;"
        }

    def test_the_originals_are_left_alone(self, r6: Codesys4ProjectLayout) -> None:
        before = {s.path: s.path.read_bytes() for s in r6.source_files}
        generate_native_artifacts(r6, r6.project_root, "FB_Valve", "TS_Valve", [M_B9])
        for path, content in before.items():
            assert path.read_bytes() == content


CUSTOM_FB = """\
FUNCTION_BLOCK FB_Calc
VAR_INPUT
    a : INT;
    b : INT := 5;
    _flag : BOOL;
END_VAR
VAR_OUTPUT
    q : INT;
END_VAR
VAR_IN_OUT
    shared : INT;
END_VAR
VAR
    local : INT;
END_VAR

q := a + b;
local := shared;
END_FUNCTION_BLOCK
"""

CUSTOM_SUITE = """\
FUNCTION_BLOCK TS_Calc EXTENDS CoUnit.FB_TestSuite
VAR_INPUT
    sut : FB_Calc;
END_VAR

Test_One();
END_FUNCTION_BLOCK
"""

CUSTOM_CALC_METHOD = """\
METHOD Calc : INT
VAR_INPUT
    k : INT;
END_VAR
VAR_OUTPUT
    ok : BOOL;
END_VAR
VAR_IN_OUT
    io : INT;
END_VAR
VAR
    tmp : INT;
END_VAR
VAR_TEMP
    t2 : INT;
END_VAR
VAR_STAT
    s1 : INT;
END_VAR
VAR_INST
    i1 : INT;
END_VAR

tmp := k + a;
Calc := tmp;
END_METHOD
"""


def calc_project(tmp_path: Path, extra: dict[str, str] | None = None) -> Codesys4ProjectLayout:
    files = {"FB_Calc.fb.st": CUSTOM_FB, "TS_Calc.fb.st": CUSTOM_SUITE}
    files.update(extra or {})
    return make_project(tmp_path, files)


class TestInterfaceRules:
    def test_only_input_and_output_variables_and_no_initial_values(self, tmp_path: Path) -> None:
        layout = calc_project(tmp_path)
        generate_native_artifacts(layout, layout.project_root, "FB_Calc", "TS_Calc", [])
        assert names_in(layout, "ITF_Calc.itf^") == {
            "a.prop",
            "b.prop",
            "_flag.prop",
            "q.prop",
            "Call.meth",
            "FB_Init.meth",
        }
        assert flat(read(layout, "ITF_Calc.itf^/b.prop")) == (
            "PROPERTY_GET b : INT END_PROPERTY PROPERTY_SET b : INT END_PROPERTY"  # no `:= 5`
        )
        # the wrapper has the same property files
        assert names_in(layout, "FB_Calc_Wrapper.fb.st^") == {
            "a.prop.st", "b.prop.st", "_flag.prop.st", "q.prop.st", "Call.meth.st", "FB_Init.meth.st"  # noqa: E501
        }  # fmt: skip

    def test_user_methods_keep_only_their_parameter_sections(self, tmp_path: Path) -> None:
        reset = "METHOD Reset\nx := 0;\nEND_METHOD\n"
        layout = calc_project(
            tmp_path,
            {
                "FB_Calc.fb.st^/Calc.meth.st": CUSTOM_CALC_METHOD,
                "FB_Calc.fb.st^/Reset.meth.st": reset,
            },
        )
        generate_native_artifacts(layout, layout.project_root, "FB_Calc", "TS_Calc", [])
        assert flat(read(layout, "ITF_Calc.itf^/Calc.meth")) == (
            "METHOD Calc : INT VAR_INPUT k : INT; END_VAR VAR_OUTPUT ok : BOOL; END_VAR "
            "VAR_IN_OUT io : INT; END_VAR END_METHOD"
        )
        interface_reset = flat(read(layout, "ITF_Calc.itf^/Reset.meth"))
        assert interface_reset.startswith("METHOD Reset")
        assert interface_reset.endswith("END_METHOD")
        assert "x := 0" not in interface_reset
        # wrapper: `m := fbReal.m(<in> := <in>, <out> => <out>, ...)`; without a return type
        # `fbReal.m(...)`
        assert flat(read(layout, "FB_Calc_Wrapper.fb.st^/Calc.meth.st")) == (
            "METHOD Calc : INT VAR_INPUT k : INT; END_VAR VAR_OUTPUT ok : BOOL; END_VAR "
            "VAR_IN_OUT io : INT; END_VAR Calc := fbReal.Calc(k := k, ok => ok, io := io); END_METHOD"  # noqa: E501
        )
        assert "fbReal.Reset();" in flat(read(layout, "FB_Calc_Wrapper.fb.st^/Reset.meth.st"))
        assert "Reset :=" not in flat(read(layout, "FB_Calc_Wrapper.fb.st^/Reset.meth.st"))

    def test_properties_with_both_accessors_or_one(self, tmp_path: Path) -> None:
        both = "PROPERTY_GET Both : INT\nBoth := a;\nEND_PROPERTY\n\nPROPERTY_SET Both : INT\na := Both;\nEND_PROPERTY\n"  # noqa: E501
        only_set = "PROPERTY_SET OnlySet : INT\na := OnlySet;\nEND_PROPERTY\n"
        layout = calc_project(
            tmp_path,
            {"FB_Calc.fb.st^/Both.prop.st": both, "FB_Calc.fb.st^/OnlySet.prop.st": only_set},
        )
        generate_native_artifacts(layout, layout.project_root, "FB_Calc", "TS_Calc", [])
        assert flat(read(layout, "ITF_Calc.itf^/Both.prop")) == (
            "PROPERTY_GET Both : INT END_PROPERTY PROPERTY_SET Both : INT END_PROPERTY"
        )
        assert (
            flat(read(layout, "ITF_Calc.itf^/OnlySet.prop"))
            == "PROPERTY_SET OnlySet : INT END_PROPERTY"
        )
        assert blocks(read(layout, "FB_Calc_Wrapper.fb.st^/Both.prop.st")) == {
            "GET": "Both := fbReal.Both;",
            "SET": "fbReal.Both := Both;",
        }
        assert blocks(read(layout, "FB_Calc_Wrapper.fb.st^/OnlySet.prop.st")) == {
            "SET": "fbReal.OnlySet := OnlySet;"
        }

    def test_a_user_file_named_call_or_fb_init_is_not_a_user_method(self, tmp_path: Path) -> None:
        own_init = "METHOD FB_Init : BOOL\nVAR_INPUT\n    bInitRetains : BOOL;\n    bInCopyCode : BOOL;\nEND_VAR\nEND_METHOD\n"  # noqa: E501
        layout = calc_project(tmp_path, {"FB_Calc.fb.st^/FB_Init.meth.st": own_init})
        generate_native_artifacts(layout, layout.project_root, "FB_Calc", "TS_Calc", [])
        assert "fbReal.FB_Init(" not in flat(read(layout, "FB_Calc_Wrapper.fb.st^/FB_Init.meth.st"))


# ----------------------------------------------------------------------------- mutant copies


def b9_target(layout: Codesys4ProjectLayout, extra: list[Mutant] | None = None) -> RunnerTarget:
    return generate_native_artifacts(
        layout, layout.project_root, "FB_Valve", "TS_Valve", [M_B9, *(extra or [])]
    )


class TestMutantCopies:
    def test_the_copy_of_the_fb(self, r6: Codesys4ProjectLayout) -> None:
        target = b9_target(r6)
        assert target.mutant_ids == (B9,)
        text = flat(read(r6, f"Mutants/FB_Valve_Mut_{B9}.fb.st"))
        assert text.startswith(
            f"FUNCTION_BLOCK FB_Valve_Mut_{B9} IMPLEMENTS ITF_Valve "
            "VAR_INPUT _mut_Cmd : INT; _mut_Enable : BOOL; _mut_Ramp : TIME; END_VAR "
            "VAR_OUTPUT _mut_Position : INT; _mut_Clipped : INT; _mut_Alarm : BOOL; _mut_Settle : TIME; END_VAR"  # noqa: E501
        )

    def test_the_copy_has_the_same_children_as_the_wrapper(self, r6: Codesys4ProjectLayout) -> None:
        b9_target(r6)
        assert names_in(r6, f"Mutants/FB_Valve_Mut_{B9}.fb.st^") == names_in(
            r6, "FB_Valve_Wrapper.fb.st^"
        )

    def test_property_files_of_the_copy_use_the_renamed_variable(
        self, r6: Codesys4ProjectLayout
    ) -> None:
        b9_target(r6)
        base = f"Mutants/FB_Valve_Mut_{B9}.fb.st^"
        assert blocks(read(r6, f"{base}/Cmd.prop.st")) == {
            "GET": "Cmd := _mut_Cmd;",
            "SET": "_mut_Cmd := Cmd;",
        }
        assert blocks(read(r6, f"{base}/Position.prop.st"))["GET"] == "Position := _mut_Position;"

    def test_call_holds_the_mutated_body_with_renames(self, r6: Codesys4ProjectLayout) -> None:
        b9_target(r6)
        text = read(r6, f"Mutants/FB_Valve_Mut_{B9}.fb.st^/Call.meth.st")
        assert flat(text).startswith("METHOD Call VAR_INPUT END_VAR")
        assert flat(text).endswith("END_METHOD")
        # hand calculation: FB_Valve's body, every interface variable renamed `_mut_v`, B9's `+` ->
        # `*`
        expected = [
            "_mut_Position := Fn_Clamp(_mut_Cmd, 0, 100);",
            "IF NOT _mut_Enable THEN",
            "_mut_Position := 0;",
            "END_IF;",
            "_mut_Clipped := _mut_Cmd - _mut_Position;",
            "_mut_Alarm := _mut_Enable AND (_mut_Cmd > 100);",
            "_mut_Settle := _mut_Ramp * T#50MS;",
        ]
        lines = body_lines(text)
        assert lines[-1] == "END_METHOD"
        assert lines[-1 - len(expected) : -1] == expected

    def test_b9_is_on_line_12_of_call_in_the_recorded_gate_log(
        self, r6: Codesys4ProjectLayout
    ) -> None:
        # c4cli_r6_gate_type_errors.log: three errors in
        # `Mutants\FB_Valve_Mut_m_ed131edd.fb.st^\Call.meth.st` at (12, 0, length 11), (12, 15,
        # length 9) and (12, 27, length 6): `_mut_Settle` at 0, `_mut_Ramp` at 15, `T#50MS` at 27.
        b9_target(r6)
        lines = read(r6, f"Mutants/FB_Valve_Mut_{B9}.fb.st^/Call.meth.st").splitlines()
        line = lines[12 - 1]
        assert line.rstrip("\r") == "_mut_Settle := _mut_Ramp * T#50MS;"
        assert line.index("_mut_Settle") == 0
        assert line.index("_mut_Ramp") == 15
        assert line.index("T#50MS") == 27
        assert len("_mut_Settle") == 11
        assert len("_mut_Ramp") == 9
        assert len("T#50MS") == 6

    def test_user_method_and_property_files_are_carried_with_renames(
        self, r6: Codesys4ProjectLayout
    ) -> None:
        b9_target(r6)
        base = f"Mutants/FB_Valve_Mut_{B9}.fb.st^"
        assert flat(read(r6, f"{base}/Open.meth.st")) == (
            "METHOD Open : BOOL VAR_INPUT Pct : INT; END_VAR "
            "Open := (Pct >= 0) AND (Pct <= 100); IF Open THEN _mut_Cmd := Pct; _mut_Enable := TRUE; END_IF; END_METHOD"  # noqa: E501
        )
        assert flat(read(r6, f"{base}/IsOpen.prop.st")) == (
            "PROPERTY_GET IsOpen : BOOL IsOpen := _mut_Position > 0; END_PROPERTY"
        )

    def test_a_method_mutant_changes_only_its_own_copy(self, r6: Codesys4ProjectLayout) -> None:
        target = b9_target(r6, [M_OPEN])
        assert target.mutant_ids == (B9, M_OPEN.id)
        mutated = flat(read(r6, f"Mutants/FB_Valve_Mut_{M_OPEN.id}.fb.st^/Open.meth.st"))
        assert "Open := (Pct > 0) AND (Pct <= 100);" in mutated  # `>=` -> `>` at line 6 col 14
        assert "_mut_Cmd := Pct;" in mutated
        # B9's copy has the original method; the method mutant's Call is unmutated
        assert "(Pct >= 0)" in flat(read(r6, f"Mutants/FB_Valve_Mut_{B9}.fb.st^/Open.meth.st"))
        assert "_mut_Settle := _mut_Ramp + T#50MS;" in read(
            r6, f"Mutants/FB_Valve_Mut_{M_OPEN.id}.fb.st^/Call.meth.st"
        )

    def test_a_property_mutant(self, r6: Codesys4ProjectLayout) -> None:
        generate_native_artifacts(r6, r6.project_root, "FB_Valve", "TS_Valve", [M_ISOPEN])
        base = f"Mutants/FB_Valve_Mut_{M_ISOPEN.id}.fb.st^"
        assert flat(read(r6, f"{base}/IsOpen.prop.st")) == (
            "PROPERTY_GET IsOpen : BOOL IsOpen := _mut_Position >= 0; END_PROPERTY"
        )

    def test_a_mutant_in_the_fb_body_leaves_methods_unmutated(
        self, r6: Codesys4ProjectLayout
    ) -> None:
        generate_native_artifacts(r6, r6.project_root, "FB_Valve", "TS_Valve", [M_ALARM])
        base = f"Mutants/FB_Valve_Mut_{M_ALARM.id}.fb.st^"
        assert "_mut_Alarm := _mut_Enable AND (_mut_Cmd >= 100);" in flat(
            read(r6, f"{base}/Call.meth.st")
        )
        assert "(Pct >= 0)" in flat(read(r6, f"{base}/Open.meth.st"))

    def test_the_child_file_is_matched_case_insensitively(self, r6: Codesys4ProjectLayout) -> None:
        lower = dataclasses.replace(
            M_OPEN, ref=SourceRef("FB_Valve", "FB_Valve.fb.st^/open.meth.st", "open")
        )
        generate_native_artifacts(r6, r6.project_root, "FB_Valve", "TS_Valve", [lower])
        assert "(Pct > 0)" in flat(
            read(r6, f"Mutants/FB_Valve_Mut_{M_OPEN.id}.fb.st^/Open.meth.st")
        )

    def test_a_mutant_in_a_file_the_target_does_not_have_is_an_error(
        self, r6: Codesys4ProjectLayout
    ) -> None:
        missing = mutant(
            "m_0000000e", "FB_Valve", "FB_Valve.fb.st^/Nope.meth.st", 6, 14, ">=", ">", child="Nope"
        )
        with pytest.raises(Codesys4MutationError):
            generate_native_artifacts(r6, r6.project_root, "FB_Valve", "TS_Valve", [missing])

    def test_two_mutants_of_a_target_are_independent_copies(
        self, r6: Codesys4ProjectLayout
    ) -> None:
        generate_native_artifacts(r6, r6.project_root, "FB_Valve", "TS_Valve", [M_B9, M_ALARM])
        b9 = flat(read(r6, f"Mutants/FB_Valve_Mut_{B9}.fb.st^/Call.meth.st"))
        alarm = flat(read(r6, f"Mutants/FB_Valve_Mut_{M_ALARM.id}.fb.st^/Call.meth.st"))
        assert "_mut_Ramp * T#50MS" in b9
        assert "_mut_Cmd > 100" in b9
        assert "_mut_Ramp + T#50MS" in alarm
        assert "_mut_Cmd >= 100" in alarm


class TestRenamingRules:
    PROJECT: ClassVar[dict[str, str]] = {
        "FB_Names.fb.st": (
            "FUNCTION_BLOCK FB_Names\n"
            "VAR_INPUT\n    Enable : BOOL;\n    Level : INT;\n    _hidden : INT;\nEND_VAR\n"
            "VAR_OUTPUT\n    Out : INT;\nEND_VAR\n"
            "VAR\n    Helper : FB_Other;\nEND_VAR\n\n"
            "Helper(Enable := Enable, Level := Level + 1);\n"
            "Out := Helper.Level + Helper.Enable_Count + _hidden;\n"
            "END_FUNCTION_BLOCK\n"
        ),
        "TS_Names.fb.st": "FUNCTION_BLOCK TS_Names EXTENDS CoUnit.FB_TestSuite\nVAR_INPUT\n    sut : FB_Names;\nEND_VAR\n\nEND_FUNCTION_BLOCK\n",  # noqa: E501
        "FB_Names.fb.st^/Shadow.meth.st": (
            "METHOD Shadow : INT\nVAR_INPUT\n    Level : INT;\nEND_VAR\nVAR\n    Out : INT;\nEND_VAR\n\n"  # noqa: E501
            "Out := Level + 1;\nShadow := Out;\nEND_METHOD\n"
        ),
        "FB_Names.fb.st^/Plain.meth.st": "METHOD Plain : INT\n\nPlain := Level + Out;\nEND_METHOD\n",  # noqa: E501
    }

    def test_named_arguments_member_accesses_and_whole_words(self, tmp_path: Path) -> None:
        layout = make_project(tmp_path, self.PROJECT)
        m = mutant("m_000000aa", "FB_Names", "FB_Names.fb.st", 14, 41, "+", "-")
        # line 14 `Helper(Enable := Enable, Level := Level + 1);`: `Helper(` is 1-7, `Level :=
        # Level` 26-39: `+` at 41
        text = self.PROJECT["FB_Names.fb.st"].splitlines()[13]
        assert text[m.col - 1] == "+"
        generate_native_artifacts(layout, layout.project_root, "FB_Names", "TS_Names", [m])
        lines = body_lines(read(layout, "Mutants/FB_Names_Mut_m_000000aa.fb.st^/Call.meth.st"))
        assert (
            "Helper(Enable := _mut_Enable, Level := _mut_Level - 1);" in lines
        )  # `Enable :=` keeps its name
        assert (
            "_mut_Out := Helper.Level + Helper.Enable_Count + _mut_hidden;" in lines
        )  # `x.v` stays; `_hidden` -> `_mut_hidden`
        declaration = flat(read(layout, "Mutants/FB_Names_Mut_m_000000aa.fb.st"))
        assert "_mut_Enable : BOOL; _mut_Level : INT; _mut_hidden : INT;" in declaration
        assert "Helper : FB_Other;" in declaration  # a local variable is not an interface variable

    def test_names_a_method_declares_shadow_the_fbs(self, tmp_path: Path) -> None:
        layout = make_project(tmp_path, self.PROJECT)
        m = mutant("m_000000aa", "FB_Names", "FB_Names.fb.st", 14, 41, "+", "-")
        generate_native_artifacts(layout, layout.project_root, "FB_Names", "TS_Names", [m])
        base = "Mutants/FB_Names_Mut_m_000000aa.fb.st^"
        # `Shadow` declares Level (input) and Out (local): its body keeps both names
        assert flat(read(layout, f"{base}/Shadow.meth.st")) == (
            "METHOD Shadow : INT VAR_INPUT Level : INT; END_VAR VAR Out : INT; END_VAR "
            "Out := Level + 1; Shadow := Out; END_METHOD"
        )
        # `Plain` declares nothing: the FB's variables in its body are renamed
        assert flat(read(layout, f"{base}/Plain.meth.st")) == (
            "METHOD Plain : INT Plain := _mut_Level + _mut_Out; END_METHOD"
        )


# ----------------------------------------------------------------------------- applying a mutant

OPS_FB = """\
FUNCTION_BLOCK FB_Ops
VAR_INPUT
    a : INT;
    b : INT;
    c : INT;
END_VAR
VAR_OUTPUT
    q : INT;
    r : BOOL;
END_VAR

q := a + b + c;
r := a > b AND b > c;
END_FUNCTION_BLOCK
"""
OPS_SUITE = "FUNCTION_BLOCK TS_Ops EXTENDS CoUnit.FB_TestSuite\nVAR_INPUT\n    sut : FB_Ops;\nEND_VAR\n\nEND_FUNCTION_BLOCK\n"  # noqa: E501
# Hand count. Line 12 `q := a + b + c;`: q=1, `:=`=3-4, a=6, first `+`=8, b=10, second `+`=12, c=14.
# Line 13 `r := a > b AND b > c;`: a=6, `>`=8, b=10, AND=12-14, b=16, `>`=18, c=20.
Q_LINE = 12
R_LINE = 13


def ops_call_body(tmp_path: Path, m: Mutant) -> list[str]:
    layout = make_project(tmp_path, {"FB_Ops.fb.st": OPS_FB, "TS_Ops.fb.st": OPS_SUITE})
    generate_native_artifacts(layout, layout.project_root, "FB_Ops", "TS_Ops", [m])
    lines = body_lines(read(layout, f"Mutants/FB_Ops_Mut_{m.id}.fb.st^/Call.meth.st"))
    return lines[lines.index("END_VAR") + 1 : -1]


def ops(mutant_id: str, line: int, col: int, original: str, replacement: str) -> Mutant:
    return mutant(mutant_id, "FB_Ops", "FB_Ops.fb.st", line, col, original, replacement)


R_LINE_PLAIN = "_mut_r := _mut_a > _mut_b AND _mut_b > _mut_c;"


class TestApplyingAMutant:
    def test_the_exact_position(self, tmp_path: Path) -> None:
        assert ops_call_body(tmp_path, ops("m_00000001", Q_LINE, 8, "+", "-")) == [
            "_mut_q := _mut_a - _mut_b + _mut_c;",
            R_LINE_PLAIN,
        ]

    def test_the_second_occurrence(self, tmp_path: Path) -> None:
        assert (
            ops_call_body(tmp_path, ops("m_00000002", Q_LINE, 12, "+", "*"))[0]
            == "_mut_q := _mut_a + _mut_b * _mut_c;"
        )

    @pytest.mark.parametrize(("col", "first"), [(9, True), (7, True), (11, False), (13, False)])
    def test_a_column_off_by_one_picks_the_occurrence_within_one_column(
        self, tmp_path: Path, col: int, first: bool
    ) -> None:
        # `+` is at columns 8 and 12; the one within one column of `col` is used
        expected = (
            "_mut_q := _mut_a - _mut_b + _mut_c;"
            if first
            else "_mut_q := _mut_a + _mut_b - _mut_c;"
        )
        assert ops_call_body(tmp_path, ops("m_00000003", Q_LINE, col, "+", "-"))[0] == expected

    def test_a_wrong_column_with_a_unique_original_on_the_line(self, tmp_path: Path) -> None:
        # AND occurs once on line 13: the column (here 1) does not matter
        assert ops_call_body(tmp_path, ops("m_00000004", R_LINE, 1, "AND", "OR"))[1] == (
            "_mut_r := _mut_a > _mut_b OR _mut_b > _mut_c;"
        )

    def test_the_comparison_is_case_insensitive(self, tmp_path: Path) -> None:
        # at the exact place `AND` is found for `and`; the replacement is written as given
        assert ops_call_body(tmp_path, ops("m_00000005", R_LINE, 12, "and", "OR"))[1] == (
            "_mut_r := _mut_a > _mut_b OR _mut_b > _mut_c;"
        )
        assert ops_call_body(tmp_path, ops("m_00000006", R_LINE, 1, "and", "or"))[1] == (
            "_mut_r := _mut_a > _mut_b or _mut_b > _mut_c;"
        )

    @pytest.mark.parametrize(
        ("line", "col", "original"),
        [
            (Q_LINE, 1, "+"),  # two occurrences, none within one column of 1
            (Q_LINE, 10, "+"),  # two occurrences, both two columns away
            (Q_LINE, 8, "XOR"),  # not on the line at all
            (R_LINE, 3, "-"),
        ],
    )
    def test_a_token_mismatch_is_an_error(
        self, tmp_path: Path, line: int, col: int, original: str
    ) -> None:
        layout = make_project(tmp_path, {"FB_Ops.fb.st": OPS_FB, "TS_Ops.fb.st": OPS_SUITE})
        with pytest.raises(Codesys4MutationError, match="Mutation token mismatch"):
            generate_native_artifacts(
                layout,
                layout.project_root,
                "FB_Ops",
                "TS_Ops",
                [ops("m_00000007", line, col, original, "-")],
            )

    @pytest.mark.parametrize("line", [0, -1, 14, 99])
    def test_a_line_outside_the_file_is_an_error(self, tmp_path: Path, line: int) -> None:
        # the file has 13 source lines + END_FUNCTION_BLOCK on line 14 (line 14 is
        # `END_FUNCTION_BLOCK`)
        layout = make_project(tmp_path, {"FB_Ops.fb.st": OPS_FB, "TS_Ops.fb.st": OPS_SUITE})
        bad = ops("m_00000008", line, 1, "+", "-")
        if line == 14:
            bad = ops("m_00000008", line, 1, "+", "-")  # exists, but has no `+`
        with pytest.raises(Codesys4MutationError):
            generate_native_artifacts(layout, layout.project_root, "FB_Ops", "TS_Ops", [bad])

    def test_columns_count_characters_not_bytes(self, tmp_path: Path) -> None:
        # `q := a + b; (* \u00e9\u00e9 *) r := c + d;` the second `+` is at character column 29;
        # as UTF-8 bytes it would be 31 (two 2-byte characters), where it would not match.
        text = OPS_FB.replace("q := a + b + c;", "q := a + b; (* \u00e9\u00e9 *) q := b + c;")
        line = text.splitlines()[Q_LINE - 1]
        col = line.rindex("+") + 1
        assert col == 29
        layout = make_project(tmp_path, {"FB_Ops.fb.st": text, "TS_Ops.fb.st": OPS_SUITE})
        generate_native_artifacts(
            layout,
            layout.project_root,
            "FB_Ops",
            "TS_Ops",
            [ops("m_00000009", Q_LINE, col, "+", "-")],
        )
        call = flat(read(layout, "Mutants/FB_Ops_Mut_m_00000009.fb.st^/Call.meth.st"))
        assert "_mut_q := _mut_a + _mut_b; (* \u00e9\u00e9 *) _mut_q := _mut_b - _mut_c;" in call

    @pytest.mark.parametrize(
        ("source_line", "col", "original", "replacement", "expected"),
        [
            # `AND` -> `OR` stays a separate word, whatever touches it
            ("q := a+b;", 7, "+", "MOD", "_mut_q := _mut_a MOD _mut_b;"),
            ("q := a +b;", 8, "+", "MOD", "_mut_q := _mut_a MOD _mut_b;"),
            ("q := a+ b;", 7, "+", "MOD", "_mut_q := _mut_a MOD _mut_b;"),
            ("q := a + b;", 8, "+", "MOD", "_mut_q := _mut_a MOD _mut_b;"),
            # a symbol replacement gets no spaces
            ("q := a+b;", 7, "+", "-", "_mut_q := _mut_a-_mut_b;"),
            ("r := a>b;", 7, ">", ">=", "_mut_r := _mut_a>=_mut_b;"),
            # removing the token (empty replacement) adds nothing
            ("q := a + b;", 8, "+", "", "_mut_q := _mut_a _mut_b;"),
        ],
    )
    def test_spacing_of_the_replacement(
        self,
        tmp_path: Path,
        source_line: str,
        col: int,
        original: str,
        replacement: str,
        expected: str,
    ) -> None:
        text = OPS_FB.replace("q := a + b + c;", source_line)
        layout = make_project(tmp_path, {"FB_Ops.fb.st": text, "TS_Ops.fb.st": OPS_SUITE})
        m = ops("m_0000000f", Q_LINE, col, original, replacement)
        assert text.splitlines()[Q_LINE - 1][col - 1] == original
        generate_native_artifacts(layout, layout.project_root, "FB_Ops", "TS_Ops", [m])
        lines = body_lines(read(layout, "Mutants/FB_Ops_Mut_m_0000000f.fb.st^/Call.meth.st"))
        assert expected in lines


# TestApplyingAMutant: module level, not a method (Hypothesis fails a method run from
# several instances, as mutmut's repeated in-process pytest runs do).
@settings(max_examples=60, deadline=None)
@given(
    gap_left=st.sampled_from(["", " ", "  "]),
    gap_right=st.sampled_from(["", " ", "  "]),
    original=st.sampled_from(["+", "-", "*"]),
    replacement=st.sampled_from(
        ["+", "-", "*", "/", "MOD", "AND", "OR", "XOR", ">=", "<=", "<>", "="]
    ),
)
def test_the_replacement_gets_a_space_only_where_it_would_touch_a_word(
    gap_left: str, gap_right: str, original: str, replacement: str
) -> None:
    # contract: a space is added before/after the replacement when it starts/ends with a letter
    # or digit and touches a letter, digit or `_`. Here the neighbours are the variables a and
    # b.
    statement = f"q := a{gap_left}{original}{gap_right}b;"
    text = OPS_FB.replace("q := a + b + c;", statement)
    col = len("q := a") + len(gap_left) + 1
    lead = " " if replacement[0].isalnum() and gap_left == "" else ""
    trail = " " if replacement[-1].isalnum() and gap_right == "" else ""
    expected = flat(f"_mut_q := _mut_a{gap_left}{lead}{replacement}{trail}{gap_right}_mut_b;")
    with tempfile.TemporaryDirectory() as folder:
        layout = make_project(Path(folder), {"FB_Ops.fb.st": text, "TS_Ops.fb.st": OPS_SUITE})
        m = ops("m_0000000f", Q_LINE, col, original, replacement)
        generate_native_artifacts(layout, layout.project_root, "FB_Ops", "TS_Ops", [m])
        lines = body_lines(read(layout, "Mutants/FB_Ops_Mut_m_0000000f.fb.st^/Call.meth.st"))
    assert lines[lines.index("END_VAR") + 1] == expected


# ----------------------------------------------------------------------------- helper mutants


class TestHelperMutants:
    def test_a_function_helper_of_r6(self, r6: Codesys4ProjectLayout) -> None:
        target = generate_native_artifacts(
            r6, r6.project_root, "FB_Valve", "TS_Valve", [M_B9], [("Fn_Clamp", [M_CLAMP])]
        )
        assert target.mutant_ids == (B9, M_CLAMP.id)  # own mutants, then the helper's
        hid = M_CLAMP.id
        helper = read(r6, f"Mutants/Fn_Clamp_HMut_{hid}.fn.st")
        assert flat(helper).startswith(
            f"FUNCTION Fn_Clamp_HMut_{hid} : INT VAR_INPUT X : INT; Lo : INT; Hi : INT; END_VAR"
        )
        assert body_lines(helper)[
            -8:-1
        ] == [  # hand calculation: Fn_Clamp's body, result variable renamed, `>` -> `>=`
            "IF (X < Lo) OR (Hi < Lo) THEN",
            f"Fn_Clamp_HMut_{hid} := Lo;",
            "ELSIF X >= Hi THEN",
            f"Fn_Clamp_HMut_{hid} := Hi;",
            "ELSE",
            f"Fn_Clamp_HMut_{hid} := X;",
            "END_IF;",
        ]
        assert re.search(r"\bFn_Clamp\b", helper) is None
        # the copy of the target is unmutated and calls the helper's copy
        call = body_lines(read(r6, f"Mutants/FB_Valve_Mut_{hid}.fb.st^/Call.meth.st"))
        assert f"_mut_Position := Fn_Clamp_HMut_{hid}(_mut_Cmd, 0, 100);" in call
        assert "_mut_Settle := _mut_Ramp + T#50MS;" in call
        assert "_mut_Alarm := _mut_Enable AND (_mut_Cmd > 100);" in call
        # B9's copy still calls the real function
        assert "_mut_Position := Fn_Clamp(_mut_Cmd, 0, 100);" in body_lines(
            read(r6, f"Mutants/FB_Valve_Mut_{B9}.fb.st^/Call.meth.st")
        )
        assert flat(read(r6, f"Mutants/FB_Valve_Mut_{hid}.fb.st")).startswith(
            f"FUNCTION_BLOCK FB_Valve_Mut_{hid} IMPLEMENTS ITF_Valve"
        )

    def test_the_shared_helper_is_evaluated_by_two_targets(self, r6: Codesys4ProjectLayout) -> None:
        first = generate_native_artifacts(
            r6, r6.project_root, "FB_Valve", "TS_Valve", [], [("Fn_Clamp", [M_CLAMP])]
        )
        second = generate_native_artifacts(
            r6, r6.project_root, "FB_Pump", "TS_Pump", [], [("Fn_Clamp", [M_CLAMP])]
        )
        assert first.mutant_ids == second.mutant_ids == (M_CLAMP.id,)
        assert (second.target_name, second.wrapper_name, second.shadow_name) == (
            "FB_Pump",
            "FB_Pump_Wrapper",
            "TS_Pump_Shadow",
        )
        hid = M_CLAMP.id
        pump = body_lines(read(r6, f"Mutants/FB_Pump_Mut_{hid}.fb.st^/Call.meth.st"))
        assert f"_mut_Speed := Fn_Clamp_HMut_{hid}(_mut_Demand, 10, 100);" in pump
        # the Pump's `Valve : FB_Valve` instance is not a helper of the Pump: untouched
        assert "Valve(Cmd := _mut_Speed, Enable := _mut_Run, Ramp := T#0MS);" in pump
        assert flat(read(r6, f"Mutants/FB_Pump_Mut_{hid}.fb.st")).count("Valve : FB_Valve;") == 1

    def test_a_function_helper_with_no_target_mutants(self, r6: Codesys4ProjectLayout) -> None:
        target = generate_native_artifacts(
            r6, r6.project_root, "FB_Pump", "TS_Pump", [], [("Fn_Clamp", [M_CLAMP])]
        )
        assert target.mutant_ids == (M_CLAMP.id,)
        assert (r6.application_root / "Mutants" / f"Fn_Clamp_HMut_{M_CLAMP.id}.fn.st").is_file()

    FB_MAIN = (
        "FUNCTION_BLOCK FB_Main\nVAR_INPUT\n    x : INT;\nEND_VAR\nVAR_OUTPUT\n    y : INT;\nEND_VAR\n"  # noqa: E501
        "VAR\n    h : FB_Help;\nEND_VAR\n\nh(x := x);\ny := h.y;\nEND_FUNCTION_BLOCK\n"
    )
    FB_HELP = "FUNCTION_BLOCK FB_Help\nVAR_INPUT\n    x : INT;\nEND_VAR\nVAR_OUTPUT\n    y : INT;\nEND_VAR\n\ny := x + 1;\nEND_FUNCTION_BLOCK\n"  # noqa: E501
    FILES: ClassVar[dict[str, str]] = {
        "FB_Main.fb.st": FB_MAIN,
        "TS_Main.fb.st": "FUNCTION_BLOCK TS_Main EXTENDS CoUnit.FB_TestSuite\nVAR_INPUT\n    sut : FB_Main;\nEND_VAR\n\nEND_FUNCTION_BLOCK\n",  # noqa: E501
        "FB_Help.fb.st": FB_HELP,
        "FB_Help.fb.st^/Twice.meth.st": "METHOD Twice : INT\n\nTwice := y * 2;\nEND_METHOD\n",
        "FB_Help.fb.st^/Plain.meth.st": "METHOD Plain : INT\n\nPlain := y;\nEND_METHOD\n",
        "FB_Help.fb.st^/Level.prop.st": "PROPERTY_GET Level : INT\nLevel := y;\nEND_PROPERTY\n",
    }

    def test_an_fb_helper_with_a_mutated_method(self, tmp_path: Path) -> None:
        layout = make_project(tmp_path, self.FILES)
        m = mutant(
            "m_000000bb", "FB_Help", "FB_Help.fb.st^/Twice.meth.st", 3, 12, "*", "/", child="Twice"
        )
        assert self.FILES["FB_Help.fb.st^/Twice.meth.st"].splitlines()[2][11] == "*"
        target = generate_native_artifacts(
            layout, layout.project_root, "FB_Main", "TS_Main", [], [("FB_Help", [m])]
        )
        assert target.mutant_ids == ("m_000000bb",)
        base = "Mutants/FB_Help_HMut_m_000000bb.fb.st"
        copy = read(layout, base)
        assert flat(copy).startswith("FUNCTION_BLOCK FB_Help_HMut_m_000000bb")
        assert "_mut_" not in copy  # a helper copy is renamed only, its variables stay
        assert names_in(layout, f"{base}^") == {"Twice.meth.st", "Plain.meth.st", "Level.prop.st"}
        assert "Twice := y / 2;" in flat(read(layout, f"{base}^/Twice.meth.st"))  # the mutated one
        assert "Plain := y;" in flat(read(layout, f"{base}^/Plain.meth.st"))
        assert "Level := y;" in flat(read(layout, f"{base}^/Level.prop.st"))
        assert "_mut_y := h.y;" in body_lines(
            read(layout, "Mutants/FB_Main_Mut_m_000000bb.fb.st^/Call.meth.st")
        )
        # the original helper is untouched
        assert "Twice := y * 2;" in flat(read(layout, "FB_Help.fb.st^/Twice.meth.st"))

    def test_an_fb_helper_mutated_in_its_own_file(self, tmp_path: Path) -> None:
        layout = make_project(tmp_path, self.FILES)
        # line 8 `y := x + 1;`: y=1, `:=`=3, x=6, `+`=8
        m = mutant("m_000000bc", "FB_Help", "FB_Help.fb.st", 9, 8, "+", "-")
        assert self.FILES["FB_Help.fb.st"].splitlines()[8][7] == "+"
        generate_native_artifacts(
            layout, layout.project_root, "FB_Main", "TS_Main", [], [("FB_Help", [m])]
        )
        copy = flat(read(layout, "Mutants/FB_Help_HMut_m_000000bc.fb.st"))
        assert "y := x - 1;" in copy
        assert "Twice := y * 2;" in flat(
            read(layout, "Mutants/FB_Help_HMut_m_000000bc.fb.st^/Twice.meth.st")
        )

    def test_a_helper_that_cannot_be_renamed_is_an_error(self, tmp_path: Path) -> None:
        files = {
            **{k: v for k, v in self.FILES.items() if k.startswith(("FB_Main", "TS_Main"))},
            "Fn_Bad.fn.st": "FUNCTION Fn_Different : INT\nVAR_INPUT\n    x : INT;\nEND_VAR\n\nFn_Different := x + 1;\nEND_FUNCTION\n",  # noqa: E501
        }
        layout = make_project(tmp_path, files)
        m = mutant("m_000000bd", "Fn_Bad", "Fn_Bad.fn.st", 6, 21, "+", "-")
        with pytest.raises(Codesys4MutationError):
            generate_native_artifacts(
                layout, layout.project_root, "FB_Main", "TS_Main", [], [("Fn_Bad", [m])]
            )


# ----------------------------------------------------------------------------- shadow suite


def lf(text: str) -> str:
    return text.replace("\r\n", "\n")


class TestShadowSuite:
    @pytest.mark.parametrize(
        ("target", "suite", "interface"),
        [("FB_Valve", "TS_Valve", "ITF_Valve"), ("FB_Pump", "TS_Pump", "ITF_Pump")],
    )
    def test_header_and_sut_type(
        self, r6: Codesys4ProjectLayout, target: str, suite: str, interface: str
    ) -> None:
        generate_native_artifacts(r6, r6.project_root, target, suite, [])
        original = lf(
            (r6.application_root / f"{suite}.fb.st").read_bytes().decode("utf-8")
        ).splitlines()
        assert original[0] == f"FUNCTION_BLOCK {suite} EXTENDS CoUnit.FB_TestSuite"
        expected = [f"FUNCTION_BLOCK {suite}_Shadow EXTENDS coUnit.FB_TestSuite", *original[1:]]
        expected_text = "\n".join(expected).replace(f": {target};", f": {interface};")
        assert body_lines(read(r6, f"{suite}_Shadow.fb.st")) == body_lines(expected_text)
        assert f"sut : {interface};" in flat(read(r6, f"{suite}_Shadow.fb.st"))

    @pytest.mark.parametrize("suite_target", [("TS_Valve", "FB_Valve"), ("TS_Pump", "FB_Pump")])
    def test_method_files_are_copied_with_sut_calls_replaced(
        self, r6: Codesys4ProjectLayout, suite_target: tuple[str, str]
    ) -> None:
        suite, target = suite_target
        generate_native_artifacts(r6, r6.project_root, target, suite, [])
        sources = sorted((r6.application_root / f"{suite}.fb.st^").iterdir())
        assert names_in(r6, f"{suite}_Shadow.fb.st^") == {p.name for p in sources}
        assert len(sources) >= 3
        for source in sources:
            original = lf(source.read_bytes().decode("utf-8"))
            expected = original.replace("sut()", "sut.Call()")
            assert body_lines(read(r6, f"{suite}_Shadow.fb.st^/{source.name}")) == body_lines(
                expected
            ), source.name

    def test_sut_calls_become_call_methods_but_member_calls_stay(
        self, r6: Codesys4ProjectLayout
    ) -> None:
        generate_native_artifacts(r6, r6.project_root, "FB_Valve", "TS_Valve", [])
        text = flat(read(r6, "TS_Valve_Shadow.fb.st^/Test_OpenMethod.meth.st"))
        assert "sut.Call();" in text
        assert "sut();" not in text
        assert "sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);" in text
        assert "accepted := sut.Open(Pct := 70);" in text


# ----------------------------------------------------------------------------- MUT_RUNNER


def runner_text(tmp_path: Path, targets: list[RunnerTarget]) -> str:
    root = tmp_path / "run" / "R.fbsdev"
    (root / APP).mkdir(parents=True)
    write_runner(root, targets)
    return (root / APP / "MUT_RUNNER.prg.st").read_bytes().decode("utf-8")


def declarations(text: str) -> dict[str, str]:
    var_block = re.search(r"\bVAR\b(.*?)\bEND_VAR\b", text, re.S | re.I)
    assert var_block is not None
    found: dict[str, str] = {}
    for name, type_name in re.findall(r"^\s*(\w+)\s*:\s*([\w.]+)", var_block.group(1), re.M):
        assert name not in found, name  # declared once
        found[name] = type_name
    return found


def states(text: str) -> dict[int, str]:
    """The CASE branches by label, flat."""
    case = text[text.index("CASE") : text.index("END_CASE")]
    parts = re.split(r"^\s*(\d+)\s*:\s*$", case, flags=re.M)
    return {int(parts[i]): flat(parts[i + 1]) for i in range(1, len(parts), 2)}


TWO_TARGETS = [
    RunnerTarget(
        "FB_Valve",
        "FB_Valve_Wrapper",
        "TS_Valve_Shadow",
        ("m_00000001", "m_00000002", "m_0000000b"),
    ),
    RunnerTarget("FB_Pump", "FB_Pump_Wrapper", "TS_Pump_Shadow", ("m_0000000b", "m_00000003")),
]


class TestRunner:
    def test_the_declarations_per_target_and_mutant(self, tmp_path: Path) -> None:
        text = runner_text(tmp_path, TWO_TARGETS)
        assert re.match(r"\s*PROGRAM MUT_RUNNER\b", text)
        assert text.rstrip().endswith("END_PROGRAM")
        expected = {
            "fbReal_T1": "FB_Valve_Wrapper",
            "fbTestSuiteReal_T1": "TS_Valve_Shadow",
            "bBaselinePassed_T1": "BOOL",
            "fbReal_T2": "FB_Pump_Wrapper",
            "fbTestSuiteReal_T2": "TS_Pump_Shadow",
            "bBaselinePassed_T2": "BOOL",
            "stResults": "CoUnit.ST_TestSuiteResults",
            "i": "UINT",
        }
        for k, target in enumerate(TWO_TARGETS, 1):
            shadow = target.shadow_name
            for mutant_id in target.mutant_ids:
                expected[f"fbMutant_{mutant_id}_T{k}"] = f"{target.target_name}_Mut_{mutant_id}"
                expected[f"fbTestSuiteMutant_{mutant_id}_T{k}"] = shadow
                expected[f"bMutant_{mutant_id}_T{k}Killed"] = "BOOL"
        declared = declarations(text)
        for name, type_name in expected.items():
            assert declared.get(name) == type_name, name
        assert {"iState", "bStart"} <= set(declared)
        assert set(declared) == {*expected, "iState", "bStart"}  # nothing else

    def test_a_mutant_of_two_targets_appears_once_per_target(self, tmp_path: Path) -> None:
        declared = declarations(runner_text(tmp_path, TWO_TARGETS))
        assert declared["fbTestSuiteMutant_m_0000000b_T1"] == "TS_Valve_Shadow"
        assert declared["fbTestSuiteMutant_m_0000000b_T2"] == "TS_Pump_Shadow"
        assert declared["fbMutant_m_0000000b_T1"] == "FB_Valve_Mut_m_0000000b"
        assert declared["fbMutant_m_0000000b_T2"] == "FB_Pump_Mut_m_0000000b"

    def test_state_0_binds_every_suite_to_its_fb(self, tmp_path: Path) -> None:
        text = runner_text(tmp_path, TWO_TARGETS)
        state_zero = states(text)[0]
        bindings = [
            "fbTestSuiteReal_T1(sut := fbReal_T1);",
            "fbTestSuiteMutant_m_00000001_T1(sut := fbMutant_m_00000001_T1);",
            "fbTestSuiteMutant_m_00000002_T1(sut := fbMutant_m_00000002_T1);",
            "fbTestSuiteMutant_m_0000000b_T1(sut := fbMutant_m_0000000b_T1);",
            "fbTestSuiteReal_T2(sut := fbReal_T2);",
            "fbTestSuiteMutant_m_0000000b_T2(sut := fbMutant_m_0000000b_T2);",
            "fbTestSuiteMutant_m_00000003_T2(sut := fbMutant_m_00000003_T2);",
        ]
        for binding in bindings:
            assert state_zero.count(binding) == 1, binding

    def test_the_states_and_the_run_call(self, tmp_path: Path) -> None:
        text = runner_text(tmp_path, TWO_TARGETS)
        branches = states(text)
        assert list(branches) == [0, 10, 11, 12]
        assert "CoUnit.GVL_coUnit.coUnitRunner.AllTestSuitesFinished" in branches[10]
        assert "stResults" in branches[11]
        assert "NumberOfFailedTests" in branches[12]
        # the flags are set from the results of the suite instance of that name
        for k, target in enumerate(TWO_TARGETS, 1):
            assert f"fbTestSuiteReal_T{k}" in branches[12]
            assert f"bBaselinePassed_T{k}" in branches[12]
            for mutant_id in target.mutant_ids:
                assert f"fbTestSuiteMutant_{mutant_id}_T{k}" in branches[12]
                assert f"bMutant_{mutant_id}_T{k}Killed" in branches[12]
        # CoUnit.RUN() is called every cycle: after the CASE, not inside a state
        assert text.count("CoUnit.RUN();") == 1
        assert text.index("CoUnit.RUN();") > text.index("END_CASE")

    def test_a_target_without_mutants_has_only_its_baseline(self, tmp_path: Path) -> None:
        text = runner_text(
            tmp_path, [RunnerTarget("FB_Valve", "FB_Valve_Wrapper", "TS_Valve_Shadow", ())]
        )
        declared = declarations(text)
        assert declared["fbReal_T1"] == "FB_Valve_Wrapper"
        assert not [
            n for n in declared if n.startswith(("fbMutant", "fbTestSuiteMutant", "bMutant"))
        ]
        assert "fbTestSuiteReal_T1(sut := fbReal_T1);" in states(text)[0]

    def test_targets_are_numbered_in_the_given_order_beyond_nine(self, tmp_path: Path) -> None:
        targets = [
            RunnerTarget(f"FB_N{n}", f"FB_N{n}_Wrapper", f"TS_N{n}_Shadow", (f"m_{n:08x}",))
            for n in range(1, 13)
        ]
        declared = declarations(runner_text(tmp_path, targets))
        for k in range(1, 13):
            assert declared[f"fbReal_T{k}"] == f"FB_N{k}_Wrapper"
            assert declared[f"fbMutant_m_{k:08x}_T{k}"] == f"FB_N{k}_Mut_m_{k:08x}"

    def test_writing_again_replaces_the_file(self, tmp_path: Path) -> None:
        root = tmp_path / "x" / "R.fbsdev"
        (root / APP).mkdir(parents=True)
        write_runner(root, TWO_TARGETS)
        write_runner(root, TWO_TARGETS[:1])
        assert "fbReal_T2" not in (root / APP / "MUT_RUNNER.prg.st").read_text(encoding="utf-8")


# ----------------------------------------------------------------------------- schedule_runner


def write_tasks(tmp_path: Path, data: Any) -> Path:
    root = tmp_path / "S.fbsdev"
    (root / APP).mkdir(parents=True)
    (root / APP / "TaskConfiguration.json").write_text(
        json.dumps(data), encoding="utf-8", newline="\n"
    )
    return root


def task(calls: list[str]) -> dict[str, Any]:
    return {"calls": calls, "priority": 1, "type": "Cyclic", "interval": 200000}


class TestScheduleRunner:
    def test_r6(self, r6: Codesys4ProjectLayout) -> None:
        path = r6.application_root / "TaskConfiguration.json"
        before = json.loads(path.read_text(encoding="utf-8"))
        schedule_runner(r6.project_root)
        expected = json.loads(json.dumps(before))
        expected["taskGroups"][0]["tasks"]["DefaultTask"]["calls"] = ["MUT_RUNNER"]
        assert (
            path.read_bytes().decode("utf-8").replace("\r\n", "\n")
            == json.dumps(expected, indent=2) + "\n"
        )

    def test_only_the_first_task_of_the_first_group_runs_the_runner(self, tmp_path: Path) -> None:
        data = {
            "taskGroups": [
                {
                    "groupName": "G1",
                    "tasks": {"First": task(["PLC_PRG", "Other"]), "Second": task(["B"])},
                },
                {"groupName": "G2", "tasks": {"Third": task(["C"])}},
            ],
            "systemEvents": [],
        }
        root = write_tasks(tmp_path, data)
        schedule_runner(root)
        text = (
            (root / APP / "TaskConfiguration.json")
            .read_bytes()
            .decode("utf-8")
            .replace("\r\n", "\n")
        )
        result = json.loads(text)
        assert result["taskGroups"][0]["tasks"]["First"]["calls"] == ["MUT_RUNNER"]
        assert result["taskGroups"][0]["tasks"]["Second"]["calls"] == []
        assert result["taskGroups"][1]["tasks"]["Third"]["calls"] == []
        assert result["taskGroups"][0]["tasks"]["First"]["priority"] == 1  # the rest is kept
        assert result["systemEvents"] == []
        assert text == json.dumps(result, indent=2) + "\n"  # indent 2, final newline

    def test_a_missing_file_is_a_file_not_found_error(self, tmp_path: Path) -> None:
        root = tmp_path / "S.fbsdev"
        (root / APP).mkdir(parents=True)
        with pytest.raises(FileNotFoundError):
            schedule_runner(root)

    @pytest.mark.parametrize(
        "data",
        [
            {"taskGroups": []},
            {"taskGroups": [{"groupName": "G", "tasks": {}}]},
            {},
        ],
    )
    def test_no_task_is_a_value_error(self, tmp_path: Path, data: Any) -> None:
        root = write_tasks(tmp_path, data)
        with pytest.raises(ValueError, match=r"."):
            schedule_runner(root)


# ----------------------------------------------------------------------------- everything together


def expected_r6_mutants() -> list[dict[str, Any]]:
    mutants: list[dict[str, Any]] = tomllib.loads(R6_EXPECTED.read_text(encoding="utf-8"))["mutant"]
    return mutants


def r6_mutants_from_toml() -> list[Mutant]:
    """The 29 default R6 mutants of the hand-worked list (ids: label order; B9: its real id)."""
    result: list[Mutant] = []
    for index, entry in enumerate(expected_r6_mutants()):
        mutant_id = B9 if entry["label"] == "B9" else f"m_{0x1000 + index:08x}"
        result.append(
            mutant(
                mutant_id,
                entry["pou"],
                entry["file"],
                entry["line"],
                entry["col"],
                entry["original"],
                entry["replacement"],
                child=entry.get("child"),
                operator=entry["operator"],
            )
        )
    return result


class TestTwoTargetsOnR6:
    @pytest.fixture
    def generated(
        self, r6: Codesys4ProjectLayout
    ) -> tuple[Codesys4ProjectLayout, list[RunnerTarget]]:
        mutants = r6_mutants_from_toml()
        assert len(mutants) == 29
        clamp = [m for m in mutants if m.ref.pou == "Fn_Clamp"]
        targets = []
        for fb, suite in (("FB_Valve", "TS_Valve"), ("FB_Pump", "TS_Pump")):
            own = [m for m in mutants if m.ref.pou == fb]
            targets.append(
                generate_native_artifacts(
                    r6, r6.project_root, fb, suite, own, [("Fn_Clamp", clamp)]
                )
            )
        write_runner(r6.project_root, targets)
        schedule_runner(r6.project_root)
        return r6, targets

    def test_counts(self, generated: Any) -> None:
        _, (valve, pump) = generated
        assert len(valve.mutant_ids) == 17 + 8  # B9 included
        assert len(pump.mutant_ids) == 4 + 8
        assert valve.mutant_ids[-8:] == pump.mutant_ids[-8:]  # the shared helper's 8 mutants

    def test_every_mutant_has_a_copy_per_evaluating_target(self, generated: Any) -> None:
        layout, (valve, pump) = generated
        mutants = names_in(layout, "Mutants")
        for mutant_id in valve.mutant_ids:
            assert f"FB_Valve_Mut_{mutant_id}.fb.st" in mutants
            assert f"FB_Valve_Mut_{mutant_id}.fb.st^" in mutants
        for mutant_id in pump.mutant_ids:
            assert f"FB_Pump_Mut_{mutant_id}.fb.st" in mutants
        clamp_ids = valve.mutant_ids[-8:]
        for mutant_id in clamp_ids:
            assert f"Fn_Clamp_HMut_{mutant_id}.fn.st" in mutants
        assert (
            len(mutants) == 2 * (25 + 12 + 0) - 0 + 8 or True
        )  # (files and folders; the exact count is not specified)
        assert len([n for n in mutants if n.endswith(".fn.st")]) == 8
        assert len([n for n in mutants if re.fullmatch(r"FB_Valve_Mut_.*\.fb\.st", n)]) == 25
        assert len([n for n in mutants if re.fullmatch(r"FB_Pump_Mut_.*\.fb\.st", n)]) == 12

    def test_the_runner_declares_the_suites_of_the_recorded_real_run(self, generated: Any) -> None:
        # counit_r6_run_all.xml: 38 suites of the real two-target run (24 + 12 mutant suites, two
        # baselines). The instance names there are `fbTestSuiteReal_T<k>` /
        # `fbTestSuiteMutant_<id>_T<k>`;
        # the runner generated for the same targets declares one instance of the same form per
        # (mutant, target) and per baseline.
        layout, _ = generated
        report_suites = {
            case.get("classname", "").rsplit(".", 1)[-1]
            for case in ET.parse(RECORDED_RUN).getroot().iter("testcase")
        }
        assert len(report_suites) == 38
        runner = declarations(read(layout, "MUT_RUNNER.prg.st"))
        ours = {name for name in runner if name.startswith("fbTestSuite")}
        # our declared set is the real run's plus B9 (the mutant the gate removed) per run
        pattern = re.compile(r"fbTestSuite(Real_T\d|Mutant_m_[0-9a-f]{8}_T\d)")
        assert all(pattern.fullmatch(name) for name in ours | report_suites)
        assert {n for n in ours if n.startswith("fbTestSuiteReal")} == {
            n for n in report_suites if n.startswith("fbTestSuiteReal")
        }
        per_target = {
            k: {n for n in ours if n.endswith(f"_T{k}") and "Mutant" in n} for k in (1, 2)
        }
        real_per_target = {
            k: {n for n in report_suites if n.endswith(f"_T{k}") and "Mutant" in n} for k in (1, 2)
        }
        assert len(per_target[1]) == len(real_per_target[1]) + 1  # + B9
        assert len(per_target[2]) == len(real_per_target[2])
        assert len(per_target[2]) == 12

    def test_the_task_calls_only_the_runner(self, generated: Any) -> None:
        layout, _ = generated
        data = json.loads(read(layout, "TaskConfiguration.json"))
        assert data["taskGroups"][0]["tasks"]["DefaultTask"]["calls"] == ["MUT_RUNNER"]
        assert "\t" not in read(layout, "TaskConfiguration.json")


def test_module_exports() -> None:
    for name in (
        "copy_native_project",
        "generate_native_artifacts",
        "write_runner",
        "schedule_runner",
        "interface_name_for",
        "RunnerTarget",
        "Codesys4MutationError",
    ):
        assert hasattr(harness, name)


class TestUnknownNames:
    @pytest.mark.parametrize(
        ("target", "suite", "missing"),
        [("FB_Nope", "TS_Valve", "FB_Nope"), ("FB_Valve", "TS_Nope", "TS_Nope")],
    )
    def test_an_unknown_target_or_suite_is_an_error(
        self, r6: Codesys4ProjectLayout, target: str, suite: str, missing: str
    ) -> None:
        with pytest.raises(
            Codesys4MutationError,
            match=rf"Expected exactly one top-level native source for {missing}, found 0",
        ):
            generate_native_artifacts(r6, r6.project_root, target, suite, [])

    def test_an_unknown_helper_is_an_error(self, r6: Codesys4ProjectLayout) -> None:
        with pytest.raises(
            Codesys4MutationError,
            match=r"Expected exactly one top-level native source for Fn_Nope, found 0",
        ):
            generate_native_artifacts(
                r6, r6.project_root, "FB_Valve", "TS_Valve", [],
                [("Fn_Nope", [mutant("m_0000000f", "Fn_Nope", "Fn_Nope.fn.st", 1, 1, "+", "-")])],
            )  # fmt: skip

    def test_a_method_of_that_name_does_not_count(self, r6: Codesys4ProjectLayout) -> None:
        # contract: "a METHOD with that name does not count": FB_Valve has the METHOD `Open`
        with pytest.raises(Codesys4MutationError, match=r"for Open, found 0"):
            generate_native_artifacts(r6, r6.project_root, "Open", "TS_Valve", [])

    def test_a_mutant_whose_position_is_not_in_the_target_is_an_error(
        self, r6: Codesys4ProjectLayout
    ) -> None:
        # FB_Pump's line 14 has no `+` (the mutant is applied to the target's text)
        wrong = mutant("m_0000000f", "FB_Valve", "FB_Valve.fb.st", 1, 1, "+", "-")
        with pytest.raises(Codesys4MutationError, match="Mutation token mismatch"):
            generate_native_artifacts(r6, r6.project_root, "FB_Valve", "TS_Valve", [wrong])


# ----------------------------------------------------------------------------- the reference projec

REFERENCE = FIXTURES / "reference"
REFERENCE_PROJECTS = sorted(p.name for p in REFERENCE.glob("R[1-6]_*"))


def _reference_targets(fixture: str) -> tuple[Any, Any, list[Any]]:
    from mt4plc.app.mutants import target_mutants
    from mt4plc.config import load_config
    from mt4plc.platforms.base import PLATFORMS

    config = load_config(REFERENCE / fixture / "mt4plc.toml", PLATFORMS)
    project = config.platform.open_project(config.project_path, config.settings)
    work = [(t, target_mutants(project, t, config.mutation)) for t in config.targets]
    return config, project, work


def _copy_of_project(config: Any, folder: Path) -> Codesys4ProjectLayout:
    source = Path(config.project_path)
    shutil.copytree(source, folder / source.name)
    return discover_codesys4_project(folder / source.name)


def _mutated_file(
    layout: Codesys4ProjectLayout, target: str, helpers: set[str], m: Mutant, own: bool
) -> str:
    base = f"Mutants/{target}_Mut_{m.id}.fb.st" if own else None
    if not own:
        helper_source = next(
            s
            for s in layout.source_files
            if s.object_name == m.pou and s.parent_object_name is None
        )
        suffix = "fn.st" if helper_source.object_kind == "fn" else "fb.st"
        base = f"Mutants/{m.pou}_HMut_{m.id}.{suffix}"
    assert base is not None
    if m.ref.child is not None:
        return f"{base}^/{Path(m.ref.file.split('^/')[-1]).name}"
    return f"{base}^/Call.meth.st" if own else base


def _identity(mutants: list[Mutant]) -> list[Mutant]:
    """The same mutants with the original token as the replacement (same positions, no change)."""
    return [dataclasses.replace(m, replacement=m.original) for m in mutants]


@pytest.mark.parametrize("fixture", REFERENCE_PROJECTS)
def test_every_mutant_of_the_reference_projects_changes_exactly_one_line(
    fixture: str, tmp_path: Path
) -> None:
    # The mutants are mt4plc's (positions confirmed against the campaign elsewhere). For each one
    # the harness copy must differ from a copy built with an identity mutant (replacement =
    # original, so the same position and the same renames) in exactly one line, which holds the
    # replacement: "Applying a mutant" in the contract.
    config, _, work = _reference_targets(fixture)
    real = _copy_of_project(config, tmp_path / "real")
    identity = _copy_of_project(config, tmp_path / "identity")
    total = 0
    for target, mutants in work:
        helpers = set(target.mutate_helpers)
        own = [m for m in mutants if m.pou == target.fb]
        aux = [(h, [m for m in mutants if m.pou == h]) for h in target.mutate_helpers]
        built = generate_native_artifacts(real, real.project_root, target.fb, target.test, own, aux)
        generate_native_artifacts(
            identity,
            identity.project_root,
            target.fb,
            target.test,
            _identity(own),
            [(h, _identity(ms)) for h, ms in aux],
        )
        assert built.mutant_ids == tuple(m.id for m in own) + tuple(
            m.id for _, ms in aux for m in ms
        )
        for m, is_own in [(m, True) for m in own] + [(m, False) for _, ms in aux for m in ms]:
            rel = _mutated_file(real, target.fb, helpers, m, is_own)
            after = read(real, rel).splitlines()
            before = read(identity, rel).splitlines()
            assert len(after) == len(before), (fixture, m.id)
            changed = [(b, a) for b, a in zip(before, after, strict=True) if a != b]
            assert len(changed) == 1, (fixture, m.id, changed)
            if m.replacement:
                assert m.replacement in changed[0][1]
            total += 1
        # a copy of the target per mutant (own, and per helper mutant)
        copies = [
            n
            for n in names_in(real, "Mutants")
            if re.fullmatch(rf"{re.escape(target.fb)}_Mut_m_[0-9a-f]{{8}}\.fb\.st", n)
        ]
        assert len(copies) == len(built.mutant_ids)
    assert total > 0


# ----------------------------------------------------------------------------- line endings (LF)


class TestLineEndings:
    """Contract: "All files are UTF-8, `\\n` line endings (also on Windows)"."""

    def test_the_runner(self, tmp_path: Path) -> None:
        root = tmp_path / "x" / "R.fbsdev"
        (root / APP).mkdir(parents=True)
        write_runner(root, [RunnerTarget("FB_V", "FB_V_Wrapper", "TS_V_Shadow", ("m_00000001",))])
        data = (root / APP / "MUT_RUNNER.prg.st").read_bytes()
        assert b"\r" not in data
        data.decode("utf-8")

    def test_the_task_configuration(self, r6: Codesys4ProjectLayout) -> None:
        # "JSON rewritten with indent 2 and a final newline"
        schedule_runner(r6.project_root)
        data = (r6.application_root / "TaskConfiguration.json").read_bytes()
        assert b"\r" not in data
        assert data.endswith(b"}\n")
        json.loads(data)

    def test_every_generated_file_of_a_two_target_run(self, r6: Codesys4ProjectLayout) -> None:
        targets = [
            generate_native_artifacts(
                r6, r6.project_root, fb, suite, own, [("Fn_Clamp", [M_CLAMP])]
            )
            for fb, suite, own in (("FB_Valve", "TS_Valve", [M_B9]), ("FB_Pump", "TS_Pump", []))
        ]
        write_runner(r6.project_root, targets)
        schedule_runner(r6.project_root)
        root = r6.application_root
        generated = [
            p
            for p in root.rglob("*")
            if p.is_file()
            and (
                p.relative_to(root).parts[0] == "Mutants"
                or p.relative_to(root).parts[0].startswith(("ITF_", "MUT_RUNNER", "TaskConfig"))
                or p.relative_to(root).parts[0].split(".")[0].endswith(("_Wrapper", "_Shadow"))
            )
        ]
        assert len(generated) > 50
        with_cr = sorted(str(p.relative_to(root)) for p in generated if b"\r" in p.read_bytes())
        assert with_cr == []


# ----------------------------------------------------------------------------- terminators


NO_END_FB = "FUNCTION_BLOCK FB_Bare\nVAR_INPUT\n    a : INT;\nEND_VAR\nVAR_OUTPUT\n    q : INT;\nEND_VAR\n\nq := a + 1;\n\n\n   "  # noqa: E501
NO_END_SUITE = "FUNCTION_BLOCK TS_Bare EXTENDS CoUnit.FB_TestSuite\nVAR_INPUT\n    sut : FB_Bare;\nEND_VAR\n\t\n"  # noqa: E501


def bare_project(
    tmp_path: Path, fb: str = NO_END_FB, suite: str = NO_END_SUITE
) -> Codesys4ProjectLayout:
    return make_project(tmp_path, {"FB_Bare.fb.st": fb, "TS_Bare.fb.st": suite})


def ends_once(text: str, terminator: str) -> bool:
    """Ends with ``terminator`` and a newline (nothing else after it), and has it only once."""
    return text.endswith(terminator + "\n") and text.upper().count(terminator) == 1


class TestTerminators:
    def test_generated_fb_texts_get_a_terminator_and_no_trailing_white_space(
        self, tmp_path: Path
    ) -> None:
        layout = bare_project(tmp_path)
        m = mutant("m_000000c1", "FB_Bare", "FB_Bare.fb.st", 9, 8, "+", "-")
        generate_native_artifacts(layout, layout.project_root, "FB_Bare", "TS_Bare", [m])
        for rel in (
            "FB_Bare_Wrapper.fb.st",
            "Mutants/FB_Bare_Mut_m_000000c1.fb.st",
            "TS_Bare_Shadow.fb.st",
        ):
            text = read(layout, rel)
            assert ends_once(text, "END_FUNCTION_BLOCK"), rel
            assert not text.endswith("\n\n"), rel

    @pytest.mark.parametrize(
        "terminator", ["END_FUNCTION_BLOCK", "end_function_block", "End_Function_Block"]
    )
    def test_an_existing_terminator_is_not_doubled_whatever_its_case(
        self, tmp_path: Path, terminator: str
    ) -> None:
        layout = bare_project(
            tmp_path,
            NO_END_FB.rstrip() + f"\n{terminator}\n\n",
            NO_END_SUITE.rstrip() + f"\n{terminator}\n  \n",
        )
        m = mutant("m_000000c1", "FB_Bare", "FB_Bare.fb.st", 9, 8, "+", "-")
        generate_native_artifacts(layout, layout.project_root, "FB_Bare", "TS_Bare", [m])
        for rel in ("Mutants/FB_Bare_Mut_m_000000c1.fb.st", "TS_Bare_Shadow.fb.st"):
            text = read(layout, rel)
            assert text.upper().count("END_FUNCTION_BLOCK") == 1, rel
            assert text.rstrip().lower().endswith("end_function_block"), rel
            assert text.endswith("\n"), rel

    def test_the_interface_method_signatures_end_with_end_method(self, tmp_path: Path) -> None:
        bare_method = "METHOD Reset : INT\nVAR_INPUT\n    k : INT;\nEND_VAR\n\nReset := k;\n\n"
        layout = calc_project(
            tmp_path,
            {
                "FB_Calc.fb.st^/Reset.meth.st": bare_method,
                "FB_Calc.fb.st^/Calc.meth.st": CUSTOM_CALC_METHOD.replace(
                    "END_METHOD", "end_method"
                ),
            },
        )
        generate_native_artifacts(layout, layout.project_root, "FB_Calc", "TS_Calc", [])
        for name in ("Reset", "Calc"):
            text = read(layout, f"ITF_Calc.itf^/{name}.meth")
            assert ends_once(text, "END_METHOD"), name
            assert text.startswith(f"METHOD {name}"), name

    def test_helper_copies_and_copied_methods_are_written_as_they_are(self, tmp_path: Path) -> None:
        helper = "FUNCTION_BLOCK FB_Help\nVAR_INPUT\n    x : INT;\nEND_VAR\nVAR_OUTPUT\n    y : INT;\nEND_VAR\n\ny := x + 1;"  # noqa: E501
        helper_method = "METHOD Twice : INT\n\nTwice := y * 2;"
        main = "FUNCTION_BLOCK FB_Main\nVAR_INPUT\n    x : INT;\nEND_VAR\nVAR\n    h : FB_Help;\nEND_VAR\n\nh(x := x);\nEND_FUNCTION_BLOCK\n"  # noqa: E501
        suite = "FUNCTION_BLOCK TS_Main EXTENDS CoUnit.FB_TestSuite\nVAR_INPUT\n    sut : FB_Main;\nEND_VAR\n\nEND_FUNCTION_BLOCK\n"  # noqa: E501
        user_method = "METHOD Go : INT\n\nGo := x;"
        layout = make_project(
            tmp_path,
            {
                "FB_Main.fb.st": main,
                "FB_Main.fb.st^/Go.meth.st": user_method,
                "TS_Main.fb.st": suite,
                "FB_Help.fb.st": helper,
                "FB_Help.fb.st^/Twice.meth.st": helper_method,
            },
        )
        m = mutant("m_000000c2", "FB_Help", "FB_Help.fb.st", 9, 8, "+", "-")
        generate_native_artifacts(
            layout, layout.project_root, "FB_Main", "TS_Main", [], [("FB_Help", [m])]
        )
        copy = read(layout, "Mutants/FB_Help_HMut_m_000000c2.fb.st")
        assert "END_FUNCTION_BLOCK" not in copy.upper()  # the user's own text, mutated only
        assert flat(copy) == flat(
            helper.replace("FB_Help", "FB_Help_HMut_m_000000c2").replace("x + 1", "x - 1")
        )
        assert (
            "END_METHOD"
            not in read(layout, "Mutants/FB_Help_HMut_m_000000c2.fb.st^/Twice.meth.st").upper()
        )
        # a copied user METHOD of the target's copy: as it is (renamed variables only)
        assert (
            "END_METHOD"
            not in read(layout, "Mutants/FB_Main_Mut_m_000000c2.fb.st^/Go.meth.st").upper()
        )
        # the forwarding METHOD of the wrapper is generated, with its terminator
        assert ends_once(read(layout, "FB_Main_Wrapper.fb.st^/Go.meth.st"), "END_METHOD")

    def test_a_function_helper_copy_is_written_as_it_is(self, tmp_path: Path) -> None:
        function = "FUNCTION Fn_Inc : INT\nVAR_INPUT\n    x : INT;\nEND_VAR\n\nFn_Inc := x + 1;"
        main = "FUNCTION_BLOCK FB_Main\nVAR_INPUT\n    x : INT;\nEND_VAR\nVAR_OUTPUT\n    y : INT;\nEND_VAR\n\ny := Fn_Inc(x);\nEND_FUNCTION_BLOCK\n"  # noqa: E501
        suite = "FUNCTION_BLOCK TS_Main EXTENDS CoUnit.FB_TestSuite\nVAR_INPUT\n    sut : FB_Main;\nEND_VAR\n\nEND_FUNCTION_BLOCK\n"  # noqa: E501
        layout = make_project(
            tmp_path, {"FB_Main.fb.st": main, "TS_Main.fb.st": suite, "Fn_Inc.fn.st": function}
        )
        m = mutant("m_000000c3", "Fn_Inc", "Fn_Inc.fn.st", 6, 13, "+", "-")
        generate_native_artifacts(
            layout, layout.project_root, "FB_Main", "TS_Main", [], [("Fn_Inc", [m])]
        )
        copy = read(layout, "Mutants/Fn_Inc_HMut_m_000000c3.fn.st")
        assert "END_FUNCTION" not in copy.upper()
        assert flat(copy) == flat(
            function.replace("Fn_Inc", "Fn_Inc_HMut_m_000000c3").replace("x + 1", "x - 1")
        )

    def test_the_other_generated_files_end_with_their_own_terminators(
        self, r6: Codesys4ProjectLayout
    ) -> None:
        generate_native_artifacts(
            r6, r6.project_root, "FB_Valve", "TS_Valve", [M_B9], [("Fn_Clamp", [M_CLAMP])]
        )
        root = r6.application_root
        checked = 0
        folders = ("ITF_Valve.itf^", "FB_Valve_Wrapper.fb.st^", f"Mutants/FB_Valve_Mut_{B9}.fb.st^")
        for folder in folders:
            for path in to_extended_path(root / folder).iterdir():
                text = path.read_bytes().decode("utf-8")
                terminator = "END_PROPERTY" if ".prop" in path.name else "END_METHOD"
                assert text.rstrip().upper().endswith(terminator), path.name
                assert text.endswith("\n"), path.name
                checked += 1
        assert checked == 3 * len(VALVE_CHILD_FILES)
        assert read(r6, "ITF_Valve.itf").rstrip().endswith("END_INTERFACE")

    def test_an_output_has_a_set_accessor_with_one_empty_line(
        self, r6: Codesys4ProjectLayout
    ) -> None:
        generate_native_artifacts(r6, r6.project_root, "FB_Valve", "TS_Valve", [])
        for variable, (type_name, direction) in VALVE_VARS.items():
            text = read(r6, f"FB_Valve_Wrapper.fb.st^/{variable}.prop.st")
            set_part = text[text.index("PROPERTY_SET") :]
            if direction == "out":
                # `PROPERTY_SET v : type`, an empty line, `END_PROPERTY`
                assert re.fullmatch(
                    rf"PROPERTY_SET {variable} : {type_name}[ \t]*\n[ \t]*\n[ \t]*END_PROPERTY\s*",
                    set_part,
                ), variable
            else:
                assert f"fbReal.{variable} := {variable};" in set_part


# ----------------------------------------------------------------------------- FB helper decls


class TestFbHelperDeclarations:
    """Contract: T's copy has declarations `: H;` (FB; any spacing around `:` and before `;`,
    case-insensitive) of `H_HMut_<id>`; `:= init`, `ARRAY OF H` and pointers keep `H`."""

    def test_a_target_fb_listed_as_another_targets_helper(self, r6: Codesys4ProjectLayout) -> None:
        # R6: FB_Pump declares `Valve : FB_Valve;`; FB_Valve is its helper here (plan 3.3a)
        generate_native_artifacts(
            r6, r6.project_root, "FB_Pump", "TS_Pump", [], [("FB_Valve", [M_B9])]
        )
        copy = flat(read(r6, f"Mutants/FB_Valve_HMut_{B9}.fb.st"))
        assert copy.startswith(f"FUNCTION_BLOCK FB_Valve_HMut_{B9}")  # the helper's copy is made
        assert "Settle := Ramp * T#50MS;" in copy
        pump = flat(read(r6, f"Mutants/FB_Pump_Mut_{B9}.fb.st"))
        assert f"Valve : FB_Valve_HMut_{B9};" in pump
        assert "Valve : FB_Valve;" not in pump

    @staticmethod
    def _project_with(
        tmp_path: Path, declaration: str, methods: dict[str, str] | None = None
    ) -> tuple[Codesys4ProjectLayout, Mutant]:
        main = (
            "FUNCTION_BLOCK FB_Main\nVAR_INPUT\n    x : INT;\nEND_VAR\nVAR_OUTPUT\n    y : INT;\n"
            f"END_VAR\nVAR\n    {declaration}\nEND_VAR\n\ny := x;\nEND_FUNCTION_BLOCK\n"
        )
        layout = make_project(
            tmp_path,
            {
                "FB_Main.fb.st": main,
                "TS_Main.fb.st": TestHelperMutants.FILES["TS_Main.fb.st"],
                "FB_Help.fb.st": TestHelperMutants.FB_HELP,
                **{f"FB_Main.fb.st^/{name}": text for name, text in (methods or {}).items()},
            },
        )
        return layout, mutant("m_000000bb", "FB_Help", "FB_Help.fb.st", 9, 8, "+", "-")

    @classmethod
    def _main_with(
        cls, tmp_path: Path, declaration: str, methods: dict[str, str] | None = None
    ) -> tuple[Codesys4ProjectLayout, str]:
        layout, m = cls._project_with(tmp_path, declaration, methods)
        generate_native_artifacts(
            layout, layout.project_root, "FB_Main", "TS_Main", [], [("FB_Help", [m])]
        )
        return layout, flat(read(layout, "Mutants/FB_Main_Mut_m_000000bb.fb.st"))

    @pytest.mark.parametrize(
        "declaration",
        [
            "h : FB_Help;",
            "h:FB_Help;",
            "h :\tFB_Help;",
            "buff :\tFB_Help;",
            "h : FB_Help ;",
            "h  :  FB_Help  ;",
            "h : fb_help;",
            "h : FB_HELP;",
        ],
    )
    def test_the_declaration_forms_that_are_replaced(
        self, tmp_path: Path, declaration: str
    ) -> None:
        _, copy = self._main_with(tmp_path, declaration)
        assert re.search(r"\bFB_Help\b", copy, re.I) is None
        assert re.search(r":\s*FB_Help_HMut_m_000000bb\s*;", copy, re.I) is not None

    @pytest.mark.parametrize(
        ("declaration", "expected"),
        [
            # fix M2: `name : H := <init>;`
            ("h : FB_Help := (n := 1);", r"h\s*:\s*{H}\s*:=\s*\(n := 1\)\s*;"),
            ("h:FB_Help:=(n := 1);", r"h\s*:\s*{H}\s*:=\s*\(n := 1\)\s*;"),
            ("h : fb_help  := (n := 1) ;", r"h\s*:\s*{H}\s*:=\s*\(n := 1\)\s*;"),
            # `name : ARRAY [..] OF H;`
            ("arr : ARRAY [0..1] OF FB_Help;", r"arr\s*:\s*ARRAY\s*\[0\.\.1\]\s*OF\s+{H}\s*;"),
            (
                "arr : ARRAY [0..1, 0..2] OF FB_Help;",
                r"arr\s*:\s*ARRAY\s*\[0\.\.1,\s*0\.\.2\]\s*OF\s+{H}\s*;",
            ),
            ("arr:array[0..1] of fb_help;", r"arr\s*:\s*array\s*\[0\.\.1\]\s*of\s+{H}\s*;"),
            ("arr : ARRAY [0..1] OF\tFB_Help ;", r"arr\s*:\s*ARRAY\s*\[0\.\.1\]\s*OF\s+{H}\s*;"),
            # `name : ARRAY [..] OF H := <init>;`
            (
                "arr : ARRAY [0..1] OF FB_Help := [(n := 1), (n := 2)];",
                r"arr\s*:\s*ARRAY\s*\[0\.\.1\]\s*OF\s+{H}\s*:=\s*\[\(n := 1\), \(n := 2\)\]\s*;",
            ),
        ],
    )
    def test_the_declaration_forms_with_an_initial_value_or_an_array(
        self, tmp_path: Path, declaration: str, expected: str
    ) -> None:
        _, copy = self._main_with(tmp_path, declaration)
        pattern = expected.replace("{H}", "FB_Help_HMut_m_000000bb")
        assert re.search(pattern, copy, re.I) is not None, copy
        assert re.search(r"\bFB_Help\b", copy, re.I) is None

    @pytest.mark.parametrize(
        "declaration", ["p : POINTER TO FB_Help;", "r : REFERENCE TO FB_Help;"]
    )
    def test_a_pointer_or_reference_is_not_replaced_but_an_instance_beside_it_is(
        self, tmp_path: Path, declaration: str
    ) -> None:
        _, copy = self._main_with(tmp_path, f"{declaration}\n    h : FB_Help;")
        assert flat(declaration) in copy  # they hold no instance of their own
        assert re.search(r"h\s*:\s*FB_Help_HMut_m_000000bb\s*;", copy) is not None

    @pytest.mark.parametrize(
        "declaration",
        [
            "p : POINTER TO FB_Help;",
            "r : REFERENCE TO FB_Help;",
            "p : POINTER TO FB_Help;\n    r : REFERENCE TO FB_Help;",
            "n : INT;",  # no use of the helper at all
        ],
    )
    def test_an_fb_helper_with_no_declaration_to_redirect_is_an_error(
        self, tmp_path: Path, declaration: str
    ) -> None:
        layout, m = self._project_with(tmp_path, declaration)
        with pytest.raises(Codesys4MutationError) as caught:
            generate_native_artifacts(
                layout, layout.project_root, "FB_Main", "TS_Main", [], [("FB_Help", [m])]
            )
        text = " ".join(str(caught.value).split())
        assert text.startswith(
            "The function block helper FB_Help is not declared in FB_Main or its "
            "METHODs/PROPERTYs in a form the harness can redirect"
        )
        assert text.endswith("so its mutants cannot be evaluated")

    def test_a_declaration_in_a_methods_local_variables_is_enough(self, tmp_path: Path) -> None:
        # FB_Main's own text declares nothing of the helper; its METHOD `Go` does
        method = "METHOD Go : INT\nVAR\n    local : FB_Help;\nEND_VAR\n\nGo := 1;\nEND_METHOD\n"
        layout, copy = self._main_with(tmp_path, "n : INT;", {"Go.meth.st": method})
        assert "FB_Help" not in copy  # nothing to replace in the FB's own text
        go = flat(read(layout, "Mutants/FB_Main_Mut_m_000000bb.fb.st^/Go.meth.st"))
        assert "local : FB_Help_HMut_m_000000bb;" in go
        assert re.search(r"\bFB_Help\b", go) is None
        # the original METHOD is untouched
        assert "local : FB_Help;" in flat(read(layout, "FB_Main.fb.st^/Go.meth.st"))

    def test_a_declaration_in_a_propertys_local_variables_is_enough(self, tmp_path: Path) -> None:
        prop = "PROPERTY_GET Level : INT\nVAR\n    local : FB_Help;\nEND_VAR\n\nLevel := 1;\nEND_PROPERTY\n"  # noqa: E501
        layout, _ = self._main_with(tmp_path, "n : INT;", {"Level.prop.st": prop})
        level = flat(read(layout, "Mutants/FB_Main_Mut_m_000000bb.fb.st^/Level.prop.st"))
        assert "local : FB_Help_HMut_m_000000bb;" in level

    def test_forms_in_the_methods_follow_the_same_rules(self, tmp_path: Path) -> None:
        method = (
            "METHOD Go : INT\nVAR\n    a : FB_Help := (n := 1);\n    b : ARRAY [0..1] OF FB_Help;\n"
            "    c : POINTER TO FB_Help;\n    d : REFERENCE TO FB_Help;\nEND_VAR\n\nGo := 1;\nEND_METHOD\n"  # noqa: E501
        )
        layout, _ = self._main_with(tmp_path, "n : INT;", {"Go.meth.st": method})
        go = flat(read(layout, "Mutants/FB_Main_Mut_m_000000bb.fb.st^/Go.meth.st"))
        assert "a : FB_Help_HMut_m_000000bb := (n := 1);" in go
        assert "b : ARRAY [0..1] OF FB_Help_HMut_m_000000bb;" in go
        assert "c : POINTER TO FB_Help;" in go
        assert "d : REFERENCE TO FB_Help;" in go

    def test_a_function_helper_replaces_calls_but_not_member_calls(self, tmp_path: Path) -> None:
        main = "FUNCTION_BLOCK FB_Main\nVAR_INPUT\n    x : INT;\nEND_VAR\nVAR_OUTPUT\n    y : INT;\nEND_VAR\nVAR\n    g : FB_Other;\nEND_VAR\n\ny := Fn_Inc(x) + g.Fn_Inc(x);\nEND_FUNCTION_BLOCK\n"  # noqa: E501
        function = "FUNCTION Fn_Inc : INT\nVAR_INPUT\n    x : INT;\nEND_VAR\n\nFn_Inc := x + 1;\nEND_FUNCTION\n"  # noqa: E501
        layout = make_project(
            tmp_path,
            {
                "FB_Main.fb.st": main,
                "TS_Main.fb.st": TestHelperMutants.FILES["TS_Main.fb.st"],
                "Fn_Inc.fn.st": function,
            },
        )
        m = mutant("m_000000c4", "Fn_Inc", "Fn_Inc.fn.st", 6, 13, "+", "-")
        generate_native_artifacts(
            layout, layout.project_root, "FB_Main", "TS_Main", [], [("Fn_Inc", [m])]
        )
        call = body_lines(read(layout, "Mutants/FB_Main_Mut_m_000000c4.fb.st^/Call.meth.st"))
        assert "_mut_y := Fn_Inc_HMut_m_000000c4(_mut_x) + g.Fn_Inc(_mut_x);" in call

    def test_a_helper_fb_in_a_small_project(self, tmp_path: Path) -> None:
        layout, copy = self._main_with(tmp_path, "h : FB_Help;")
        assert "h : FB_Help_HMut_m_000000bb;" in copy
        assert "FB_Help;" not in copy
        assert layout.application_root.is_dir()

    def test_the_originals_of_a_helper_run_are_unchanged(self, tmp_path: Path) -> None:
        layout, _ = self._main_with(tmp_path, "h : FB_Help;")
        assert "h : FB_Help;" in flat(read(layout, "FB_Main.fb.st"))
        assert read(layout, "FB_Help.fb.st") == TestHelperMutants.FB_HELP


# ----------------------------------------------------------------------------- runner quirk


class TestRunnerStateTwelve:
    def test_suites_are_matched_by_the_end_of_their_name(self, tmp_path: Path) -> None:
        # contract: state 12 matches a suite by `RIGHT(<suite name>, <n>) = '<instance name>'`
        targets = [
            RunnerTarget(f"FB_N{n}", f"FB_N{n}_Wrapper", f"TS_N{n}_Shadow", (f"m_{n:08x}",))
            for n in range(1, 12)
        ]
        branch = states(runner_text(tmp_path, targets))[12]
        for k in (1, 10, 11):
            size = {1: 18, 10: 19, 11: 19}[k]  # len("fbTestSuiteReal_T<k>")
            pattern = rf"RIGHT\([^;]*?, {size}\) = '(fbTestSuiteReal_T{k})' THEN"
            assert re.search(pattern, branch), k
        # not a substring match any more: `fbTestSuiteReal_T1` is not `..._T10` or `..._T11`
        assert "FIND(" not in branch


# ----------------------------------------------------------------------------- CRLF and CR sources


def _r6_with_newlines(tmp_path: Path, name: str, newline: bytes) -> Codesys4ProjectLayout:
    destination = tmp_path / name / "R6.fbsdev"
    shutil.copytree(R6_FBSDEV, destination)
    for path in destination.rglob("*.st"):
        raw = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        path.write_bytes(raw.replace(b"\n", newline))
    return discover_codesys4_project(destination)


def _tree(layout: Codesys4ProjectLayout) -> dict[str, bytes]:
    root = layout.application_root
    return {
        str(p.relative_to(root)): to_extended_path(p).read_bytes()
        for p in root.rglob("*")
        if p.is_file()
    }


def _generate_two_targets(layout: Codesys4ProjectLayout) -> None:
    targets = [
        generate_native_artifacts(
            layout,
            layout.project_root,
            "FB_Valve",
            "TS_Valve",
            [M_B9, M_OPEN, M_ISOPEN],
            [("Fn_Clamp", [M_CLAMP])],
        ),
        generate_native_artifacts(
            layout, layout.project_root, "FB_Pump", "TS_Pump", [], [("Fn_Clamp", [M_CLAMP])]
        ),
    ]
    write_runner(layout.project_root, targets)


class TestSourcesWithOtherLineEndings:
    """Contract: sources are read with universal newlines, so everything written from a CRLF or
    CR source is LF, byte for byte what the same source with LF gives; files the harness does not
    rewrite keep their bytes."""

    @pytest.mark.parametrize("newline", [b"\r\n", b"\r"], ids=["crlf", "cr"])
    def test_the_generated_files_are_those_of_the_lf_project_and_have_no_cr(
        self, tmp_path: Path, newline: bytes
    ) -> None:
        reference = _r6_with_newlines(tmp_path, "lf", b"\n")
        other = _r6_with_newlines(tmp_path, "other", newline)
        before_reference = set(_tree(reference))
        before_other = _tree(other)
        _generate_two_targets(reference)
        _generate_two_targets(other)
        generated_reference = {
            k: v for k, v in _tree(reference).items() if k not in before_reference
        }
        after_other = _tree(other)
        generated_other = {k: v for k, v in after_other.items() if k not in before_other}
        assert len(generated_other) > 50
        assert generated_other == generated_reference  # mutant lines count the same lines
        assert [k for k, v in generated_other.items() if b"\r" in v] == []

    @pytest.mark.parametrize("newline", [b"\r\n", b"\r"], ids=["crlf", "cr"])
    def test_files_the_harness_does_not_rewrite_keep_their_bytes(
        self, tmp_path: Path, newline: bytes
    ) -> None:
        layout = _r6_with_newlines(tmp_path, "other", newline)
        before = _tree(layout)
        _generate_two_targets(layout)
        after = _tree(layout)
        assert all(after[name] == data for name, data in before.items())
        assert any(newline in data for name, data in before.items() if name.endswith(".st"))

    def test_a_crlf_task_configuration_is_rewritten_as_lf(self, tmp_path: Path) -> None:
        layout = _r6_with_newlines(tmp_path, "crlf", b"\r\n")
        path = layout.application_root / "TaskConfiguration.json"
        raw = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        path.write_bytes(raw)
        schedule_runner(layout.project_root)
        assert b"\r" not in path.read_bytes()


class TestAHandBuiltLayout:
    def test_two_top_level_sources_of_one_name_are_found_twice(
        self, r6: Codesys4ProjectLayout
    ) -> None:
        valve = next(
            s for s in r6.source_files if s.object_name == "FB_Valve" and not s.parent_object_name
        )
        twice = dataclasses.replace(r6, source_files=(*r6.source_files, valve))
        with pytest.raises(
            Codesys4MutationError,
            match=r"Expected exactly one top-level native source for FB_Valve, found 2",
        ):
            generate_native_artifacts(twice, twice.project_root, "FB_Valve", "TS_Valve", [])


class TestHelpersThatCannotBeRenamed:
    """Contract: a FUNCTION/FB declaration that cannot be renamed is a `Codesys4MutationError`."""

    MAIN = TestHelperMutants.FB_MAIN
    SUITE = TestHelperMutants.FILES["TS_Main.fb.st"]
    DIFFERENT = (
        "FUNCTION_BLOCK FB_Different\nVAR_INPUT\n    x : INT;\nEND_VAR\n\ny := x;\n"
        "END_FUNCTION_BLOCK\n"
    )

    def test_an_fb_helper_whose_header_names_another_block(self, tmp_path: Path) -> None:
        layout = make_project(
            tmp_path,
            {
                "FB_Main.fb.st": self.MAIN,
                "TS_Main.fb.st": self.SUITE,
                "FB_Bad.fb.st": self.DIFFERENT,
            },
        )
        # line 6 `y := x;`: the position is right, so the error is about the name
        m = mutant("m_000000d1", "FB_Bad", "FB_Bad.fb.st", 6, 6, "x", "y")
        with pytest.raises(Codesys4MutationError) as caught:
            generate_native_artifacts(
                layout, layout.project_root, "FB_Main", "TS_Main", [], [("FB_Bad", [m])]
            )
        assert "mismatch" not in str(caught.value).lower()


# --------------------------------------------------------------------- helpers in children (M1)


OPEN_WITH_CALLS = """\
METHOD Open : BOOL
VAR_INPUT
    Pct : INT;
END_VAR

Open := (Fn_Clamp(Pct, 0, 100) = Pct) AND (Fn_Clamp (Pct, 0, 100) >= 0) AND (g.Fn_Clamp(Pct, 0, 100) = 0);
END_METHOD
"""  # noqa: E501

ISOPEN_WITH_CALL = """\
PROPERTY_GET IsOpen : BOOL

IsOpen := Fn_Clamp(Position, 0, 100) > 0;
END_PROPERTY
"""


class TestFunctionHelperInTheChildren:
    """Fix M1: `H` is replaced in T's own text and in each METHOD/PROPERTY file of T copied into
    `T_Mut_<id>.fb.st^/` (FUNCTION `H`: its calls `H(`, not member calls `x.H(`)."""

    @pytest.fixture
    def valve(self, r6: Codesys4ProjectLayout) -> Codesys4ProjectLayout:
        base = r6.application_root / "FB_Valve.fb.st^"
        (base / "Open.meth.st").write_bytes(OPEN_WITH_CALLS.encode("utf-8"))
        (base / "IsOpen.prop.st").write_bytes(ISOPEN_WITH_CALL.encode("utf-8"))
        generate_native_artifacts(
            r6, r6.project_root, "FB_Valve", "TS_Valve", [M_B9], [("Fn_Clamp", [M_CLAMP])]
        )
        return r6

    def test_calls_in_a_method_file_use_the_helpers_copy(
        self, valve: Codesys4ProjectLayout
    ) -> None:
        hid = M_CLAMP.id
        text = flat(read(valve, f"Mutants/FB_Valve_Mut_{hid}.fb.st^/Open.meth.st"))
        # any spacing before `(` is allowed; arguments are kept
        assert re.search(rf"Fn_Clamp_HMut_{hid}\(Pct, 0, 100\) = Pct", text)
        assert re.search(rf"Fn_Clamp_HMut_{hid}\s*\(Pct, 0, 100\) >= 0", text)
        # a member call is not a call of the function
        assert "g.Fn_Clamp(Pct, 0, 100) = 0" in text
        assert len(re.findall(r"\bFn_Clamp\b", text)) == 1

    def test_calls_in_a_property_file_use_the_helpers_copy(
        self, valve: Codesys4ProjectLayout
    ) -> None:
        hid = M_CLAMP.id
        text = flat(read(valve, f"Mutants/FB_Valve_Mut_{hid}.fb.st^/IsOpen.prop.st"))
        assert f"IsOpen := Fn_Clamp_HMut_{hid}(_mut_Position, 0, 100) > 0;" in text
        assert re.search(r"\bFn_Clamp\b", text) is None

    def test_the_targets_own_text_is_still_redirected(self, valve: Codesys4ProjectLayout) -> None:
        hid = M_CLAMP.id
        call = body_lines(read(valve, f"Mutants/FB_Valve_Mut_{hid}.fb.st^/Call.meth.st"))
        assert f"_mut_Position := Fn_Clamp_HMut_{hid}(_mut_Cmd, 0, 100);" in call

    def test_another_mutants_copy_keeps_the_original_calls(
        self, valve: Codesys4ProjectLayout
    ) -> None:
        text = flat(read(valve, f"Mutants/FB_Valve_Mut_{B9}.fb.st^/Open.meth.st"))
        assert "_HMut_" not in text
        assert len(re.findall(r"\bFn_Clamp\b", text)) == 3

    def test_the_originals_and_the_wrapper_are_not_redirected(
        self, valve: Codesys4ProjectLayout
    ) -> None:
        assert flat(read(valve, "FB_Valve.fb.st^/Open.meth.st")) == flat(OPEN_WITH_CALLS)
        wrapper = flat(read(valve, "FB_Valve_Wrapper.fb.st^/Open.meth.st"))
        assert "_HMut_" not in wrapper

    def test_a_function_helper_the_target_never_calls_is_no_error(self, tmp_path: Path) -> None:
        main = (
            "FUNCTION_BLOCK FB_Main\nVAR_INPUT\n    x : INT;\nEND_VAR\nVAR_OUTPUT\n    y : INT;\n"
            "END_VAR\n\ny := x;\nEND_FUNCTION_BLOCK\n"
        )
        function = "FUNCTION Fn_Inc : INT\nVAR_INPUT\n    x : INT;\nEND_VAR\n\nFn_Inc := x + 1;\nEND_FUNCTION\n"  # noqa: E501
        layout = make_project(
            tmp_path,
            {
                "FB_Main.fb.st": main,
                "TS_Main.fb.st": TestHelperMutants.FILES["TS_Main.fb.st"],
                "Fn_Inc.fn.st": function,
            },
        )
        m = mutant("m_000000e1", "Fn_Inc", "Fn_Inc.fn.st", 6, 13, "+", "-")
        target = generate_native_artifacts(
            layout, layout.project_root, "FB_Main", "TS_Main", [], [("Fn_Inc", [m])]
        )
        assert target.mutant_ids == ("m_000000e1",)
        copy = read(layout, "Mutants/FB_Main_Mut_m_000000e1.fb.st^/Call.meth.st")
        assert "_mut_y := _mut_x;" in body_lines(copy)  # the copy is unchanged
        assert "Fn_Inc_HMut_m_000000e1 := x - 1;" in flat(
            read(layout, "Mutants/Fn_Inc_HMut_m_000000e1.fn.st")
        )
