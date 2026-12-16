"""Sample fake projects and helpers shared by the end-to-end and contract tests.

Expected values below are worked out by hand from the fake platform's rules
(tests/platforms/fake.py) and the provisional operator tables (mt4plc/mutation/operators.py):

conveyor.st (CRLF line endings; two POUs in one file)
  line 10  ``Running := Start AND Speed > 0;``   AND -> OR, XOR (LCR); > -> >=, <= (ROR)  = 4
  line 11  ``Level := Fn_Scale(Speed) + 1; (* fake: no-compile *)``  + -> -, *, /, MOD (AOR)
           = 4, or 2 with skip_division_mod (default), all compile_error
  line 18  ``Fn_Scale := X * 2;``                 * -> +, -, /, MOD (AOR) = 4, or 2 with skip
pump.st (LF; FB_Pump plus both test FBs)
  line 8   ``On := Fn_Scale(Demand) >= 10;``     >= -> >, < (ROR) = 2
  line 9   ``Spare := Demand - 1;``              - -> +, *, /, MOD (AOR) = 4, or 2 with skip

Kills: TS_Conveyor.Test_Run checks Running (line 10). TS_Pump.Test_On checks On (line 8);
TS_Pump.Test_Scale checks Fn_Scale (lines 11 and 18 mention it, but TS_Pump only evaluates
FB_Pump and Fn_Scale mutants, so it kills line 18 only).
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

from syrupy.extensions.single_file import SingleFileSnapshotExtension, WriteMode

from mt4plc.model import MutantResult, MutantStatus, RunRecord, TargetResult
from mt4plc.model.session import session_from_json, session_to_json

LIVE_ANYWHERE = TargetResult(None, MutantStatus.LIVE)


class HtmlSnapshot(SingleFileSnapshotExtension):
    """An HTML report kept as its own ``.html`` snapshot file, so it can be opened for review."""

    file_extension = "html"
    _write_mode = WriteMode.TEXT


if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

CONVEYOR_ST = "\r\n".join(
    [
        "FUNCTION_BLOCK FB_Conveyor",
        "VAR_INPUT",
        "    Start : BOOL;",
        "    Speed : INT;",
        "END_VAR",
        "VAR_OUTPUT",
        "    Running : BOOL;",
        "    Level : INT;",
        "END_VAR",
        "Running := Start AND Speed > 0;",
        "Level := Fn_Scale(Speed) + 1; (* fake: no-compile *)",
        "END_FUNCTION_BLOCK",
        "",
        "FUNCTION Fn_Scale : INT",
        "VAR_INPUT",
        "    X : INT;",
        "END_VAR",
        "Fn_Scale := X * 2;",
        "END_FUNCTION",
        "",
    ]
)

PUMP_ST = "\n".join(
    [
        "FUNCTION_BLOCK FB_Pump",
        "VAR_INPUT",
        "    Demand : INT;",
        "END_VAR",
        "VAR_OUTPUT",
        "    On : BOOL;",
        "END_VAR",
        "On := Fn_Scale(Demand) >= 10;",
        "Spare := Demand - 1;",
        "END_FUNCTION_BLOCK",
        "",
        "FUNCTION_BLOCK TS_Conveyor",
        "TEST Test_Run CHECKS Running;",
        "END_FUNCTION_BLOCK",
        "",
        "FUNCTION_BLOCK TS_Pump",
        "TEST Test_On CHECKS On;",
        "TEST Test_Scale CHECKS Fn_Scale;",
        "END_FUNCTION_BLOCK",
        "",
    ]
)

TWO_TARGETS_TOML = """\
[project]
platform = "fake"
path = "src"

[[target]]
fb = "FB_Conveyor"
mutate_helpers = ["Fn_Scale"]
test = "TS_Conveyor"

[[target]]
fb = "FB_Pump"
mutate_helpers = ["Fn_Scale"]
test = "TS_Pump"
"""

PLAN_TOML = """\
[project]
platform = "fake"
path = "src"

[[target]]
fb = "FB_Conveyor"
mutate_helpers = ["Fn_Scale"]
plan = "plans/conveyor.csv"
"""

# Plan cases: test1 checks Running (line 10), test2 checks Level (line 11).
PLAN_CSV = """\
test1,state1,i,FB_Conveyor.Start,TRUE
test1,state1,i,FB_Conveyor.Speed,5
test1,state1,o,FB_Conveyor.Running,TRUE
test2,state1,i,FB_Conveyor.Start,FALSE
test2,state1,i,FB_Conveyor.Speed,3
test2,state1,o,FB_Conveyor.Level,7
"""


def write_project(root: Path, config: str = TWO_TARGETS_TOML, *, plan: bool = False) -> Path:
    """Write the sample fake project under ``root``; returns the config path."""
    src = root / "src"
    src.mkdir(parents=True, exist_ok=True)
    (src / "conveyor.st").write_bytes(CONVEYOR_ST.encode("utf-8"))
    (src / "pump.st").write_bytes(PUMP_ST.encode("utf-8"))
    if plan:
        (root / "plans").mkdir(exist_ok=True)
        (root / "plans" / "conveyor.csv").write_text(PLAN_CSV, encoding="utf-8", newline="\n")
    config_path = root / "mt4plc.toml"
    config_path.write_text(config, encoding="utf-8", newline="\n")
    return config_path


def mark_live(root: Path, mutant_ids: Iterable[str] | None = None) -> None:
    """Record in ``root``'s session a run in which ``mutant_ids`` (default: every mutant) survived.

    ``verify plcverif`` analyses live mutants (and stale equivalents); this stands in for a run of
    the test suite.
    """
    path = root / ".mt4plc" / "session.json"
    session = session_from_json(json.loads(path.read_text(encoding="utf-8")))
    chosen = [m.id for m in session.mutants] if mutant_ids is None else list(mutant_ids)
    run = RunRecord(
        id=f"r{len(session.runs) + 1:04d}",
        source_hash="sha256:none",
        # A part with no target counts for every target (as a migrated schema 1 result does).
        results={i: MutantResult(MutantStatus.LIVE, by_target=(LIVE_ANYWHERE,)) for i in chosen},
    )
    text = json.dumps(session_to_json(session.with_run(run)), indent=2) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def exact(message: str) -> str:
    """A ``pytest.raises(match=...)`` pattern that accepts exactly ``message``."""
    return f"^{re.escape(message)}$"
