"""init -> check -> mutants generate -> run -> report on the fake platform, with and without a plan.

The numbers are worked out by hand in tests/support.py. The report snapshots (syrupy) pin the full
JSON and text output; every snapshot change is listed in the phase report for review.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from syrupy.filters import props

from mt4plc.plans import TestPlan, read_csv
from tests.support import PLAN_CSV, PLAN_TOML, PUMP_ST, HtmlSnapshot, write_project

if TYPE_CHECKING:
    from syrupy.assertion import SnapshotAssertion

    from tests.conftest import Cli

REPO = Path(__file__).resolve().parents[2]


def _pipeline(cli: Cli, config: str) -> None:
    for argv in (["init"], ["check"], ["mutants", "generate"], ["run"]):
        result = cli(*argv, "--config", config)
        assert result.code == 0, result.err


# The report holds the time it was made and the age of each run (the CLI uses the real clock).
TIMES = props("generated_at", "started_at", "age_s")
_AGE = re.compile(r"(?:<|&lt;)?\d+ (?:min|h|d) ago")  # "<1 min" is "&lt;1 min" in HTML
_GENERATED = re.compile(r"generated \d{4}-\d\d-\d\dT[\d:]+[+-]\d\d:\d\d")


def _untimed(text: str) -> str:
    return _GENERATED.sub("generated <time>", _AGE.sub("<age> ago", text))


def test_pipeline_without_a_plan(cli: Cli, tmp_path: Path, snapshot: SnapshotAssertion) -> None:
    config = str(write_project(tmp_path))
    _pipeline(cli, config)
    report = cli("report", "--json", "--config", config).json()
    assert report["project"]["score"] == 0.8
    # Each target is scored on its own verdicts (phase 6): TS_Conveyor kills LINE10's 4 mutants
    # but not Fn_Scale's 2 (TS_Pump does); FB_Pump: 4 dead (Fn_Scale's 2, line 8's 2), 2 live.
    assert [(t["fb"], t["score"]) for t in report["targets"]] == [
        ("FB_Conveyor", pytest.approx(4 / 6)),
        ("FB_Pump", pytest.approx(4 / 6)),
    ]
    assert report == snapshot(name="json", exclude=TIMES)
    assert _untimed(cli("report", "--config", config).out) == snapshot(name="text")
    html = cli("report", "--html", "--config", config).out
    assert _untimed(html) == snapshot(name="html", extension_class=HtmlSnapshot)


def test_pipeline_with_a_plan(cli: Cli, tmp_path: Path, snapshot: SnapshotAssertion) -> None:
    config = str(write_project(tmp_path, PLAN_TOML, plan=True))
    _pipeline(cli, config)
    report = cli("report", "--json", "--config", config).json()
    assert (report["project"]["dead"], report["project"]["live"]) == (4, 2)
    assert report["project"]["compile_error"] == 2
    plan = TestPlan(read_csv(PLAN_CSV))
    killed = [m for m in report["mutants"] if m["status"] == "dead"]
    assert len(killed) == 4
    for mutant in killed:
        assert mutant["killing_tests"] == [f"TS_FB_Conveyor_{plan.short_id}.Test_test1"]
        assert mutant["plan_cases"] == [f"{plan.id}#test1"]
    assert report["targets"][0]["tests"] == "plan:plans/conveyor.csv"
    assert report == snapshot(name="json", exclude=TIMES)
    assert _untimed(cli("report", "--config", config).out) == snapshot(name="text")


def test_stale_verdicts_and_rechecks(cli: Cli, tmp_path: Path) -> None:
    config = str(write_project(tmp_path))
    _pipeline(cli, config)
    pump = tmp_path / "src" / "pump.st"
    pump.write_text(PUMP_ST.replace("Demand - 1", "Demand - 2"), encoding="utf-8", newline="\n")
    # Mutation work needs a new check of the changed sources.
    assert cli("run", "--status", "stale", "--config", config).code == 2
    assert cli("check", "--config", config).code == 0
    stale = cli("mutants", "list", "--status", "stale", "--json", "--config", config).json()
    # FB_Pump's 4 mutants and the 2 Fn_Scale mutants TS_Pump evaluated (FB under test changed).
    assert len(stale) == 6
    current = cli("report", "--json", "--config", config).json()
    assert (current["project"]["stale"], current["project"]["score"]) == (6, 1.0)
    last = cli("report", "--json", "--scores", "last-known", "--config", config).json()
    assert last["project"]["score"] == 0.8
    rerun = cli("run", "--status", "stale", "--json", "--config", config).json()
    assert rerun["run"] == "r0002"
    assert rerun["mutant_count"] == 6
    after = cli("mutants", "list", "--status", "stale", "--json", "--config", config).json()
    assert after == []
    # A single-mutant recheck, then an exclusion that leaves the scores.
    live = cli("mutants", "list", "--status", "live", "--json", "--config", config).json()
    assert len(live) == 2
    one = cli("run", "--mutant", live[0]["id"], "--json", "--config", config).json()
    assert one["mutant_count"] == 1
    reason = "equivalent: Spare is never read"
    assert (
        cli("mutants", "exclude", live[0]["id"], "--reason", reason, "--config", config).code == 0
    )
    final = cli("report", "--json", "--config", config).json()
    assert (final["project"]["excluded"], final["project"]["live"]) == (1, 1)


def test_every_file_in_the_workspace_is_utf8_with_lf_endings(cli: Cli, tmp_path: Path) -> None:
    """The rule: text files mt4plc writes are strict UTF-8 and have no CR (plan: UTF-8, LF)."""
    config = str(write_project(tmp_path, PLAN_TOML, plan=True))
    plan = str(tmp_path / "plans" / "conveyor.csv")
    merged = str(tmp_path / "plans" / "merged.csv")
    for argv in (
        ["init"],
        ["check"],
        ["mutants", "generate"],
        ["plan", "import", plan, "--origin", "human"],
        ["plan", "merge", plan, plan, "-o", merged],
        ["plan", "render", plan],
        ["run"],
        ["report"],
    ):
        result = cli(*argv, "--config", config)
        assert result.code == 0, (argv, result.err)
    files = sorted(path for path in tmp_path.rglob("*") if path.is_file())
    written = {path.relative_to(tmp_path).parts[0] for path in files}
    assert ".mt4plc" in written
    assert (tmp_path / "plans" / "merged.csv").is_file()
    for path in files:
        relative = path.relative_to(tmp_path)
        raw = path.read_bytes()
        raw.decode("utf-8", errors="strict")
        # Sources keep the user's line endings (conveyor.st is CRLF on purpose), and so do the
        # mutated working copies of them; every other file is written by mt4plc: LF only.
        if relative.parts[0] == "src" or relative.parts[:2] == (".mt4plc", "work"):
            continue
        assert b"\r" not in raw, f"{relative} contains CR"


def _module(*argv: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(REPO / "src")}
    return subprocess.run(
        [sys.executable, "-m", "mt4plc", *argv],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_python_m_mt4plc_matiec_exits_5(tmp_path: Path) -> None:
    (tmp_path / "mt4plc.toml").write_text('[project]\nplatform = "matiec"\n', encoding="utf-8")
    result = _module("init", cwd=tmp_path)
    assert result.returncode == 5
    assert result.stderr == (
        "mt4plc: error: MatIEC projects are not supported yet (planned for release 2).\n"
    )
    assert result.stdout == ""


def test_python_m_mt4plc_does_not_know_the_fake_platform(tmp_path: Path) -> None:
    write_project(tmp_path)
    result = _module("init", "--json", cwd=tmp_path)
    assert result.returncode == 2
    assert "unknown platform 'fake'; valid platforms: codesys" in result.stdout
