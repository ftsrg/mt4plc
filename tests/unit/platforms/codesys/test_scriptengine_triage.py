"""Clean-room tests of the scriptengine's mutation triage clauses S-T1 to S-T7.

docs/contracts/codesys-scriptengine.md, "Mutation triage clauses (phase 4)". The expected texts
are the contract's; the process tests use the stand-in of ``test_scriptengine.py`` (``.cmd`` on
Windows, ``#!/bin/sh`` on POSIX, clause S-T7).
"""

from __future__ import annotations

import ast
import contextlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from mt4plc.platforms.codesys import scriptengine
from mt4plc.platforms.codesys.conversion import Codesys4AccessorSource
from mt4plc.platforms.codesys.scriptengine import (
    Codesys35Adapter,
    CodesysCampaignResultMissing,
    ScriptBuilder,
)
from tests.unit.platforms.codesys.test_scriptengine import (
    AMBIGUOUS,
    DUMP,
    RECORDING,
    FakeRunScript,
    _adapter,
    _env,
    _object,
    _record,
    _stand_in,
    _wait_dead,
)

# ----------------------------------------------------------------------------- S-T1 error texts


def _message(error: pytest.ExceptionInfo[Any]) -> str:
    return str(error.value)


class TestExactErrorTexts:
    """Tested with `==`: a substring match also accepts a longer text."""

    def _materialize(self, **overrides: Any) -> str:
        args: dict[str, Any] = {
            "project_path": "p.project",
            "conversion_log_path": "c.log",
            "device_name": "Dev",
            "device_type": 4096,
            "device_id": "0000 0004",
            "device_version": "3.5.21.50",
            "library_ids": [],
            "library_placeholders": [],
            "task_groups": [],
            "objects": [],
        }
        args.update(overrides)
        return ScriptBuilder().build_materialize_project_script(**args)

    @pytest.mark.parametrize(
        ("field", "text"),
        [
            ("project_path", "A project path is required"),
            ("conversion_log_path", "A conversion log path is required"),
        ],
    )
    def test_materialize(self, field: str, text: str) -> None:
        with pytest.raises(ValueError, match=r".") as error:
            self._materialize(**{field: ""})
        assert _message(error) == text

    @pytest.mark.parametrize(
        ("args", "text"),
        [
            (("", "m", "i"), "A project path is required"),
            (("p", "", "i"), "A messages path is required"),
            (("p", "m", ""), "An inventory path is required"),
        ],
    )
    def test_validate_build(self, args: tuple[str, str, str], text: str) -> None:
        with pytest.raises(ValueError, match=r".") as error:
            ScriptBuilder().build_validate_build_script(*args)
        assert _message(error) == text

    @pytest.mark.parametrize(
        ("overrides", "text"),
        [
            ({"proj_path": ""}, "A project path is required"),
            ({"result_path": ""}, "A result path is required"),
            ({"remote_result_path": ""}, "A remote result path is required"),
            ({"harnesses": [{"no": "name"}]}, "Each campaign harness must provide a name"),
        ],
    )
    def test_campaign(self, overrides: dict[str, Any], text: str) -> None:
        args: dict[str, Any] = {
            "proj_path": "p.project",
            "harnesses": ["TS_Shadow"],
            "gateway_name": "GW",
            "device_address": "0001",
            "result_path": "r.xml",
            "remote_result_path": "remote.xml",
        }
        args.update(overrides)
        with pytest.raises(ValueError, match=r".") as error:
            ScriptBuilder().build_run_campaign_script(**args)
        assert _message(error) == text

    def test_no_harnesses(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        project = tmp_path / "p.project"
        project.write_text("x", encoding="utf-8")
        with pytest.raises(ValueError, match=r".") as error:
            _adapter(monkeypatch, FakeRunScript()).run_campaign_in_project(
                str(project), [], "GW", "0001", str(tmp_path / "r.xml")
            )
        assert _message(error) == "No campaign harnesses supplied"

    def test_a_missing_project(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        project = str(tmp_path / "missing.project")
        with pytest.raises(FileNotFoundError) as error:
            _adapter(monkeypatch, FakeRunScript()).run_campaign_in_project(
                project, ["TS_A"], "GW", "0001", str(tmp_path / "r.xml")
            )
        assert _message(error) == f"CODESYS project not found: {project}"

    def test_a_missing_report(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        project = tmp_path / "p.project"
        project.write_text("x", encoding="utf-8")
        with pytest.raises(CodesysCampaignResultMissing) as error:
            _adapter(monkeypatch, FakeRunScript()).run_campaign_in_project(
                str(project), ["TS_A"], "GW", "0001", str(tmp_path / "r.xml")
            )
        assert _message(error) == (
            "CODESYS campaign produced no fresh CoUnit result report. The PLC report was deleted "
            "before execution; inspect the campaign log and runtime messages."
        )

    def test_a_build_without_a_messages_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        messages = str(tmp_path / "msgs.log")
        with pytest.raises(FileNotFoundError) as error:
            _adapter(monkeypatch, FakeRunScript()).validate_project_build(
                str(tmp_path / "p.project"), messages, str(tmp_path / "inv.txt")
            )
        assert (
            _message(error) == f"CODESYS build validation did not produce message log: {messages}"
        )


# ----------------------------------------------------------------------------- S-T2 credentials

CREDENTIALS_BLOCK = (
    "online.set_specific_credentials(\n"
    "    online_device.device,\n"
    "    os.environ['MT4PLC_CODESYS_USER'],\n"
    "    os.environ.get('MT4PLC_CODESYS_PASSWORD'),\n"
    ")\n"
)


def _campaign(**overrides: Any) -> str:
    args: dict[str, Any] = {
        "proj_path": "p.project",
        "harnesses": ["TS_Shadow"],
        "gateway_name": "GW",
        "device_address": "0001",
    }
    args.update(overrides)
    return ScriptBuilder().build_run_campaign_script(**args)


class TestCredentialsBlock:
    def test_the_default_is_with_credentials_and_holds_exactly_the_block(self) -> None:
        script = _campaign()
        assert script.count(CREDENTIALS_BLOCK) == 1
        assert _campaign(with_credentials=True) == script

    def test_without_credentials_the_script_is_the_same_with_the_block_removed(self) -> None:
        with_credentials = _campaign(with_credentials=True)
        without = _campaign(with_credentials=False)
        assert without == with_credentials.replace(CREDENTIALS_BLOCK, "")
        assert "set_specific_credentials" not in without
        assert "__CREDENTIALS_BLOCK__" not in with_credentials
        assert "__CREDENTIALS_BLOCK__" not in without

    @pytest.mark.parametrize("flag", [True, False])
    def test_run_campaign_in_project_passes_the_flag_on(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flag: bool
    ) -> None:
        project = tmp_path / "p.project"
        project.write_text("x", encoding="utf-8")
        result = tmp_path / "r.xml"

        def effect(call: dict[str, Any]) -> None:
            result.write_text('<testsuites tests="0" errors="0" />', encoding="utf-8")

        fake = FakeRunScript(effect)
        _adapter(monkeypatch, fake).run_campaign_in_project(
            str(project), ["TS_A"], "GW", "0001", str(result), with_credentials=flag
        )
        assert (CREDENTIALS_BLOCK in fake.calls[0]["script_content"]) is flag

    def test_run_campaign_in_project_defaults_to_with_credentials(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        project = tmp_path / "p.project"
        project.write_text("x", encoding="utf-8")
        result = tmp_path / "r.xml"

        def effect(call: dict[str, Any]) -> None:
            result.write_text('<testsuites tests="0" errors="0" />', encoding="utf-8")

        fake = FakeRunScript(effect)
        _adapter(monkeypatch, fake).run_campaign_in_project(
            str(project), ["TS_A"], "GW", "0001", str(result)
        )
        assert CREDENTIALS_BLOCK in fake.calls[0]["script_content"]


# ----------------------------------------------------------------------------- S-T3 report path


def test_the_default_report_path() -> None:
    script = _campaign()
    assert "'coUnit_xunit_testresults.xml'" in script
    assert "'coUnit_xunit_testresults.xml.codesys.log'" in script


# ----------------------------------------------------------------------------- S-T4 payload keys


def _object_dicts(script: str) -> list[dict[str, ast.expr]]:
    """The dict literals of the script that describe an object (they have `name` and `kind`)."""
    found: list[dict[str, ast.expr]] = []
    for node in ast.walk(ast.parse(script)):
        if not isinstance(node, ast.Dict):
            continue
        keys: dict[str, ast.expr] = {}
        for key, value in zip(node.keys, node.values, strict=True):
            if isinstance(key, ast.Constant) and isinstance(key.value, str):
                keys[key.value] = value
        if {"name", "kind"} <= set(keys):
            found.append(keys)
    return found


OBJECT_KEYS = {
    "name",
    "kind",
    "parent",
    "folder",
    "declaration",
    "implementation",
    "base_type",
    "return_type",
    "accessors",
}


class TestObjectPayloadKeys:
    def _script(self) -> str:
        from dataclasses import replace

        function = _object(
            "Fn_Obj", "fn", "FUNCTION Fn_Obj : INT", "Fn_Obj := 1;", return_type="INT"
        )
        function = replace(function, source=replace(function.source, folder_path=("A", "B")))
        prop = _object(
            "Prop_Obj",
            "prop",
            "PROPERTY Prop_Obj : BOOL",
            "",
            accessors=(
                Codesys4AccessorSource("GET", "PROPERTY Prop_Obj : BOOL", "GET_IMPL"),
                Codesys4AccessorSource("SET", "PROPERTY Prop_Obj : BOOL", "SET_IMPL"),
            ),
        )
        from tests.unit.platforms.codesys.test_scriptengine import _materialize

        return _materialize(ScriptBuilder(), [function, prop])

    def test_every_object_is_a_dict_with_exactly_these_keys(self) -> None:
        objects = _object_dicts(self._script())
        assert len(objects) == 2
        for keys in objects:
            assert set(keys) == OBJECT_KEYS

    def test_a_function_in_a_folder_with_a_return_type(self) -> None:
        script = self._script()
        assert "'folder': ['A', 'B']" in script
        assert "'return_type': 'INT'" in script

    def test_the_accessors_are_dicts_with_exactly_name_declaration_and_implementation(self) -> None:
        script = self._script()
        prop = next(o for o in _object_dicts(script) if ast.literal_eval(o["name"]) == "Prop_Obj")
        accessors = ast.literal_eval(prop["accessors"])
        assert [set(a) for a in accessors] == [{"name", "declaration", "implementation"}] * 2
        assert [a["name"] for a in accessors] == ["GET", "SET"]
        assert [a["implementation"] for a in accessors] == ["GET_IMPL", "SET_IMPL"]
        assert all(a["declaration"] == "PROPERTY Prop_Obj : BOOL" for a in accessors)
        assert "'name': 'GET'" in script

    def test_the_values_of_the_other_keys(self) -> None:
        function = next(
            o for o in _object_dicts(self._script()) if ast.literal_eval(o["name"]) == "Fn_Obj"
        )
        values = {k: ast.literal_eval(v) for k, v in function.items()}
        assert values["kind"] == "fn"
        assert values["parent"] is None
        assert values["declaration"] == "FUNCTION Fn_Obj : INT"
        assert values["implementation"] == "Fn_Obj := 1;"
        assert values["base_type"] is None
        assert values["accessors"] == []


# ----------------------------------------------------------------------------- S-T5 recovered build


class TestRecoveredBuildText:
    def _recover(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        output: str,
    ) -> tuple[str, str]:
        messages = tmp_path / "msgs.log"
        error_text = (
            f"CODESYS script failed with exit code 1. CODESYS output:\n{output}\n{AMBIGUOUS}"
        )

        def effect(call: dict[str, Any]) -> None:
            messages.write_bytes(DUMP.encode("utf-8"))
            raise RuntimeError(error_text)

        _adapter(monkeypatch, FakeRunScript(effect)).validate_project_build(
            str(tmp_path / "p.project"), str(messages), str(tmp_path / "inv.txt")
        )
        return messages.read_bytes().decode("utf-8").replace("\r\n", "\n"), error_text

    def test_the_exact_appended_text(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        text, error_text = self._recover(
            tmp_path, monkeypatch, "Build complete -- 0 errors, 0 warnings"
        )
        assert text == (
            DUMP
            + "\nCODESYS PROCESS OUTPUT\n"
            + error_text
            + "\n\nBUILD RESULT\nPASSED\nCompiler output confirmed 0 errors; the headless Script "
            "Engine did not expose build messages.\n"
        )

    def test_a_compile_complete_line_is_accepted_as_well(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        text, _ = self._recover(tmp_path, monkeypatch, "Compile complete -- 0 errors")
        assert text.endswith(
            "BUILD RESULT\nPASSED\nCompiler output confirmed 0 errors; the "
            "headless Script Engine did not expose build messages.\n"
        )

    def test_a_non_ascii_error_text_is_kept_as_utf8(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        text, error_text = self._recover(
            tmp_path, monkeypatch, "Build complete -- 0 errors - Prüfung ✓"
        )
        assert "Prüfung ✓" in error_text
        assert "\nCODESYS PROCESS OUTPUT\n" + error_text + "\n\nBUILD RESULT\n" in text

    def test_the_file_is_appended_to_not_replaced(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        text, _ = self._recover(tmp_path, monkeypatch, "Build complete -- 0 errors")
        assert text.startswith(DUMP)


# ----------------------------------------------------------------------------- S-T6 _Drain


def _spawn(code: str, *args: str) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [sys.executable, "-c", code, *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def _kill_pid(pid: int) -> None:
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(pid)],
            capture_output=True,
            check=False,
        )
    else:
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, 9)


class TestDrain:
    """`_Drain(process).collect()` returns the streams' full texts and gives up on a reader after
    at most `JOIN_SECONDS`, even when a grandchild keeps a pipe open."""

    CHUNKS = (
        "import sys, time\n"
        "out, err = sys.stdout.buffer, sys.stderr.buffer\n"
        "for part in (b'a' * 5000, b'b' * 7000, b'line1\\nline2\\n', b'c' * 20000, b'end'):\n"
        "    out.write(part); out.flush(); time.sleep(0.02)\n"
        "for part in (b'x' * 9000, b'y' * 1, b'z' * 8192 + b'!'):\n"
        "    err.write(part); err.flush(); time.sleep(0.02)\n"
    )

    def test_the_full_texts_are_returned_unchanged_without_separators(self) -> None:
        process = _spawn(self.CHUNKS)
        drain = scriptengine._Drain(process)
        process.wait(timeout=60)
        stdout, stderr = drain.collect()
        assert stdout == "a" * 5000 + "b" * 7000 + "line1\nline2\n" + "c" * 20000 + "end"
        assert stderr == "x" * 9000 + "y" + "z" * 8192 + "!"

    def test_a_silent_process_gives_empty_texts(self) -> None:
        process = _spawn("pass")
        drain = scriptengine._Drain(process)
        process.wait(timeout=60)
        assert drain.collect() == ("", "")


# ----------------------------------------------------------------------------- S-T7 _run_script


ERROR_FILE_STAND_IN = r"""
    import ast, os, re, sys, time
    script = [a.split("=", 1)[1] for a in sys.argv if a.startswith("--runscript=")][0]
    text = open(script, encoding="utf-8").read()
    found = re.search(r"'([^'\n]*mt4plc_codesys_error_[^'\n]*\.log)'", text)
    assert found is not None, "the script names no error log"
    path = ast.literal_eval("'" + found.group(1) + "'")
    open(path, "w", encoding="utf-8").write(os.environ.get("ERR_CONTENT", ""))
    open(os.environ["ERRLOG"], "w").write(path)
    print(os.environ.get("SAY", ""), flush=True)
    if os.environ.get("HANG"):
        hang(30)
    sys.exit(int(os.environ.get("EXIT", "1")))
"""

DELETES_ITS_SCRIPT = """
    import os, sys
    script = [a.split("=", 1)[1] for a in sys.argv if a.startswith("--runscript=")][0]
    open(os.environ["REC"], "w").write(script)
    os.remove(script)
    sys.exit(int(os.environ["EXIT"]))
"""


class TestRunScriptWithTheStandIn:
    """The same stand-in runs on Windows (`.cmd`) and POSIX (`#!/bin/sh`)."""

    def test_the_headless_command_runs_through_the_shell_as_one_string(
        self, tmp_path: Path
    ) -> None:
        adapter = Codesys35Adapter(_stand_in(tmp_path, RECORDING), env=_env(tmp_path, SAY="hello"))
        result = adapter._run_script(str(tmp_path / "p.project"), "pass\n")
        assert result.returncode == 0
        assert result.stdout.strip() == "hello"
        assert isinstance(result.args, str)
        assert result.args.rstrip().endswith("--noUI")
        assert _record(tmp_path)["argv"][-1] == "--noUI"

    def test_a_non_zero_exit_with_an_error_file_with_content(self, tmp_path: Path) -> None:
        adapter = Codesys35Adapter(
            _stand_in(tmp_path, ERROR_FILE_STAND_IN),
            env=_env(
                tmp_path,
                ERRLOG=str(tmp_path / "errlog.txt"),
                ERR_CONTENT="Traceback (most recent call last):\nKeyError: err-content-1",
                SAY="stdout-line",
            ),
        )
        with pytest.raises(RuntimeError) as caught:
            adapter._run_script(str(tmp_path / "p.project"), "pass\n")
        text = str(caught.value)
        assert text.startswith("CODESYS script failed with exit code 1.")
        assert "CODESYS output:" in text
        assert "stdout-line" in text
        assert "KeyError: err-content-1" in text
        assert not Path((tmp_path / "errlog.txt").read_text(encoding="utf-8")).exists()

    def test_a_non_zero_exit_with_an_empty_error_file_has_no_traceback(
        self, tmp_path: Path
    ) -> None:
        adapter = Codesys35Adapter(
            _stand_in(tmp_path, ERROR_FILE_STAND_IN),
            env=_env(tmp_path, ERRLOG=str(tmp_path / "errlog.txt"), SAY="some output"),
        )
        with pytest.raises(RuntimeError) as caught:
            adapter._run_script(str(tmp_path / "p.project"), "pass\n")
        text = str(caught.value)
        assert text.startswith("CODESYS script failed with exit code 1.")
        assert "some output" in text
        assert "Traceback" not in text
        assert not Path((tmp_path / "errlog.txt").read_text(encoding="utf-8")).exists()

    def test_a_timeout_with_an_error_file_removes_it(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(Codesys35Adapter, "SCRIPT_TIMEOUT_SECONDS", 2)
        monkeypatch.setattr(scriptengine._Drain, "JOIN_SECONDS", 1.0)
        adapter = Codesys35Adapter(
            _stand_in(tmp_path, ERROR_FILE_STAND_IN),
            env=_env(
                tmp_path,
                ERRLOG=str(tmp_path / "errlog.txt"),
                ERR_CONTENT="Traceback: hang-trace",
                HANG="1",
                SAY="before the hang",
            ),
        )
        with pytest.raises(RuntimeError, match=r"did not signal completion") as caught:
            adapter._run_script(str(tmp_path / "p.project"), "pass\n")
        assert "before the hang" in str(caught.value)
        assert not Path((tmp_path / "errlog.txt").read_text(encoding="utf-8")).exists()

    @pytest.mark.parametrize("exit_code", [0, 3])
    def test_a_stand_in_that_deletes_its_own_script_file(
        self, tmp_path: Path, exit_code: int
    ) -> None:
        adapter = Codesys35Adapter(
            _stand_in(tmp_path, DELETES_ITS_SCRIPT), env=_env(tmp_path, EXIT=str(exit_code))
        )
        if exit_code == 0:
            assert adapter._run_script(str(tmp_path / "p.project"), "pass\n").returncode == 0
        else:
            with pytest.raises(RuntimeError, match=rf"exit code {exit_code}\."):
                adapter._run_script(str(tmp_path / "p.project"), "pass\n")
        assert not Path((tmp_path / "rec.json").read_text(encoding="utf-8")).exists()


@pytest.mark.skipif(sys.platform == "win32", reason="the POSIX stand-in")
class TestPosixOnly:
    def test_the_stand_in_is_an_executable_shell_script(self, tmp_path: Path) -> None:
        binary = Path(_stand_in(tmp_path, RECORDING))
        assert binary.read_text(encoding="utf-8").startswith("#!/bin/sh\n")
        assert os.access(binary, os.X_OK)

    def test_a_timeout_ends_the_started_process(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(Codesys35Adapter, "SCRIPT_TIMEOUT_SECONDS", 2)
        monkeypatch.setattr(scriptengine._Drain, "JOIN_SECONDS", 1.0)
        body = """
            import json, os, time
            json.dump({"pid": os.getpid()}, open(os.environ["REC"], "w"))
            hang(60)
        """
        adapter = Codesys35Adapter(_stand_in(tmp_path, body), env=_env(tmp_path))
        started = time.monotonic()
        try:
            with pytest.raises(RuntimeError, match=r"did not signal completion"):
                adapter._run_script(str(tmp_path / "p.project"), "pass\n")
        finally:
            pid = json.loads((tmp_path / "rec.json").read_text(encoding="utf-8"))["pid"]
            killed = _wait_dead(pid)
            _kill_pid(pid)
        assert time.monotonic() - started < 30
        assert killed  # `process.kill()` ended the started process
