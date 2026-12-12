"""cli/main.py: output channels, --json, --json-events and exit codes (plan §3.6, §3.8)."""

from __future__ import annotations

import dataclasses
import io
import json
import shutil
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from mt4plc.app.events import LOG, MUTANT_RESULT, STAGE_FINISHED, STAGE_STARTED, Event
from mt4plc.cli.main import build_parser, event_text, main
from tests.conftest import CliResult
from tests.platforms.fake import FAKE, FakeRunner
from tests.support import CONVEYOR_ST, PUMP_ST, mark_live, write_project

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from mt4plc.model import CheckRecord
    from mt4plc.platforms.base import Platform, Project, Suite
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


def test_codesys_check_without_the_tools_configured_exit_2(
    cli: Cli, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # init reads and validates R6 (phase 2); check needs c4-cli, named in the environment or a
    # dotenv file (phase 4). The copy is outside any repository, so only the environment counts.
    for key in ("MT4PLC_C4CLI", "MT4PLC_CODESYS35", "MT4PLC_PLC_SERVICE"):
        monkeypatch.delenv(key, raising=False)
    r6 = Path(__file__).parents[2] / "fixtures" / "reference" / "R6_handmade"
    root = Path(shutil.copytree(r6, tmp_path / "R6", ignore=shutil.ignore_patterns(".mt4plc")))
    config = str(root / "mt4plc.toml")
    assert cli("init", "--config", config).code == 0
    result = cli("check", "--config", config)
    assert result.code == 2
    assert "mt4plc: error: c4-cli (CODESYS 4 compiler): set MT4PLC_C4CLI" in result.err


def test_a_codesys_project_with_an_object_of_unknown_kind_exits_5(cli: Cli, tmp_path: Path) -> None:
    # Phase 4b (author decision 2026-12-10): CODESYS 4 has no ACTIONs; such a project is refused.
    r6 = Path(__file__).parents[2] / "fixtures" / "reference" / "R6_handmade"
    root = Path(shutil.copytree(r6, tmp_path / "R6", ignore=shutil.ignore_patterns(".mt4plc")))
    action = root / "R6_handmade.fbsdev" / "Application.iecapp^" / "FB_Valve.fb.st^" / "Step.act.st"
    action.write_text("ACTION Step\n", encoding="utf-8")
    result = cli("init", "--config", str(root / "mt4plc.toml"))
    assert result.code == 5
    assert "FAILED validate" in result.err  # the project is read when init validates
    assert "does not support: Application.iecapp^/FB_Valve.fb.st^/Step.act.st (supported:" in (
        result.err
    )
    assert result.out == ""


def test_check_of_a_codesys_project_with_a_gvl_exits_5_before_any_tool_is_needed(
    cli: Cli, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Author decision 2026-12-10: the CODESYS 3.5 build does not carry GVLs and non-alias DUTs
    # yet; init reads such a project, check refuses it (exit 5).
    for key in ("MT4PLC_C4CLI", "MT4PLC_CODESYS35", "MT4PLC_PLC_SERVICE"):
        monkeypatch.delenv(key, raising=False)
    r6 = Path(__file__).parents[2] / "fixtures" / "reference" / "R6_handmade"
    root = Path(shutil.copytree(r6, tmp_path / "R6", ignore=shutil.ignore_patterns(".mt4plc")))
    gvl = root / "R6_handmade.fbsdev" / "Application.iecapp^" / "Limits.gvl"
    gvl.write_bytes(b"NAMESPACE Limits\nVAR_GLOBAL\n    top : INT := 9;\nEND_VAR\nEND_NAMESPACE\n")
    config = str(root / "mt4plc.toml")
    assert cli("init", "--config", config).code == 0
    # mutants generate needs a passed check, so it is not reachable on such a project (TODO.md)
    generate = cli("mutants", "generate", "--config", config)
    assert generate.code == 2
    assert "run `mt4plc check` first" in generate.err
    result = cli("check", "--config", config)
    assert result.code == 5
    assert (
        "holds objects that the CODESYS 3.5 build does not carry yet: "
        "Application.iecapp^/Limits.gvl (GVLs *.gvl and DUTs *.enum, *.struct, *.union)"
    ) in result.err
    assert "MT4PLC_C4CLI" not in result.err
    assert result.out == ""


def test_verify_of_a_codesys_project_with_a_gvl_exits_5_before_plcverif_is_needed(
    cli: Cli, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Phase 4b code review (provisional): verify refuses what check and run refuse.
    for key in ("MT4PLC_PLCVERIF", "MT4PLC_NUSMV"):
        monkeypatch.delenv(key, raising=False)
    r6 = Path(__file__).parents[2] / "fixtures" / "reference" / "R6_handmade"
    root = Path(shutil.copytree(r6, tmp_path / "R6", ignore=shutil.ignore_patterns(".mt4plc")))
    struct = root / "R6_handmade.fbsdev" / "Application.iecapp^" / "Pair.struct"
    struct.write_bytes(b"TYPE Pair :\nSTRUCT\n    a : INT;\nEND_STRUCT\nEND_TYPE\n")
    config = str(root / "mt4plc.toml")
    assert cli("init", "--config", config).code == 0
    result = cli("verify", "plcverif", "--config", config)
    assert result.code == 5
    assert (
        "holds objects that the CODESYS 3.5 build does not carry yet: "
        "Application.iecapp^/Pair.struct (GVLs *.gvl and DUTs *.enum, *.struct, *.union); check, "
        "run and verify refuse such a project for now"
    ) in result.err
    assert result.out == ""


def test_a_codesys_project_folder_that_is_missing_exit_2(cli: Cli, tmp_path: Path) -> None:
    config = tmp_path / "mt4plc.toml"
    config.write_text(
        '[project]\nplatform = "codesys"\npath = "p.fbsdev"\n\n[[target]]\nfb = "FB"\n'
        'test = "TS"\n\n[codesys]\ngateway = "g"\ndevice = "d"\n',
        encoding="utf-8",
    )
    result = cli("init", "--config", str(config))
    assert result.code == 2
    assert "p.fbsdev: No such project folder" in result.err


def test_run_with_an_unknown_plan_exits_2(cli: Cli, config: str) -> None:
    _ready(cli, config)
    result = cli("run", "--plan", "sha256:ab", "--config", config)
    assert result.code == 2
    assert result.err == (
        "mt4plc: error: sha256:ab is neither a plan file nor the id of exactly one known plan\n"
    )


def test_run_with_a_plan(cli: Cli, config: str, tmp_path: Path) -> None:
    from tests.support import PLAN_CSV

    _ready(cli, config)
    (tmp_path / "p.csv").write_text(PLAN_CSV, encoding="utf-8", newline="\n")
    data = cli("run", "--plan", "p.csv", "--json", "--config", config).json()
    assert isinstance(data, dict)
    assert data["targets"] == {"FB_Conveyor": "TS_FB_Conveyor_807e84cf"}
    assert data["override"] == (
        "sha256:807e84cf8213fbc9be878ca9cf654f1877bff3eac7ffe32f8414be99cb46b5ee"
    )


def test_report_html(cli: Cli, config: str) -> None:
    _ready(cli, config)
    assert cli("run", "--config", config).code == 0
    result = cli("report", "--html", "--config", config)
    assert result.code == 0
    assert result.out.startswith("<!DOCTYPE html>\n")
    assert result.out.endswith("</html>\n")
    assert result.out.isascii()
    # --json wins over --html
    data = cli("report", "--html", "--json", "--config", config).json()
    assert isinstance(data, dict)
    assert data["schema"] == "mt4plc.report/1"


def test_verify_with_nothing_selected_exits_0(cli: Cli, config: str) -> None:
    _ready(cli, config)
    result = cli("verify", "plcverif", "--config", config)  # default --mutants live: none yet
    assert result.code == 0, result.err
    assert result.out == "no mutant matches --mutants live; nothing analysed\n"
    data = cli("verify", "plcverif", "--json", "--config", config).json()
    assert (data["analysis"], data["mutants"]) == (None, [])
    scoped = cli("verify", "plcverif", "--target", "FB_Pump", "--config", config)
    assert scoped.code == 0, scoped.err
    unknown = cli("verify", "plcverif", "--target", "FB_Nope", "--config", config)
    assert unknown.code == 2
    assert unknown.err == (
        "mt4plc: error: FB_Nope is not a target in mt4plc.toml (targets: FB_Conveyor, FB_Pump)\n"
    )


def test_verify_text_output(cli: Cli, config: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from mt4plc.app import verify
    from tests.unit.app.test_verify import Scripted

    monkeypatch.setattr(verify, "tool_from_env", lambda *_: Scripted())
    _ready(cli, config)
    mark_live(Path(config).parent)
    result = cli("verify", "plcverif", "--config", config)
    assert result.code == 0, result.err
    head, plan, details = result.out.splitlines()
    # counts: tests/unit/app/test_verify.py::test_verify_all_live_mutants
    assert head == (
        "plcverif analysis v0001 (NuSMV timeout 60 s): 12 mutants: "
        "1 equivalent, 7 counterexample, 4 nusmv_timeout"
    )
    assert plan.startswith("plan sha256:")
    assert plan.endswith(" for FB_Conveyor: 1 cases, not written (use --emit-plan)")
    assert details == "details: .mt4plc/work/v0001"


def test_verify_without_tool_paths_exits_4(
    cli: Cli, config: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MT4PLC_PLCVERIF", raising=False)
    monkeypatch.delenv("MT4PLC_NUSMV", raising=False)
    _ready(cli, config)
    mark_live(Path(config).parent)
    result = cli("verify", "plcverif", "--config", config)
    assert result.code == 4
    assert "MT4PLC_PLCVERIF is not set" in result.err


@pytest.mark.parametrize(
    "argv",
    [["--mutants", "some"], ["--mutants", "all"], ["--nusmv-timeout", "x"]],
)
def test_verify_option_errors_exit_2(cli: Cli, config: str, argv: list[str]) -> None:
    assert cli("verify", "plcverif", *argv, "--config", config).code == 2


def test_verify_options() -> None:
    args = build_parser().parse_args(["verify", "plcverif"])
    assert (args.mutants, args.nusmv_timeout, args.emit_plan) == ("live", 60, False)
    args = build_parser().parse_args(
        ["verify", "plcverif", "--mutants", "live", "--nusmv-timeout", "300", "--emit-plan"]
    )
    assert (args.mutants, args.nusmv_timeout, args.emit_plan) == ("live", 300, True)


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
    assert "... check\n" in result.err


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


def test_list_with_source_json_after_a_pou_is_gone(cli: Cli, config: str, tmp_path: Path) -> None:
    # Review finding 9: no traceback; the rows of the removed POU have null source lines.
    _ready(cli, config)
    without_scale = CONVEYOR_ST.split("\r\n\r\nFUNCTION Fn_Scale")[0] + "\r\n"
    (tmp_path / "src" / "conveyor.st").write_bytes(without_scale.encode("utf-8"))
    result = cli("mutants", "list", "--pou", "Fn_Scale", "--with-source", "--json",
                 "--config", config)  # fmt: skip
    assert result.code == 0
    rows = result.json()
    assert [(row["pou"], row["source"], row["mutated"]) for row in rows] == [
        ("Fn_Scale", None, None)
    ] * 2


class _Crash(FakeRunner):
    def check(
        self,
        suites: Sequence[Suite],
        project: Project,
        *,
        baseline: bool = True,
        timeout_s: float | None = None,
    ) -> CheckRecord:
        raise RuntimeError("boom")


@pytest.fixture
def crashing_cli(platforms: Mapping[str, Platform]) -> Cli:
    crashing = {**platforms, "fake": dataclasses.replace(FAKE, runner=_Crash())}

    def run(*argv: str) -> CliResult:
        out, err = io.StringIO(), io.StringIO()
        code = main(list(argv), platforms=crashing, stdout=out, stderr=err)
        return CliResult(code, out.getvalue(), err.getvalue())

    return run


def test_an_unexpected_error_exits_4_without_breaking_json(crashing_cli: Cli, config: str) -> None:
    # Review finding 9: an exception that is not an Mt4plcError (a bug, or a platform failing in
    # an unforeseen way) is a tool failure (exit 4), and --json still prints one JSON document.
    assert crashing_cli("init", "--config", config).code == 0
    message = "unexpected error: RuntimeError: boom"
    as_json = crashing_cli("check", "--json", "--config", config)
    assert as_json.code == 4
    assert as_json.json() == {"error": {"message": message, "exit_code": 4}}
    assert f"mt4plc: error: {message}\n" in as_json.err
    events = crashing_cli("check", "--json-events", "--config", config)
    assert events.code == 4
    assert events.json_lines()[-1] == {"event": "error", "message": message, "exit_code": 4}
    text = crashing_cli("check", "--config", config)
    assert text.code == 4
    assert text.out == ""
    assert f"mt4plc: error: {message}\n" in text.err
    assert text.err.endswith("RuntimeError: boom\n")  # the traceback, for a bug report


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


def test_run_refuses_a_timeout_that_is_not_positive(cli: Cli, config: str) -> None:
    _ready(cli, config)
    refused = cli("run", "--timeout", "0", "--config", config)
    assert refused.code == 2
    assert "mt4plc: error: --timeout must be a positive number of seconds, not 0.0" in refused.err
    assert refused.out == ""


def test_check_refuses_a_timeout_that_is_not_positive(cli: Cli, config: str) -> None:
    assert cli("init", "--config", config).code == 0
    refused = cli("check", "--timeout", "-5", "--config", config)
    assert refused.code == 2
    assert "mt4plc: error: --timeout must be a positive number of seconds, not -5.0" in refused.err
    assert refused.out == ""


def test_check_takes_a_timeout(cli: Cli, config: str) -> None:
    assert cli("init", "--config", config).code == 0
    result = cli("check", "--timeout", "90.5", "--config", config)
    assert result.code == 0
    assert result.out.startswith("check ok: baseline passed")


def test_report_text_and_json(cli: Cli, config: str) -> None:
    _ready(cli, config)
    assert cli("run", "--config", config).code == 0
    text = cli("report", "--config", config).out
    assert text.splitlines()[0] == "mt4plc report (fake), scores: current, targets: all"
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
    assert merged.out.startswith(f"wrote {out}: 2 cases, 6 rows, plan sha256:")
    plan_id = str(imported["id"])
    assert merged.out.endswith(f"\nimport it with --origin merge:{plan_id}\n")
    as_json = cli("plan", "merge", str(plan), str(plan), str(plan), "-o", str(out), "--json").json()
    assert as_json == {
        "id": plan_id,
        "rows": 6,
        "cases": 2,
        "output": str(out),
        "origin": {"source": "merge", "plans": plan_id},
    }


def test_plan_merge_into_a_missing_folder_exits_2(cli: Cli, tmp_path: Path) -> None:
    from tests.support import PLAN_CSV

    plan = tmp_path / "p.csv"
    plan.write_text(PLAN_CSV, encoding="utf-8", newline="\n")
    out = tmp_path / "missing" / "m.csv"
    result = cli("plan", "merge", str(plan), str(plan), "-o", str(out))
    assert result.code == 2
    assert f"cannot write {out}" in result.err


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
        ["plan", "merge", "a", "b", "c", "d", "-o", "e"],
        ["plan", "render", "p"],
        ["run"],
        ["verify", "plcverif"],
        ["report"],
    ):
        args = parser.parse_args([*argv, "--config", "x.toml", "--json", "--json-events"])
        assert (args.config, args.json, args.json_events) == ("x.toml", True, True)
    assert parser.parse_args(["init"]).config == "mt4plc.toml"
