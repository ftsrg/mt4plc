"""Harness: contract clauses the copied code does not meet (findings for the report, not xfail).

Each test follows docs/contracts/codesys-harness.md literally. Everything else of the clean-room
suite is in tests/unit/platforms/codesys/test_harness.py.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from mt4plc.model import Mutant, SourceRef
from mt4plc.platforms.codesys.harness import (
    RunnerTarget,
    generate_native_artifacts,
    schedule_runner,
    write_runner,
)
from mt4plc.platforms.codesys.layout import (
    Codesys4ProjectLayout,
    discover_codesys4_project,
    to_extended_path,
)

R6_FBSDEV = (
    Path(__file__).parents[1] / "fixtures" / "reference" / "R6_handmade" / "R6_handmade.fbsdev"
)
APP = "Application.iecapp^"
B9 = "m_ed131edd"  # R6's B9 (FB_Valve.fb.st line 20 col 16 `+` -> `*`), id as in the recorded gate log  # noqa: E501


@pytest.fixture
def r6(tmp_path: Path) -> Codesys4ProjectLayout:
    destination = tmp_path / "r6" / "R6.fbsdev"
    shutil.copytree(R6_FBSDEV, destination)
    return discover_codesys4_project(destination)


def flat(text: str) -> str:
    return " ".join(text.split())


def read(layout: Codesys4ProjectLayout, rel: str) -> str:
    return to_extended_path(layout.application_root / rel).read_bytes().decode("utf-8")


def mutant(
    mutant_id: str, pou: str, file: str, line: int, col: int, old: str, new: str, **kw: str
) -> Mutant:
    return Mutant(mutant_id, SourceRef(pou, file, kw.get("child")), line, col, "AOR", old, new)


M_B9 = mutant(B9, "FB_Valve", "FB_Valve.fb.st", 20, 16, "+", "*")


class TestFbHelperDeclarations:
    """Contract: T's copy has calls `H(` (FUNCTION) or declarations `: H;` (FB) of `H_HMut_<id>`."""

    def test_a_target_fb_listed_as_another_targets_helper(self, r6: Codesys4ProjectLayout) -> None:
        # R6: FB_Pump declares `Valve : FB_Valve;`; FB_Valve is its helper here (plan 3.3a)
        generate_native_artifacts(
            r6, r6.project_root, "FB_Pump", "TS_Pump", [], [("FB_Valve", [M_B9])]
        )
        copy = flat(read(r6, f"Mutants/FB_Valve_HMut_{B9}.fb.st"))
        assert copy.startswith(f"FUNCTION_BLOCK FB_Valve_HMut_{B9}")  # the helper's copy is made
        assert "Settle := Ramp * T#50MS;" in copy
        pump = flat(read(r6, f"Mutants/FB_Pump_Mut_{B9}.fb.st"))
        assert f"Valve : FB_Valve_HMut_{B9};" in pump  # ... but the target's copy must declare it
        assert "Valve : FB_Valve;" not in pump

    def test_a_helper_fb_in_a_small_project(self, tmp_path: Path) -> None:
        app = tmp_path / "P.fbsdev" / APP
        files = {
            "FB_Main.fb.st": (
                "FUNCTION_BLOCK FB_Main\nVAR_INPUT\n    x : INT;\nEND_VAR\nVAR_OUTPUT\n    y : INT;\n"  # noqa: E501
                "END_VAR\nVAR\n    h : FB_Help;\nEND_VAR\n\nh(x := x);\ny := h.y;\nEND_FUNCTION_BLOCK\n"  # noqa: E501
            ),
            "TS_Main.fb.st": (
                "FUNCTION_BLOCK TS_Main EXTENDS CoUnit.FB_TestSuite\nVAR_INPUT\n    sut : FB_Main;\n"  # noqa: E501
                "END_VAR\n\nEND_FUNCTION_BLOCK\n"
            ),
            "FB_Help.fb.st": (
                "FUNCTION_BLOCK FB_Help\nVAR_INPUT\n    x : INT;\nEND_VAR\nVAR_OUTPUT\n    y : INT;\n"  # noqa: E501
                "END_VAR\n\ny := x + 1;\nEND_FUNCTION_BLOCK\n"
            ),
        }
        for rel, text in files.items():
            (app / rel).parent.mkdir(parents=True, exist_ok=True)
            (app / rel).write_bytes(text.encode("utf-8"))
        layout = discover_codesys4_project(tmp_path / "P.fbsdev")
        m = mutant("m_000000bb", "FB_Help", "FB_Help.fb.st", 9, 8, "+", "-")
        generate_native_artifacts(
            layout, layout.project_root, "FB_Main", "TS_Main", [], [("FB_Help", [m])]
        )
        main = flat(read(layout, "Mutants/FB_Main_Mut_m_000000bb.fb.st"))
        assert "h : FB_Help_HMut_m_000000bb;" in main
        assert "FB_Help;" not in main


class TestLineEndings:
    """Contract: "All files are UTF-8, LF line endings" (written with CRLF on Windows)."""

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
        clamp = Mutant(
            "m_0000000b", SourceRef("Fn_Clamp", "Fn_Clamp.fn.st"), 10, 9, "ROR", ">", ">="
        )
        targets = [
            generate_native_artifacts(r6, r6.project_root, fb, suite, own, [("Fn_Clamp", [clamp])])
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
                or p.relative_to(root)
                .parts[0]
                .startswith(("ITF_", "MUT_RUNNER", "TaskConfiguration"))
                or p.relative_to(root).parts[0].split(".")[0].endswith(("_Wrapper", "_Shadow"))
            )
        ]
        assert len(generated) > 50
        with_cr = sorted(str(p.relative_to(root)) for p in generated if b"\r" in p.read_bytes())
        assert with_cr == []
