"""cli/main.py: output channels, --json, --json-events and exit codes (plan §3.6, §3.8)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from mt4plc.app.events import LOG, MUTANT_RESULT, STAGE_FINISHED, STAGE_STARTED, Event
from mt4plc.cli.main import build_parser, event_text
from tests.support import PUMP_ST, write_project

if TYPE_CHECKING:
    from pathlib import Path

    from tests.conftest import Cli

MATIEC = "MatIEC projects are not supported yet (planned for release 2)."


@pytest.fixture
def config(tmp_path: Path) -> str:
    return str(write_project(tmp_path))


def _ready(cli: Cli, config: str) -> None:
    for argv in (["init"], ["check"], ["mutants", "generate"]):
        assert cli(*argv, "--config", config).code == 0


# ====================================================================== exit codes


def test_no_command_is_a_usage_error(cli: Cli, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli().code == 2
    assert "COMMAND" in capsys.readouterr().err


def test_help_exits_0(cli: Cli, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli("--help").code == 0
    out = capsys.readouterr().out
    for command in ("init", "check", "mutants", "plan", "run", "verify", "report"):
        assert command in out


def test_matiec_exits_5_with_the_exact_message(cli: Cli, tmp_path: Path) -> None:
    config = tmp_path / "mt4plc.toml"
    # Valid TOML, but every other rule is broken: no path, unknown key, empty target.
    config.write_text(
        '[project]\nplatform = "matiec"\nnonsense = 1\n\n[[target]]\n\n[codesys]\n',
        encoding="utf-8",
    )
    result = cli("init", "--config", str(config))
    assert result.code == 5
    assert result.err == f"mt4plc: error: {MATIEC}\n"
    assert result.out == ""


def test_matiec_with_json(cli: Cli, tmp_path: Path) -> None:
    config = tmp_path / "mt4plc.toml"
    config.write_text('[project]\nplatform = "matiec"\n', encoding="utf-8")
    result = cli("check", "--json", "--config", str(config))
    assert result.code == 5
    assert result.json() == {"error": {"message": MATIEC, "exit_code": 5}}


def test_config_errors_exit_2(cli: Cli, tmp_path: Path) -> None:
    missing = cli("init", "--config", str(tmp_path / "nope.toml"))
    assert missing.code == 2
    assert missing.err.startswith("mt4plc: error: ")
    bad = tmp_path / "mt4plc.toml"
    bad.write_text('[project]\nplatform = "nope"\npath = "src"\n', encoding="utf-8")
    result = cli("init", "--config", str(bad))
    assert result.code == 2
    assert "unknown platform 'nope'; valid platforms: codesys, fake" in result.err


def test_mutation_work_before_a_check_exits_2(cli: Cli, config: str) -> None:
    assert cli("init", "--config", config).code == 0
    result = cli("mutants", "generate", "--config", config)
    assert result.code == 2
    assert "run `mt4plc check` first" in result.err


def test_a_failed_baseline_exits_3(cli: Cli, config: str, tmp_path: Path) -> None:
    pump = tmp_path / "src" / "pump.st"
    pump.write_text(PUMP_ST.replace("TEST Test_On", "BASELINE FAIL;\nTEST Test_On"), "utf-8")
    assert cli("init", "--config", config).code == 0
    result = cli("check", "--config", config)
    assert result.code == 3
    assert "the baseline failed" in result.err


def test_a_busy_run_lock_exits_4(cli: Cli, config: str, tmp_path: Path) -> None:
    import os
    import socket

    assert cli("init", "--config", config).code == 0
    lock = tmp_path / ".mt4plc" / "run.lock"
    holder = {"pid": os.getpid(), "command": "run", "started_at": "t", "host": socket.gethostname()}
    lock.write_text(json.dumps(holder), encoding="utf-8")
    result = cli("check", "--config", config)
    assert result.code == 4
    assert "another run holds" in result.err


def test_codesys_stages_are_not_implemented_yet_exit_4(cli: Cli, tmp_path: Path) -> None:
    config = tmp_path / "mt4plc.toml"
    config.write_text(
        '[project]\nplatform = "codesys"\npath = "p.project"\n\n[[target]]\nfb = "FB"\n'
        'test = "TS"\n\n[codesys]\ngateway = "g"\ndevice = "d"\n',
        encoding="utf-8",
    )
    result = cli("init", "--config", str(config))
    assert result.code == 4
    assert "mt4plc: error: not implemented yet: " in result.err


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["verify", "plcverif"], "phase 5"),
        (["report", "--html"], "phase 6"),
        (["run", "--plan", "sha256:ab"], "phase 3"),
    ],
)
def test_later_phases_exit_2(cli: Cli, config: str, argv: list[str], message: str) -> None:
    _ready(cli, config)
    result = cli(*argv, "--config", config)
    assert result.code == 2
    assert message in result.err


# ====================================================================== output channels


def test_text_mode_puts_results_on_stdout_and_events_on_stderr(cli: Cli, config: str) -> None:
    result = cli("init", "--config", config)
    assert result.out.startswith("config ok: fake project ")
    assert "targets: FB_Conveyor, FB_Pump\n" in result.out
    assert "session created: " in result.out
    assert result.err.startswith("... validate\ndone validate (")
    again = cli("init", "--config", config)
    assert "session kept: " in again.out


def test_json_mode_prints_one_document_and_nothing_else(cli: Cli, config: str) -> None:
    assert cli("init", "--config", config).code == 0
    result = cli("check", "--json", "--config", config)
    assert result.code == 0
    data = result.json()
    assert isinstance(data, dict)
    assert data["ok"] is True
    assert data["baseline_ok"] is True
    assert data["cached"] is False
    assert "... check FB_Conveyor" in result.err


def test_json_events_streams_events_then_the_result(cli: Cli, config: str) -> None:
    _ready(cli, config)
    result = cli("run", "--json-events", "--pou", "FB_Pump", "--config", config)
    assert result.code == 0
    lines = result.json_lines()
    kinds = [line["event"] for line in lines]
    assert kinds[-1] == "result"
    assert kinds.count("mutant_result") == 4
    assert {"stage_started", "stage_finished"} <= set(kinds)
    final = lines[-1]["result"]
    assert isinstance(final, dict)
    assert final["counts"] == {"dead": 2, "live": 2}
    assert result.err == ""


def test_json_events_error_line(cli: Cli, config: str) -> None:
    result = cli("check", "--json-events", "--config", config)
    assert result.code == 2
    last = result.json_lines()[-1]
    assert last["event"] == "error"
    assert last["exit_code"] == 2
    assert "run `mt4plc init` first" in str(last["message"])
    assert "mt4plc: error: " in result.err


# ====================================================================== commands


def test_check_text(cli: Cli, config: str) -> None:
    assert cli("init", "--config", config).code == 0
    first = cli("check", "--config", config)
    assert first.out == "check ok: baseline passed, 5 objects\n"
    assert cli("check", "--config", config).out == "check ok (cached): baseline passed, 5 objects\n"


def test_check_without_baseline(cli: Cli, config: str) -> None:
    assert cli("init", "--config", config).code == 0
    result = cli("check", "--no-baseline", "--config", config)
    assert result.out == "check ok: baseline skipped, 5 objects\n"


def test_generate_text(cli: Cli, config: str) -> None:
    assert cli("init", "--config", config).code == 0
    assert cli("check", "--config", config).code == 0
    result = cli("mutants", "generate", "--config", config)
    assert result.out == "12 new mutants, 12 in total (FB_Conveyor 8, FB_Pump 6)\n"
    one = cli("mutants", "generate", "--target", "FB_Pump", "--json", "--config", config)
    assert one.json() == {"added": 0, "total": 12, "per_target": {"FB_Pump": 6}}


def test_list_text_and_json(cli: Cli, config: str, tmp_path: Path) -> None:
    _ready(cli, config)
    result = cli("mutants", "list", "--pou", "FB_Pump", "--operator", "ROR", "--with-source",
                 "--config", config)  # fmt: skip
    lines = result.out.splitlines()
    assert lines[0].endswith(" FB_Pump:8:24 ROR >= -> > never-run")
    assert lines[1] == "    - On := Fn_Scale(Demand) >= 10;"
    assert lines[2] == "    + On := Fn_Scale(Demand) > 10;"
    assert lines[-1] == "2 mutants"
    listed = cli("mutants", "list", "--json", "--config", config).json()
    assert isinstance(listed, list)
    assert len(listed) == 12
    ids_file = tmp_path / "ids.txt"
    ids_file.write_text(f"{listed[0]['id']}  # first\n{listed[1]['id']}\n", encoding="utf-8")
    picked = cli("mutants", "list", "--mutants-from", str(ids_file), "--json", "--config", config)
    assert [row["id"] for row in picked.json()] == [listed[0]["id"], listed[1]["id"]]
    missing = cli("mutants", "list", "--mutants-from", str(tmp_path / "x"), "--config", config)
    assert missing.code == 2
    assert "cannot read" in missing.err


def test_status_choices_are_checked_by_the_parser(cli: Cli, config: str) -> None:
    assert cli("mutants", "list", "--status", "zombie", "--config", config).code == 2


def test_exclude(cli: Cli, config: str) -> None:
    _ready(cli, config)
    listed = cli("mutants", "list", "--json", "--config", config).json()
    target = listed[0]["id"]
    result = cli("mutants", "exclude", target, "--reason", " hangs ", "--json", "--config", config)
    assert result.json() == {"id": target, "excluded": {"reason": "hangs", "by": "user"}}
    text = cli("mutants", "list", "--mutant", target, "--config", config)
    assert text.out.splitlines()[0].endswith(" excluded")


def test_run_text(cli: Cli, config: str) -> None:
    _ready(cli, config)
    dry = cli("run", "--dry-run", "--target", "FB_Pump", "--config", config)
    assert dry.out.startswith("would run 6 mutants with FB_Pump (TS_Pump)\n  m_")
    run = cli("run", "--config", config)
    assert run.out == (
        "run r0001: 12 mutants (compile_error 2, dead 8, live 2) with "
        "FB_Conveyor (TS_Conveyor), FB_Pump (TS_Pump)\n"
    )
    none = cli("run", "--status", "never-run", "--config", config)
    assert none.out == "no mutant matches the selection\n"
    assert cli("run", "--timeout", "abc", "--config", config).code == 2


def test_report_text_and_json(cli: Cli, config: str) -> None:
    _ready(cli, config)
    assert cli("run", "--config", config).code == 0
    text = cli("report", "--config", config).out
    assert text.splitlines()[0] == "mt4plc report (fake), scores: current"
    assert text.splitlines()[1].startswith("project: 12 mutants, 80.0 % | dead 8 | live 2 |")
    data = cli("report", "--json", "--scores", "last-known", "--config", config).json()
    assert isinstance(data, dict)
    assert data["scores"] == "last-known"


def test_plan_commands(cli: Cli, config: str, tmp_path: Path) -> None:
    from tests.support import PLAN_CSV

    assert cli("init", "--config", config).code == 0
    plan = tmp_path / "p.csv"
    plan.write_text(PLAN_CSV, encoding="utf-8", newline="\n")
    imported = cli("plan", "import", str(plan), "--origin", "plcverif:job-1", "--json",
                   "--config", config).json()  # fmt: skip
    assert isinstance(imported, dict)
    assert imported["path"] == "p.csv"
    assert imported["origin"] == {"source": "plcverif", "job": "job-1"}
    rendered = cli("plan", "render", str(imported["id"]), "--config", config)
    assert rendered.out.startswith(f"rendered plan {imported['id']}: .mt4plc/rendered/")
    out = tmp_path / "merged.csv"
    merged = cli("plan", "merge", str(plan), str(plan), "-o", str(out))
    assert merged.code == 0
    assert merged.out.startswith(f"wrote {out}: 6 rows, plan sha256:")


# ====================================================================== pieces


def test_event_text() -> None:
    assert event_text(Event(STAGE_STARTED, {"stage": "compile"})) == "... compile"
    finished = Event(STAGE_FINISHED, {"stage": "compile", "ok": True, "elapsed_s": 1.25})
    assert event_text(finished) == "done compile (1.2 s)"
    failed = Event(STAGE_FINISHED, {"stage": "run", "ok": False})
    assert event_text(failed) == "FAILED run"
    assert event_text(Event(MUTANT_RESULT, {"mutant": "m_1", "status": "dead"})) == "m_1: dead"
    assert event_text(Event(LOG, {"level": "info", "message": "hi"})) == "info: hi"
    assert event_text(Event("other", {"a": 1})) == 'other: {"a": 1}'


def test_every_command_takes_the_common_options() -> None:
    parser = build_parser()
    for argv in (
        ["init"],
        ["check"],
        ["mutants", "generate"],
        ["mutants", "list"],
        ["mutants", "exclude", "m_1", "--reason", "r"],
        ["plan", "import", "f"],
        ["plan", "merge", "a", "b", "-o", "c"],
        ["plan", "render", "p"],
        ["run"],
        ["verify", "plcverif"],
        ["report"],
    ):
        args = parser.parse_args([*argv, "--config", "x.toml", "--json", "--json-events"])
        assert (args.config, args.json, args.json_events) == ("x.toml", True, True)
    assert parser.parse_args(["init"]).config == "mt4plc.toml"
