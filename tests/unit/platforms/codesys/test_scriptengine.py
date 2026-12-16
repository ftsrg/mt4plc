"""Clean-room tests of ``platforms.codesys.scriptengine`` (docs/contracts/codesys-scriptengine.md).

Expected values come from the contract, from the recorded CoUnit report
``tests/fixtures/codesys_outputs/counit_r6_run_all.xml`` (statuses worked out here with a small
independent XML reader) and from hand calculations written in each test. Nothing is CODESYS: the
process boundary is a stand-in ``CODESYS.cmd`` that launches a small Python program, and the Script
Engine scripts are only rendered (and, where the contract names a log line or a failure, run in
CPython against stub objects for the CODESYS globals).
"""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, ClassVar
from unittest.mock import MagicMock

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from mt4plc.platforms.codesys import scriptengine
from mt4plc.platforms.codesys.conversion import (
    Codesys4AccessorSource,
    Codesys35ObjectSource,
    convert_source_file,
)
from mt4plc.platforms.codesys.layout import Codesys4SourceFile, discover_codesys4_project
from mt4plc.platforms.codesys.results import MutantStatus
from mt4plc.platforms.codesys.scriptengine import (
    PASSWORD_VARIABLE,
    RUNTIME_RESULT_PATH,
    USER_VARIABLE,
    Codesys35Adapter,
    CodesysCampaignResultMissing,
    ScriptBuilder,
)

if TYPE_CHECKING:
    from collections.abc import Callable

FIXTURES = Path(__file__).parents[3] / "fixtures"
R6_FBSDEV = FIXTURES / "reference" / "R6_handmade" / "R6_handmade.fbsdev"
RECORDED_RUN = FIXTURES / "codesys_outputs" / "counit_r6_run_all.xml"

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="CODESYS.exe stand-in is a .cmd")


@pytest.fixture(autouse=True)
def _short_drain_join(monkeypatch: pytest.MonkeyPatch) -> None:
    """A stand-in that leaves a grandchild holding the pipes must not cost 30 s per reader."""
    monkeypatch.setattr(scriptengine._Drain, "JOIN_SECONDS", 3.0)


# ----------------------------------------------------------------------------- helpers


@pytest.fixture(scope="module")
def r6_records() -> tuple[Any, tuple[Codesys35ObjectSource, ...]]:
    layout = discover_codesys4_project(R6_FBSDEV)
    records = tuple(
        convert_source_file(s, s.path.read_text(encoding="utf-8-sig")) for s in layout.source_files
    )
    return layout, records


def _source(name: str, kind: str, parent: str | None = None) -> Codesys4SourceFile:
    return Codesys4SourceFile(
        path=Path(f"{name}.st"),
        relative_path=Path(f"{name}.st"),
        object_name=name,
        object_kind=kind,
        parent_object_name=parent,
        declarations=(),
    )


def _object(
    name: str,
    kind: str = "prg",
    declaration: str = "",
    implementation: str = "",
    **extra: Any,
) -> Codesys35ObjectSource:
    return Codesys35ObjectSource(
        source=_source(name, kind),
        declaration=declaration or f"PROGRAM {name}",
        implementation=implementation,
        **extra,
    )


def _materialize(builder: ScriptBuilder, objects: list[Any], **overrides: Any) -> str:
    args: dict[str, Any] = {
        "project_path": r"C:\work\out\p.project",
        "conversion_log_path": r"C:\work\out\conversion.log",
        "device_name": "DevName",
        "device_type": 4096,
        "device_id": "0000 0004",
        "device_version": "3.5.21.50",
        "library_ids": [],
        "library_placeholders": [],
        "task_groups": [],
        "objects": objects,
    }
    args.update(overrides)
    return builder.build_materialize_project_script(**args)


def _has(script: str, text: str) -> bool:
    """``text`` is in the script, also when the script splits it over adjacent string literals."""
    return text in script or any(text in c for c in _string_constants(script))


def _string_constants(script: str) -> set[str]:
    tree = ast.parse(script)
    return {
        n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
    }


CODESYS_GLOBALS = (
    "projects",
    "online",
    "system",
    "librarymanager",
    "device_repository",
    "modulemanager",
)


def _run_stubbed(script: str, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run a generated script in CPython with MagicMock stand-ins for the CODESYS globals.

    Names the script needs that are enums of the Script Engine (``PouType`` ...) are added as
    mocks when a NameError names them.
    """
    env: dict[str, Any] = {n: MagicMock() for n in CODESYS_GLOBALS}
    env["__name__"] = "__main__"
    env.update(extra or {})
    for _ in range(40):
        try:
            exec(compile(script, "<generated script>", "exec"), env)
        except NameError as error:
            match = re.search(r"name '(\w+)'", str(error))
            if match is None or match.group(1) in env:
                raise
            env[match.group(1)] = MagicMock()
        else:
            return env
    msg = "too many unknown names"
    raise AssertionError(msg)


# ----------------------------------------------------------------------------- constants


def test_constants_match_the_contract() -> None:
    assert RUNTIME_RESULT_PATH == "PlcLogic/coUnit_xunit_testresults.xml"
    assert USER_VARIABLE == "MT4PLC_CODESYS_USER"
    name = "MT4PLC_CODESYS_" + "PASSWORD"  # the contract's variable name, not a value
    assert name == PASSWORD_VARIABLE
    assert Codesys35Adapter.SCRIPT_TIMEOUT_SECONDS == 900


# ----------------------------------------------------------------------------- materialize script


class TestMaterializeScript:
    def test_it_is_a_python_script_with_the_payload(self, r6_records: Any) -> None:
        layout, records = r6_records
        script = _materialize(
            ScriptBuilder(),
            list(records),
            project_path=r"C:\p\out.project",
            conversion_log_path=r"C:\p\conv.log",
            device_name=layout.device_name,
            device_type=layout.device_type,
            device_id=layout.device_id,
            device_version=layout.device_version,
            library_ids=list(layout.library_ids),
            library_placeholders=list(layout.library_placeholders),
            task_groups=list(layout.task_groups),
        )
        assert isinstance(script, str)
        ast.parse(script)  # valid Python (contract: the payload is repr'ed)
        for text in (
            r"C:\p\out.project",
            r"C:\p\conv.log",
            "CODESYS_Control_Win_V3_x64_v3_5_21_5",  # R6's device (layout contract)
            "0000 0004",
            "3.5.21.50",
            "Standard, * (System)",  # the placeholder resolution
            "IEC-Tasks",
            "DefaultTask",
            "PLC_PRG",
        ):
            assert repr(text) in script or text in _string_constants(script), text
        assert "4096" in script  # device type (an int)
        assert layout.library_ids[0] in script  # CoUnit library id, non-ASCII character included

    def test_log_vocabulary_is_in_the_script(self) -> None:
        script = _materialize(ScriptBuilder(), [_object("Alpha")])
        for word in (
            "DEVICE",
            "LIBRARY_PLACEHOLDER",
            "LIBRARY",
            "TASK_GROUP",
            "TASK",
            "PART",
            "OBJECT",
            "declaration",
            "implementation",
            "CoUnit",
        ):
            assert word in script, word

    def test_counit_report_path_and_buffer_size_are_set(self) -> None:
        script = _materialize(ScriptBuilder(), [_object("Alpha")])
        assert str(ScriptBuilder.COUNIT_XUNIT_BUFFER_SIZE) in script
        assert "coUnit_xunit_testresults.xml" in script

    def test_objects_appear_in_the_given_order(self) -> None:
        names = ["Zeta_One", "Alpha_Two", "Mid_Three"]  # not alphabetical: the order is the input's
        script = _materialize(ScriptBuilder(), [_object(n) for n in names])
        positions = [script.index(repr(n)) for n in names]
        assert positions == sorted(positions)

    def test_every_object_part_is_in_the_payload(self) -> None:
        objects = [
            _object("Itf_Obj", "itf", "INTERFACE Itf_Obj", ""),
            _object("Alias_Obj", "alias", "TYPE Alias_Obj : INT;", "", base_type="BASETYPE_MARK"),
            _object(
                "Fn_Obj", "fn", "FUNCTION Fn_Obj : LREAL", "Fn_Obj := 1.0; (*impl-mark*)",
                return_type="RETTYPE_MARK",
            ),
            _object(
                "Prop_Obj", "prop", "PROPERTY Prop_Obj : BOOL", "",
                accessors=(
                    Codesys4AccessorSource("GET", "PROPERTY Prop_Obj : BOOL", "GET_IMPL_MARK"),
                    Codesys4AccessorSource("SET", "PROPERTY Prop_Obj : BOOL", "SET_IMPL_MARK"),
                ),
            ),
        ]  # fmt: skip
        constants = _string_constants(_materialize(ScriptBuilder(), objects))
        joined = "\n".join(constants)
        for mark in (
            "INTERFACE Itf_Obj",
            "BASETYPE_MARK",
            "FUNCTION Fn_Obj : LREAL",
            "(*impl-mark*)",
            "RETTYPE_MARK",
            "GET_IMPL_MARK",
            "SET_IMPL_MARK",
        ):
            assert mark in joined, mark

    @pytest.mark.parametrize("field", ["project_path", "conversion_log_path"])
    def test_an_empty_path_is_a_value_error(self, field: str) -> None:
        with pytest.raises(ValueError, match=r"."):
            _materialize(ScriptBuilder(), [_object("A")], **{field: ""})

    def test_no_credential_value_is_in_the_script(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv(USER_VARIABLE, "user-SENTINEL-71")
        monkeypatch.setenv(PASSWORD_VARIABLE, "pw-SENTINEL-72")
        script = _materialize(ScriptBuilder(), [_object("A")])
        assert "SENTINEL" not in script


# TestMaterializeScript: module level, not a method (Hypothesis fails a method run from
# several instances, as mutmut's repeated in-process pytest runs do).
@settings(max_examples=60, deadline=None)
@given(declaration=st.text(), implementation=st.text(), library=st.text(min_size=1))
def test_any_text_survives_the_quoting(declaration: str, implementation: str, library: str) -> None:
    # Hypothesis: arbitrary text (quotes, backslashes, line breaks, any Unicode) in the payload
    # gives a script that still parses and still carries the exact strings.
    script = _materialize(
        ScriptBuilder(),
        [_object("Obj", "fb", declaration, implementation)],
        library_ids=[library],
    )
    constants = _string_constants(script)
    # a string constant inside a nested literal is its own constant
    assert declaration in constants or declaration == ""
    assert implementation in constants or implementation == ""
    assert library in constants


class TestMaterializeScriptRun:
    """The log lines the contract lists, from the script run against stub CODESYS objects."""

    def _run(self, tmp_path: Path, objects: list[Any], **overrides: Any) -> tuple[list[str], Any]:
        log = tmp_path / "conv.log"
        script = _materialize(
            ScriptBuilder(),
            objects,
            project_path=str(tmp_path / "p.project"),
            conversion_log_path=str(log),
            **overrides,
        )
        env = _run_stubbed(script)
        return log.read_text(encoding="utf-8").splitlines(), env

    def test_the_device_line_follows_the_header_and_objects_are_logged_in_order(
        self, tmp_path: Path
    ) -> None:
        lines, _ = self._run(
            tmp_path,
            [
                _object("Obj_B", implementation="b := 1;"),
                _object("Obj_A", "fb", implementation="a := 1;"),
            ],
            device_name="DevX",
        )
        assert lines[1] == "DEVICE DevX"  # line 0 is a header
        object_lines = [line for line in lines if line.startswith(("OBJECT", "PART Obj"))]
        assert object_lines == [
            "OBJECT Obj_B",
            "PART Obj_B declaration",
            "PART Obj_B implementation",
            "OBJECT Obj_A",
            "PART Obj_A declaration",
            "PART Obj_A implementation",
        ]

    def test_task_lines(self, tmp_path: Path) -> None:
        groups = [
            {
                "name": "Grp",
                "tasks": {
                    "Task1": {
                        "type": "Cyclic",
                        "interval_ms": 20,
                        "priority": 5,
                        "calls": ("Obj_A", "Obj_B"),
                        "watchdog_enable": False,
                        "watchdog_time": 0,
                        "watchdog_sensitivity": 0,
                    }
                },
            }
        ]
        lines, _ = self._run(tmp_path, [_object("Obj_A"), _object("Obj_B")], task_groups=groups)
        tasks = [line for line in lines if line.startswith(("TASK", "PART Task1"))]
        assert tasks == [
            "TASK_GROUP Grp",
            "TASK Task1",
            "PART Task1 call Obj_A",
            "PART Task1 call Obj_B",
        ]

    def test_unknown_object_kind_is_a_runtime_error(self, tmp_path: Path) -> None:
        self._run(
            tmp_path, [_object("Fine_Obj")]
        )  # control: the same payload without the bad kind runs
        with pytest.raises(RuntimeError):
            self._run(tmp_path, [_object("Fine_Obj"), _object("Bad_Obj", "no_such_kind")])

    def test_alias_without_base_type_is_a_runtime_error(self, tmp_path: Path) -> None:
        self._run(tmp_path, [_object("Al", "alias", "TYPE Al : INT;", base_type="INT")])  # control
        with pytest.raises(RuntimeError):
            self._run(tmp_path, [_object("Al", "alias", "TYPE Al : INT;", base_type=None)])

    def test_a_library_that_cannot_be_found_is_a_runtime_error(self, tmp_path: Path) -> None:
        self._run(tmp_path, [_object("A")])  # control: no library requested
        with pytest.raises(RuntimeError):
            self._run(tmp_path, [_object("A")], library_ids=["Not Installed, 1.0 (nobody)"])


# ----------------------------------------------------------------------------- validate script


class TestValidateBuildScript:
    def test_paths_and_vocabulary(self) -> None:
        script = ScriptBuilder().build_validate_build_script(
            r"C:\w\p.project", r"C:\w\msgs.log", r"C:\w\inventory.txt"
        )
        ast.parse(script)
        constants = _string_constants(script)
        for path in (r"C:\w\p.project", r"C:\w\msgs.log", r"C:\w\inventory.txt"):
            assert path in constants or repr(path) in script, path
        for word in (
            "MESSAGES BEFORE BUILD",
            "MESSAGES AFTER BUILD",
            "BUILD RESULT",
            "PASSED",
            "FAILED",
            "get_children(True)",
            "build produced no completion messages; build status is ambiguous",
        ):
            assert _has(script, word), word

    def test_the_inventory_is_taken_before_the_build(self) -> None:
        script = ScriptBuilder().build_validate_build_script("p", "m", "i")
        # contract: names are written to the inventory path **before** building
        assert script.index("get_children(True)") < script.index("MESSAGES AFTER BUILD")

    @pytest.mark.parametrize("index", [0, 1, 2])
    def test_an_empty_path_is_a_value_error(self, index: int) -> None:
        args = ["p.project", "m.log", "i.txt"]
        args[index] = ""
        with pytest.raises(ValueError, match=r"."):
            ScriptBuilder().build_validate_build_script(*args)


# ----------------------------------------------------------------------------- campaign script


class TestCampaignScript:
    def _render(self, **overrides: Any) -> str:
        args: dict[str, Any] = {
            "proj_path": r"C:\w\p.project",
            "harnesses": ["TS_One_Shadow"],
            "gateway_name": "Gateway-Q",
            "device_address": "ADDR-7",
        }
        args.update(overrides)
        return ScriptBuilder().build_run_campaign_script(**args)

    def test_payload_and_vocabulary(self) -> None:
        script = self._render(result_path=r"C:\w\res.xml")
        ast.parse(script)
        for text in (
            r"C:\w\p.project",
            "Gateway-Q",
            "ADDR-7",
            r"C:\w\res.xml",
            RUNTIME_RESULT_PATH,
        ):
            assert repr(text) in script or text in _string_constants(script), text
        for word in (
            "find('Device'",
            "is_device",
            "get_children(True)",
            "set_specific_credentials",
            "RUNTIME ERROR: ",
            '<testsuites tests="0" errors="0" />',
            "Campaign execution failed",
            "opening project",
            "logging in",
            "finalizing",
        ):
            assert _has(script.replace('"', "'"), word.replace('"', "'")), word

    def test_remote_result_path_is_a_parameter(self) -> None:
        script = self._render(remote_result_path="Remote/other_report.xml")
        assert "Remote/other_report.xml" in script

    def test_credentials_come_from_the_environment_only(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv(USER_VARIABLE, "user-SENTINEL-1")
        monkeypatch.setenv(PASSWORD_VARIABLE, "pw-SENTINEL-2")
        script = self._render(with_credentials=True).replace('"', "'")
        assert "SENTINEL" not in script
        assert f"os.environ['{USER_VARIABLE}']" in script
        assert f"os.environ.get('{PASSWORD_VARIABLE}')" in script
        assert "set_specific_credentials(" in script

    def test_without_credentials_the_login_does_not_set_them(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv(USER_VARIABLE, "user-SENTINEL-1")
        script = self._render(with_credentials=False)
        assert "set_specific_credentials" not in script
        assert "SENTINEL" not in script

    def test_harnesses_may_be_strings_name_attributes_or_get_name(self) -> None:
        by_attribute = SimpleNamespace(name="TS_Attr")

        class ByMethod:
            def get_name(self) -> str:
                return "TS_Method"

        script = self._render(harnesses=["TS_Plain", by_attribute, ByMethod()])
        for name in ("TS_Plain", "TS_Attr", "TS_Method"):
            assert repr(name) in script, name

    @pytest.mark.parametrize("bad", ["", SimpleNamespace(), object()])
    def test_a_harness_without_a_name_is_a_value_error(self, bad: Any) -> None:
        with pytest.raises(ValueError, match=r"."):
            self._render(harnesses=["TS_Fine", bad])

    @pytest.mark.parametrize("field", ["proj_path", "result_path", "remote_result_path"])
    def test_an_empty_path_is_a_value_error(self, field: str) -> None:
        with pytest.raises(ValueError, match=r"."):
            self._render(**{field: ""})

    def test_an_empty_project_path_says_so(self) -> None:
        with pytest.raises(ValueError, match=r"A project path is required"):
            ScriptBuilder().build_run_campaign_script("", ["TS_Shadow"], "Gateway-1", "0001")

    def test_phase_and_messages_files_default_next_to_the_result(self, tmp_path: Path) -> None:
        result = tmp_path / "res.xml"
        script = self._render(proj_path=str(tmp_path / "p.project"), result_path=str(result))
        with pytest.raises(RuntimeError):  # the stub has no gateway: the job fails after it started
            _run_stubbed(script)
        messages = Path(f"{result}.codesys.log")  # contract: default `<result_path>.codesys.log`
        assert messages.exists()
        assert Path(f"{messages}.phase").read_text(encoding="utf-8").strip() == "opening project"

    def test_explicit_messages_path_gets_the_phase_file(self, tmp_path: Path) -> None:
        messages = tmp_path / "custom.log"
        script = self._render(
            proj_path=str(tmp_path / "p.project"),
            result_path=str(tmp_path / "res.xml"),
            messages_path=str(messages),
        )
        with pytest.raises(RuntimeError):
            _run_stubbed(script)
        assert messages.exists()
        assert Path(f"{messages}.phase").exists()
        assert not Path(f"{tmp_path / 'res.xml'}.codesys.log").exists()


# ----------------------------------------------------------------------------- the adapter's proces


# Every stand-in starts with this: `hang()` waits like a CODESYS that does not quit, but ends by
# itself when its parent is gone (on POSIX the adapter's `process.kill()` ends only the shell that
# `shell=True` starts, so the stand-in would otherwise linger and keep the pipes open).
STAND_IN_PRELUDE = """\
import os as _os
import time as _time

_PARENT = _os.getppid()


def hang(seconds=120):
    end = _time.time() + seconds
    while _time.time() < end and (_os.name == "nt" or _os.getppid() == _PARENT):
        _time.sleep(0.2)


"""


def _stand_in(tmp_path: Path, body: str) -> str:
    """A CODESYS stand-in that runs ``body`` (Python) with the arguments CODESYS would get.

    Windows: ``CODESYS.cmd``. POSIX: an executable ``#!/bin/sh`` script (contract S-T7: the
    adapter starts its command text through the shell, so an executable at a path without spaces
    or quotes runs there too).
    """
    root = tmp_path / "install"
    (root / "Common").mkdir(parents=True)
    (root / "Profiles").mkdir()
    (root / "Profiles" / "Test Profile.profile.xml").write_text("<profile/>", encoding="utf-8")
    program = root / "standin.py"
    program.write_text(STAND_IN_PRELUDE + textwrap.dedent(body), encoding="utf-8")
    if sys.platform == "win32":
        command = root / "Common" / "CODESYS.cmd"
        command.write_text(f'@"{sys.executable}" "{program}" %*\r\n', encoding="utf-8")
    else:
        command = root / "Common" / "CODESYS"
        command.write_text(
            f'#!/bin/sh\nexec "{sys.executable}" "{program}" "$@"\n', encoding="utf-8"
        )
        command.chmod(0o755)
    return str(command)


RECORDING = """
    import json, os, sys
    script = [a.split("=", 1)[1] for a in sys.argv if a.startswith("--runscript=")][0]
    record = {
        "argv": sys.argv[1:],
        "script_path": script,
        "script_text": open(script, encoding="utf-8").read(),
        "probe": os.environ.get("MT4PLC_PROBE"),
    }
    json.dump(record, open(os.environ["REC"], "w", encoding="utf-8"))
    print(os.environ.get("SAY", ""))
    sys.exit(int(os.environ.get("EXIT", "0")))
"""


# A stand-in CODESYS whose script "fails": the adapter gave the script an error hook, which in the
# real CODESYS writes the traceback into a log file named in the script text (the file name has
# the form mt4plc_codesys_error_<random>.log). The stand-in writes the traceback there.
FAILING_HOOK = r"""
    import ast, os, re, sys
    script = [a.split("=", 1)[1] for a in sys.argv if a.startswith("--runscript=")][0]
    text = open(script, encoding="utf-8").read()
    found = re.search(r"'([^'\n]*mt4plc_codesys_error_[^'\n]*\.log)'", text)
    assert found is not None, "the script names no error log"
    path = ast.literal_eval("'" + found.group(1) + "'")
    open(path, "w", encoding="utf-8").write(
        "Traceback (most recent call last):\nValueError: hook-boom-9 pw-hook-secret\n"
    )
    open(os.environ["ERRLOG"], "w", encoding="utf-8").write(path)
    sys.exit(1)
"""


def _env(tmp_path: Path, **extra: str) -> dict[str, str]:
    return {**os.environ, "REC": str(tmp_path / "rec.json"), **extra}


def _record(tmp_path: Path) -> dict[str, Any]:
    import json

    record: dict[str, Any] = json.loads((tmp_path / "rec.json").read_text(encoding="utf-8"))
    return record


class TestRunScript:
    def test_command_line_script_file_and_result(self, tmp_path: Path) -> None:
        adapter = Codesys35Adapter(
            _stand_in(tmp_path, RECORDING), env=_env(tmp_path, SAY="said-hello")
        )
        project = str(tmp_path / "my.project")
        result = adapter._run_script(project, "# SENTINEL-SCRIPT\n", step_name="materialize")
        assert result.returncode == 0
        assert "said-hello" in result.stdout
        record = _record(tmp_path)
        args = record["argv"]
        # contract: --profile=<profile> --project=<path> --runscript=<script> --noUI
        assert args[0] == "--profile=Test Profile"
        assert args[1] == f"--project={project}"
        assert args[2].startswith("--runscript=")
        assert args[3] == "--noUI"
        assert re.fullmatch(r"mt4plc_codesys_materialize__.*\.py", Path(record["script_path"]).name)
        assert (
            "SENTINEL-SCRIPT" in record["script_text"]
        )  # the given script, plus the adapter's extras
        assert len(record["script_text"]) > len(
            "# SENTINEL-SCRIPT\n"
        )  # marker and error hook added
        assert not Path(record["script_path"]).exists()  # temp files are removed

    def test_the_given_environment_reaches_the_process(self, tmp_path: Path) -> None:
        adapter = Codesys35Adapter(
            _stand_in(tmp_path, RECORDING), env=_env(tmp_path, MT4PLC_PROBE="probe-1")
        )
        adapter._run_script(str(tmp_path / "p.project"), "pass\n")
        assert _record(tmp_path)["probe"] == "probe-1"

    def test_without_env_the_environment_is_inherited(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("REC", str(tmp_path / "rec.json"))
        monkeypatch.setenv("MT4PLC_PROBE", "inherited-2")
        Codesys35Adapter(_stand_in(tmp_path, RECORDING))._run_script(str(tmp_path / "p"), "pass\n")
        assert _record(tmp_path)["probe"] == "inherited-2"

    def test_a_failing_script_is_a_runtime_error_with_exit_code_and_output(
        self, tmp_path: Path
    ) -> None:
        output = "Traceback (most recent call last):\\nValueError: boom-7"
        adapter = Codesys35Adapter(
            _stand_in(tmp_path, RECORDING),
            env=_env(tmp_path, EXIT="7", SAY=output.replace("\\n", " | ")),
        )
        with pytest.raises(RuntimeError) as caught:
            adapter._run_script(str(tmp_path / "p.project"), "pass\n")
        text = str(caught.value)
        assert re.search(r"CODESYS script failed with exit code 7\.\s*CODESYS output:", text)
        assert "boom-7" in text
        assert not Path(_record(tmp_path)["script_path"]).exists()

    def test_secrets_are_replaced_in_errors_and_log_messages(self, tmp_path: Path) -> None:
        logged: list[str] = []
        adapter = Codesys35Adapter(
            _stand_in(tmp_path, RECORDING),
            env=_env(tmp_path, EXIT="3", SAY="login failed for hunter2 with pw-swordfish"),
            secrets=("hunter2", "pw-swordfish"),
            on_log=logged.append,
        )
        with pytest.raises(RuntimeError) as caught:
            adapter._run_script(str(tmp_path / "p.project"), "pass\n")
        assert "hunter2" not in str(caught.value)
        assert "pw-swordfish" not in str(caught.value)
        assert "login failed for *** with ***" in str(caught.value)
        assert not any("hunter2" in line or "pw-swordfish" in line for line in logged)

    def test_an_empty_secret_does_not_mangle_messages(self, tmp_path: Path) -> None:
        adapter = Codesys35Adapter(
            _stand_in(tmp_path, RECORDING), env=_env(tmp_path, EXIT="3", SAY="plain"), secrets=("",)
        )
        with pytest.raises(RuntimeError, match=r"exit code 3"):
            adapter._run_script(str(tmp_path / "p.project"), "pass\n")

    def test_the_error_message_includes_the_scripts_traceback(self, tmp_path: Path) -> None:
        adapter = Codesys35Adapter(
            _stand_in(tmp_path, FAILING_HOOK),
            env=_env(tmp_path, ERRLOG=str(tmp_path / "errlog.txt")),
            secrets=("pw-hook-secret",),
        )
        with pytest.raises(RuntimeError) as caught:
            adapter._run_script(str(tmp_path / "p.project"), "pass\n")
        text = str(caught.value)
        assert re.search(r"CODESYS script failed with exit code 1\.", text)
        assert "Traceback (most recent call last)" in text
        assert "ValueError: hook-boom-9 ***" in text  # the secret is replaced in the traceback too
        assert "pw-hook-secret" not in text
        # the log the hook wrote is a temp file and is removed
        assert not Path((tmp_path / "errlog.txt").read_text(encoding="utf-8")).exists()

    def test_extra_and_script_arguments_reach_the_command_line(self, tmp_path: Path) -> None:
        # not described by the contract: only that they are passed on, before `--noUI`
        adapter = Codesys35Adapter(_stand_in(tmp_path, RECORDING), env=_env(tmp_path))
        adapter._run_script(
            str(tmp_path / "p.project"),
            "pass\n",
            script_args=["arg-one", "arg-two"],
            extra_args=["--extra-flag"],
        )
        argv = _record(tmp_path)["argv"]
        assert "--extra-flag" in argv
        assert "arg-one" in " ".join(argv)
        assert "arg-two" in " ".join(argv)
        assert argv[-1] == "--noUI"

    def test_explicit_profile_name_is_used(self, tmp_path: Path) -> None:
        adapter = Codesys35Adapter(_stand_in(tmp_path, RECORDING), env=_env(tmp_path))
        adapter._run_script(str(tmp_path / "p.project"), "pass\n", profile_name="Test Profile")
        assert _record(tmp_path)["argv"][0] == "--profile=Test Profile"

    def test_several_profiles_are_an_error(self, tmp_path: Path) -> None:
        binary = _stand_in(tmp_path, RECORDING)
        (tmp_path / "install" / "Profiles" / "Other.profile.xml").write_text(
            "<p/>", encoding="utf-8"
        )
        with pytest.raises(RuntimeError):
            Codesys35Adapter(binary, env=_env(tmp_path))._run_script(str(tmp_path / "p"), "pass\n")

    def test_no_profile_is_an_error(self, tmp_path: Path) -> None:
        binary = _stand_in(tmp_path, RECORDING)
        (tmp_path / "install" / "Profiles" / "Test Profile.profile.xml").unlink()
        with pytest.raises(RuntimeError):
            Codesys35Adapter(binary, env=_env(tmp_path))._run_script(str(tmp_path / "p"), "pass\n")


def _alive(pid: int) -> bool:
    if sys.platform == "win32":
        out = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
            capture_output=True,
            text=True,
            check=False,
        ).stdout
        return re.search(rf"\b{pid}\b", out) is not None
    try:
        state = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8").rsplit(")", 1)[1].split()[0]
    except (FileNotFoundError, ProcessLookupError):
        return False
    return state != "Z"  # a zombie has ended; only its parent has not collected it yet


def _wait_dead(pid: int, seconds: float = 8.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if not _alive(pid):
            return True
        time.sleep(0.2)
    return False


HANGING = """
    import os, subprocess, sys, time
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    open(os.environ["PIDS"], "w").write(f"{os.getpid()} {child.pid}")
    script = [a.split("=", 1)[1] for a in sys.argv if a.startswith("--runscript=")][0]
    open(os.environ["SCRIPT_PATH"], "w").write(script)
    hang()
"""


@windows_only
def test_a_timeout_kills_only_the_started_process_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Codesys35Adapter, "SCRIPT_TIMEOUT_SECONDS", 6)
    # a bystander that is *named* CODESYS.exe: an image-name kill (`taskkill /IM CODESYS.exe`)
    # would take it down, a kill of the started tree must not
    ping = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32" / "PING.EXE"
    bystander_exe = tmp_path / "CODESYS.exe"
    shutil.copy(ping, bystander_exe)
    bystander = subprocess.Popen(
        [str(bystander_exe), "-n", "60", "127.0.0.1"], stdout=subprocess.DEVNULL
    )
    try:
        adapter = Codesys35Adapter(
            _stand_in(tmp_path, HANGING),
            env=_env(
                tmp_path, PIDS=str(tmp_path / "pids"), SCRIPT_PATH=str(tmp_path / "script_path")
            ),
        )
        started = time.monotonic()
        with pytest.raises(RuntimeError):
            adapter._run_script(str(tmp_path / "p.project"), "pass\n")
        assert time.monotonic() - started < 30
        standin_pid, child_pid = (int(x) for x in (tmp_path / "pids").read_text().split())
        assert _wait_dead(standin_pid)
        assert _wait_dead(child_pid)  # the whole tree (taskkill /T)
        assert bystander.poll() is None
        assert _alive(bystander.pid)
        assert not Path((tmp_path / "script_path").read_text()).exists()  # temp script removed
    finally:
        bystander.kill()
        bystander.wait()


# ----------------------------------------------------------------------------- validate_project_bui


class FakeRunScript:
    """Stands in for ``Codesys35Adapter._run_script``; ``effect(call)`` may write files or raise."""

    def __init__(self, effect: Callable[[dict[str, Any]], Any] | None = None) -> None:
        self.calls: list[dict[str, Any]] = []
        self.effect = effect

    def __call__(
        self,
        project_path: str,
        script_content: str,
        script_args: list[str] | None = None,
        profile_name: str | None = None,
        extra_args: list[str] | None = None,
        step_name: str = "script",
    ) -> Any:
        call = {
            "project_path": project_path,
            "script_content": script_content,
            "script_args": script_args,
            "profile_name": profile_name,
            "extra_args": extra_args,
            "step_name": step_name,
        }
        self.calls.append(call)
        if self.effect is not None:
            return self.effect(call)
        return subprocess.CompletedProcess([], 0, "", "")


def _adapter(monkeypatch: pytest.MonkeyPatch, fake: FakeRunScript) -> Codesys35Adapter:
    adapter = Codesys35Adapter("unused-CODESYS.exe")
    monkeypatch.setattr(adapter, "_run_script", fake)
    return adapter


AMBIGUOUS = (
    "RuntimeError: CODESYS 3.5 build produced no completion messages; build status is ambiguous"
)
DUMP = "CODESYS 3.5 build validation\nMESSAGES BEFORE BUILD\nMESSAGES AFTER BUILD\nBuild: Text: C0: x\n"  # noqa: E501


class TestValidateProjectBuild:
    def _paths(self, tmp_path: Path) -> tuple[str, str, str]:
        return str(tmp_path / "p.project"), str(tmp_path / "msgs.log"), str(tmp_path / "inv.txt")

    def _ambiguous(self, tmp_path: Path, output: str, *, messages: str = DUMP) -> FakeRunScript:
        def effect(call: dict[str, Any]) -> None:
            (tmp_path / "msgs.log").write_text(messages, encoding="utf-8")
            raise RuntimeError(
                f"CODESYS script failed with exit code 1. CODESYS output:\n{output}\n{AMBIGUOUS}"
            )

        return FakeRunScript(effect)

    def test_a_clean_build_runs_the_build_script(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        project, messages, inventory = self._paths(tmp_path)

        def effect(call: dict[str, Any]) -> None:
            Path(messages).write_text(DUMP + "BUILD RESULT\nPASSED\n", encoding="utf-8")

        fake = FakeRunScript(effect)
        _adapter(monkeypatch, fake).validate_project_build(project, messages, inventory)
        (call,) = fake.calls
        assert call["project_path"] == project
        assert repr(messages) in call["script_content"]
        assert repr(inventory) in call["script_content"]
        assert "BUILD RESULT" in call["script_content"]
        # contract: no profile_name, script_args or extra_args are passed
        assert call["profile_name"] is None
        assert not call["script_args"]
        assert not call["extra_args"]
        assert call["step_name"] == "validate_build"

    def test_a_missing_messages_file_is_a_file_not_found_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        project, messages, inventory = self._paths(tmp_path)
        with pytest.raises(FileNotFoundError):
            _adapter(monkeypatch, FakeRunScript()).validate_project_build(
                project, messages, inventory
            )

    @pytest.mark.parametrize(
        "success_line",
        ["Build complete -- 0 errors, 0 warnings", "Compile complete -- 0 errors, 0 warnings"],
    )
    def test_ambiguous_completion_with_zero_errors_is_recovered_as_passed(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, success_line: str
    ) -> None:
        project, messages, inventory = self._paths(tmp_path)
        fake = self._ambiguous(tmp_path, success_line)
        _adapter(monkeypatch, fake).validate_project_build(project, messages, inventory)
        text = Path(messages).read_text(encoding="utf-8")
        assert text.startswith(DUMP)  # what the script wrote stays
        tail = text[len(DUMP) :]
        assert "CODESYS PROCESS OUTPUT" in tail
        passed = re.search(r"BUILD RESULT\s+PASSED", tail)  # `BUILD RESULT` then `PASSED`
        assert passed is not None
        assert tail.index("CODESYS PROCESS OUTPUT") < passed.start()
        assert success_line in tail  # the process output is appended

    @pytest.mark.parametrize(
        "output",
        [
            "Build complete -- 3 errors, 0 warnings",
            "Build complete -- 10 errors, 0 warnings",
            "no completion line at all",
            "Build complete -- 0 errors, 0 warnings\nBuild: Error: C0032: Cannot convert",
            "Build complete -- 0 errors, 0 warnings\nBuild: Fatal: out of memory",
            "  Build: Error: C0032\nCompile complete -- 0 errors",
        ],
    )
    def test_ambiguous_completion_otherwise_is_raised(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, output: str
    ) -> None:
        project, messages, inventory = self._paths(tmp_path)
        with pytest.raises(RuntimeError, match="no completion messages"):
            _adapter(monkeypatch, self._ambiguous(tmp_path, output)).validate_project_build(
                project, messages, inventory
            )
        assert "PASSED" not in Path(messages).read_text(encoding="utf-8")

    def test_any_other_error_is_raised_even_with_a_zero_error_line(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        project, messages, inventory = self._paths(tmp_path)

        def effect(call: dict[str, Any]) -> None:
            Path(messages).write_text(DUMP, encoding="utf-8")
            msg = "CODESYS script failed with exit code 1. CODESYS output:\nBuild complete -- 0 errors\nlicense expired"  # noqa: E501
            raise RuntimeError(msg)

        with pytest.raises(RuntimeError, match="license expired"):
            _adapter(monkeypatch, FakeRunScript(effect)).validate_project_build(
                project, messages, inventory
            )


# ----------------------------------------------------------------------------- run_campaign_in_proj


def _expected_statuses_of_recorded_run() -> dict[tuple[str, int], MutantStatus]:
    """Verdicts worked out from the recorded CoUnit report (ERROR > DEAD > LIVE)."""
    found: dict[tuple[str, int], MutantStatus] = {}
    for case in ET.parse(RECORDED_RUN).getroot().iter("testcase"):
        match = re.search(r"fbTestSuiteMutant_(m_[0-9a-f]{8})_T(\d+)$", case.get("classname", ""))
        if match is None:
            continue
        key = (match.group(1), int(match.group(2)))
        status = MutantStatus.LIVE
        if case.find("failure") is not None:
            status = MutantStatus.DEAD
        if case.find("error") is not None:
            status = MutantStatus.ERROR
        order = [MutantStatus.LIVE, MutantStatus.DEAD, MutantStatus.ERROR]
        old = found.get(key, MutantStatus.LIVE)
        found[key] = max(old, status, key=order.index)
    return found


class TestRunCampaignInProject:
    def _setup(self, tmp_path: Path) -> tuple[str, str]:
        project = tmp_path / "p.project"
        project.write_text("project", encoding="utf-8")
        return str(project), str(tmp_path / "result.xml")

    def _run(
        self, adapter: Codesys35Adapter, project: str, result: str, **kwargs: Any
    ) -> dict[tuple[str, int], MutantStatus]:
        return adapter.run_campaign_in_project(
            project, ["TS_A_Shadow"], "GW-1", "0001", result, **kwargs
        )

    def test_the_recorded_report_gives_the_hand_worked_verdicts(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        project, result = self._setup(tmp_path)

        def effect(call: dict[str, Any]) -> None:
            shutil.copy(RECORDED_RUN, result)

        fake = FakeRunScript(effect)
        statuses = self._run(_adapter(monkeypatch, fake), project, result)
        expected = _expected_statuses_of_recorded_run()
        assert (
            len(expected) == 36
        )  # 24 + 12 mutant suites of the recorded run (38 suites with the baselines)
        assert statuses == expected
        assert MutantStatus.DEAD in statuses.values()
        assert MutantStatus.LIVE in statuses.values()

    def test_the_script_is_built_from_the_arguments(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        project, result = self._setup(tmp_path)
        messages = str(tmp_path / "custom_messages.log")

        def effect(call: dict[str, Any]) -> None:
            Path(result).write_text('<testsuites tests="0" errors="0" />', encoding="utf-8")

        fake = FakeRunScript(effect)
        self._run(
            _adapter(monkeypatch, fake),
            project,
            result,
            with_credentials=False,
            remote_result_path="Remote/r.xml",
            messages_path=messages,
            profile_name="Some Profile",
        )
        (call,) = fake.calls
        assert call["project_path"] == project
        script = call["script_content"]
        for text in (project, "TS_A_Shadow", "GW-1", "0001", "Remote/r.xml", messages):
            assert repr(text) in script, text
        assert repr(result) in script or repr(Path(result).as_posix()) in script  # same file
        assert "set_specific_credentials" not in script
        assert call["profile_name"] == "Some Profile"

    @pytest.mark.parametrize(
        ("given", "passed"),
        [
            (None, ["--noUI"]),
            ([], ["--noUI"]),
            (["--flag"], ["--flag", "--noUI"]),
            (["--noUI"], ["--noUI", "--noUI"]),  # appended unconditionally; may then be twice
        ],
    )
    def test_it_passes_extra_args_with_no_ui_a_step_name_and_no_script_args(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        given: list[str] | None,
        passed: list[str],
    ) -> None:
        project, result = self._setup(tmp_path)

        def effect(call: dict[str, Any]) -> None:
            Path(result).write_text('<testsuites tests="0" errors="0" />', encoding="utf-8")

        fake = FakeRunScript(effect)
        self._run(_adapter(monkeypatch, fake), project, result, extra_args=given)
        (call,) = fake.calls
        assert call["extra_args"] == passed
        assert call["step_name"] == "campaign"
        assert not call["script_args"]
        assert call["profile_name"] is None  # the default

    def test_the_callers_extra_args_are_not_changed(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        project, result = self._setup(tmp_path)
        given = ["--flag"]

        def effect(call: dict[str, Any]) -> None:
            Path(result).write_text('<testsuites tests="0" errors="0" />', encoding="utf-8")

        self._run(_adapter(monkeypatch, FakeRunScript(effect)), project, result, extra_args=given)
        assert given == ["--flag"]

    def test_the_runtime_fault_report_is_an_empty_result(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        project, result = self._setup(tmp_path)

        def effect(call: dict[str, Any]) -> None:
            Path(result).write_text('<testsuites tests="0" errors="0" />', encoding="utf-8")

        assert self._run(_adapter(monkeypatch, FakeRunScript(effect)), project, result) == {}

    def test_baseline_failures_do_not_stop_the_parse(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        project, result = self._setup(tmp_path)
        report = (
            "<testsuites>"
            '<testsuite name="s"><testcase name="t" classname="D.Application.MUT_RUNNER.fbTestSuiteReal_T1">'  # noqa: E501
            '<failure message="bad" type="INT"/></testcase></testsuite>'
            '<testsuite name="s2"><testcase name="t" classname="D.Application.MUT_RUNNER.fbTestSuiteMutant_m_0000000a_T1"/>'  # noqa: E501
            "</testsuite></testsuites>"
        )

        def effect(call: dict[str, Any]) -> None:
            Path(result).write_text(report, encoding="utf-8")

        statuses = self._run(_adapter(monkeypatch, FakeRunScript(effect)), project, result)
        assert statuses == {("m_0000000a", 1): MutantStatus.LIVE}

    @pytest.mark.parametrize("content", [None, ""])
    def test_no_non_empty_report_is_a_missing_result_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, content: str | None
    ) -> None:
        project, result = self._setup(tmp_path)

        def effect(call: dict[str, Any]) -> None:
            if content is not None:
                Path(result).write_text(content, encoding="utf-8")

        with pytest.raises(CodesysCampaignResultMissing):
            self._run(_adapter(monkeypatch, FakeRunScript(effect)), project, result)

    def test_an_old_report_is_deleted_before_the_run(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        project, result = self._setup(tmp_path)
        shutil.copy(RECORDED_RUN, result)  # stale report from an earlier run
        seen: list[bool] = []

        def effect(call: dict[str, Any]) -> None:
            seen.append(Path(result).exists())  # nothing written: the stale file must not count

        with pytest.raises(CodesysCampaignResultMissing):
            self._run(_adapter(monkeypatch, FakeRunScript(effect)), project, result)
        assert seen == [False]

    def test_a_missing_project_is_a_file_not_found_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake = FakeRunScript()
        with pytest.raises(FileNotFoundError):
            self._run(
                _adapter(monkeypatch, fake),
                str(tmp_path / "absent.project"),
                str(tmp_path / "r.xml"),
            )
        assert fake.calls == []

    def test_no_harnesses_is_a_value_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        project, result = self._setup(tmp_path)
        fake = FakeRunScript()
        with pytest.raises(ValueError, match=r"."):
            _adapter(monkeypatch, fake).run_campaign_in_project(project, [], "GW", "0001", result)
        assert fake.calls == []


def test_the_missing_result_error_is_a_runtime_error() -> None:
    assert issubclass(scriptengine.CodesysCampaignResultMissing, RuntimeError)


# ------------------------------------------------------------------------- one-pass substitution


class TestPlaceholdersAreSubstitutedOnce:
    """Contract: a value that contains a placeholder name (e.g. a library id `__OBJECTS__`) is
    inserted literally, never substituted again."""

    def test_a_library_id_that_is_a_placeholder_name(self) -> None:
        script = _materialize(
            ScriptBuilder(),
            [_object("A", "prg", "PROGRAM A\n// __OBJECTS__ stays\n", "x := 1;")],
            library_ids=["__OBJECTS__"],
        )
        constants = _string_constants(script)
        assert "__OBJECTS__" in constants  # the library id, as given
        assert "PROGRAM A\n// __OBJECTS__ stays\n" in constants
        assert "x := 1;" in constants
        # the object payload is not a second time inside the library id: a script with the id
        # "__OBJECTS__" is the same size as one with another id of that length, plus nothing
        other = _materialize(
            ScriptBuilder(),
            [_object("A", "prg", "PROGRAM A\n// __OBJECTS__ stays\n", "x := 1;")],
            library_ids=["_OTHERNAME_"],
        )
        assert len(script) == len(other)


# TestPlaceholdersAreSubstitutedOnce: module level, not a method (Hypothesis fails a method run from
# several instances, as mutmut's repeated in-process pytest runs do).
@settings(max_examples=40, deadline=None)
@given(
    name=st.sampled_from(["__OBJECTS__", "__LIBRARY_IDS__", "__DEVICE_NAME__", "__TASKS__"]),
    around=st.text(max_size=10),
)
def test_placeholder_like_values_survive_everywhere(name: str, around: str) -> None:
    text = f"{around}{name}{around}"
    script = _materialize(
        ScriptBuilder(),
        [_object("A", "prg", text, text)],
        device_name=text,
        library_ids=[text],
    )
    constants = _string_constants(script)
    assert text in constants


# ----------------------------------------------------------------------------- the job's own files


# A stand-in CODESYS that records the raw bytes of the script it was given, then "runs" the job
# the way the Script Engine would: the script is executed in CPython with a `system` object whose
# `exit` ends the run, or (AFTER_EXIT=hang) hangs after the call, as a CODESYS that does not quit.
JOB_RUNNER = """
    import json, os, re, sys, time
    script = [a.split("=", 1)[1] for a in sys.argv if a.startswith("--runscript=")][0]
    raw = open(script, "rb").read()
    text = raw.decode("utf-8")
    found = re.search(r"'([^'\\n]*mt4plc_codesys_done_[^'\\n]*\\.marker)'", text)
    marker = None
    if found is not None:
        import ast
        marker = ast.literal_eval("'" + found.group(1) + "'")
    record = {
        "argv": sys.argv[1:],
        "script_path": script,
        "script_hex": raw.hex(),
        "marker": marker,
        "marker_at_start": os.path.exists(marker) if marker else None,
        "pid": os.getpid(),
    }
    json.dump(record, open(os.environ["REC"], "w", encoding="utf-8"))
    sys.stdout.write(os.environ.get("SAY", ""))
    sys.stdout.flush()
    if os.environ.get("MARKER_WRITE") and marker:
        written = os.environ["MARKER_WRITE"]
        open(marker + ".tmp", "w").write("" if written == "EMPTY" else written)
        os.replace(marker + ".tmp", marker)
        hang()
        os._exit(0)  # the job itself is not run: it would write its own marker over this one


    class System:
        def exit(self, code=0):
            if os.environ.get("AFTER_EXIT") == "hang":
                hang()
            raise SystemExit(code)


    namespace = {"system": System(), "__name__": "__main__"}
    try:
        exec(compile(text, script, "exec"), namespace)
    except SystemExit as stop:
        sys.exit(stop.code or 0)
    sys.exit(int(namespace.get("exit_code", 0)))
"""


def _job(tmp_path: Path, **env: str) -> Codesys35Adapter:
    return Codesys35Adapter(_stand_in(tmp_path, JOB_RUNNER), env=_env(tmp_path, **env))


def _marker_of(tmp_path: Path) -> Path:
    marker = _record(tmp_path)["marker"]
    assert marker is not None, "the script names no completion marker"
    return Path(marker)


def _run_job(tmp_path: Path, job: str, **env: str) -> subprocess.CompletedProcess[str]:
    return _job(tmp_path, **env)._run_script(str(tmp_path / "p.project"), job)


class TestStepNameAndScriptFile:
    @pytest.mark.parametrize(
        ("step", "expected"),
        [
            ("materialize", "materialize"),
            ("my step!", "my_step"),
            ("a/b\\c", "a_b_c"),
            ("--x--", "--x--"),
            ("__a__", "a"),
            ("_a b_", "a_b"),
            ("a.b", "a_b"),
            ("!!!", "script"),
            ("", "script"),
            ("run_1-2", "run_1-2"),
        ],
    )
    def test_the_step_name_is_sanitized(self, tmp_path: Path, step: str, expected: str) -> None:
        adapter = Codesys35Adapter(_stand_in(tmp_path, RECORDING), env=_env(tmp_path))
        adapter._run_script(str(tmp_path / "p.project"), "pass\n", step_name=step)
        name = Path(_record(tmp_path)["script_path"]).name
        assert re.fullmatch(rf"mt4plc_codesys_{re.escape(expected)}__.*\.py", name), name

    def test_the_default_step_name_is_script(self, tmp_path: Path) -> None:
        adapter = Codesys35Adapter(_stand_in(tmp_path, RECORDING), env=_env(tmp_path))
        adapter._run_script(str(tmp_path / "p.project"), "pass\n")
        assert Path(_record(tmp_path)["script_path"]).name.startswith("mt4plc_codesys_script__")

    def test_the_script_file_is_utf8_with_lf_and_an_import_and_a_coding_line(
        self, tmp_path: Path
    ) -> None:
        _run_job(tmp_path, "text = 'héllo €'\nsystem.exit(0)\n")
        raw = bytes.fromhex(_record(tmp_path)["script_hex"])
        text = raw.decode("utf-8")
        assert b"\r" not in raw
        assert "text = 'héllo €'" in text  # the given script, as UTF-8
        assert "import traceback" in text
        head = text.splitlines()[:2]
        assert any(re.search(r"coding[:=]\s*utf-8", line) for line in head), head

    @pytest.mark.parametrize(
        ("job", "declarations"),
        [
            ("x = 1\ny = 2\n# coding: utf-8\n", 2),  # on line 3
            ("x = 1\n", 1),
            # Quirk (contract, second review): the coding line is always added, also when the
            # given script declares it on line 1 or 2; the given declaration then follows later.
            ("# -*- coding: utf-8 -*-\nx = 1\n", 2),
            ("#!/usr/bin/env python\n# coding: utf-8\nx = 1\n", 2),
        ],
    )
    def test_the_coding_line_is_always_added_in_front_of_everything(
        self, tmp_path: Path, job: str, declarations: int
    ) -> None:
        _run_job(tmp_path, job)
        text = bytes.fromhex(_record(tmp_path)["script_hex"]).decode("utf-8")
        assert text.splitlines()[0] == "# -*- coding: utf-8 -*-"
        found = [line for line in text.splitlines() if re.search(r"coding[:=]\s*utf-8", line)]
        assert len(found) == declarations, found

    def test_the_marker_does_not_exist_at_the_start_and_all_temp_files_are_removed(
        self, tmp_path: Path
    ) -> None:
        _run_job(tmp_path, "system.exit(0)\n")
        record = _record(tmp_path)
        assert record["marker_at_start"] is False
        assert re.fullmatch(r"mt4plc_codesys_done_.*\.marker", Path(record["marker"]).name)
        assert not Path(record["marker"]).exists()
        assert not Path(record["script_path"]).exists()


class TestCompletionMarker:
    """The job writes the marker just before it ends; the adapter ends the process and takes the
    marker's integer as the result (empty -> 0)."""

    def _quick(self, tmp_path: Path, job: str) -> tuple[float, int]:
        started = time.monotonic()
        text = ""
        try:
            text = f"exit code {_run_job(tmp_path, job, AFTER_EXIT='hang').returncode}"
        except RuntimeError as error:
            text = str(error)
        elapsed = time.monotonic() - started
        match = re.search(r"exit code (\d+)", text)
        assert match is not None, text
        return elapsed, int(match.group(1))

    def test_a_job_that_ends_with_exit_zero_is_a_success_although_the_process_hangs(
        self, tmp_path: Path
    ) -> None:
        elapsed, code = self._quick(tmp_path, "system.exit(0)\n")
        assert code == 0
        assert elapsed < 40  # not the 900 s of the timeout
        assert not _marker_of(tmp_path).exists()
        pid = _record(tmp_path)["pid"]
        assert _wait_dead(pid)  # the process the adapter started is ended

    def test_exit_with_a_variable_writes_that_code(self, tmp_path: Path) -> None:
        job = "def finish(code):\n    system.exit(code)\n\nfinish(3)\n"
        elapsed, code = self._quick(tmp_path, job)
        assert code == 3
        assert elapsed < 40
        assert _wait_dead(_record(tmp_path)["pid"])

    def test_exit_one(self, tmp_path: Path) -> None:
        job = "if True:\n    system.exit(1)\n"
        _, code = self._quick(tmp_path, job)
        assert code == 1
        assert not _marker_of(tmp_path).exists()

    @pytest.mark.parametrize(("written", "code"), [("EMPTY", 0), ("0", 0), ("7", 7)])
    def test_the_marker_holds_the_result_code(
        self, tmp_path: Path, written: str, code: int
    ) -> None:
        # the stand-in writes the marker the job's `system.exit` would write and then hangs
        job = "system.exit(0)\n"
        if code == 0:
            assert _run_job(tmp_path, job, MARKER_WRITE=written).returncode == 0
        else:
            with pytest.raises(RuntimeError, match=rf"exit code {code}\."):
                _run_job(tmp_path, job, MARKER_WRITE=written)
        assert _wait_dead(_record(tmp_path)["pid"])  # the hanging process was ended
        assert not _marker_of(tmp_path).exists()

    def test_a_job_without_system_exit_ends_with_its_process(self, tmp_path: Path) -> None:
        # a job without a `system.exit` call writes no marker; the process ends by itself
        assert _run_job(tmp_path, "x = 1\n").returncode == 0

    def test_without_a_marker_the_process_exit_code_is_the_result(self, tmp_path: Path) -> None:
        with pytest.raises(RuntimeError, match=r"exit code 5\."):
            _run_job(tmp_path, "exit_code = 5\n")


class TestTheJobsErrorHook:
    def test_except_exception_with_exit_code_one_writes_the_traceback(self, tmp_path: Path) -> None:
        job = (
            "exit_code = 0\n"
            "try:\n"
            "    raise ValueError('job-boom-5')\n"
            "except Exception:\n"
            "    exit_code = 1\n"
        )
        with pytest.raises(RuntimeError) as caught:
            _run_job(tmp_path, job)
        text = str(caught.value)
        assert re.search(r"CODESYS script failed with exit code 1\.", text)
        assert "Traceback (most recent call last)" in text
        assert "ValueError: job-boom-5" in text
        assert not Path(_record(tmp_path)["script_path"]).exists()


# ----------------------------------------------------------------------------- the command line


class TestCommandLine:
    def _argv(self, tmp_path: Path, **kwargs: Any) -> list[str]:
        adapter = Codesys35Adapter(_stand_in(tmp_path, RECORDING), env=_env(tmp_path))
        adapter._run_script(str(tmp_path / "p.project"), "pass\n", **kwargs)
        argv: list[str] = _record(tmp_path)["argv"]
        return argv

    def test_the_order_of_the_options(self, tmp_path: Path) -> None:
        argv = self._argv(tmp_path, script_args=["a", "b c"], extra_args=["--extra-flag", "--z"])
        project = str(tmp_path / "p.project")
        assert argv[:2] == ["--profile=Test Profile", f"--project={project}"]
        assert argv[2].startswith("--runscript=")
        assert argv[3:] == [
            "--scriptargs",
            json.dumps(["a", "b c"]),
            "--extra-flag",
            "--z",
            "--noUI",
        ]

    def test_without_script_and_extra_arguments(self, tmp_path: Path) -> None:
        argv = self._argv(tmp_path)
        assert [a.split("=")[0] for a in argv] == [
            "--profile",
            "--project",
            "--runscript",
            "--noUI",
        ]

    @pytest.mark.parametrize("empty", [None, []])
    def test_no_script_arguments_no_scriptargs_option(self, tmp_path: Path, empty: Any) -> None:
        assert "--scriptargs" not in self._argv(tmp_path, script_args=empty)

    def test_no_ui_is_not_added_twice(self, tmp_path: Path) -> None:
        argv = self._argv(tmp_path, extra_args=["--noUI", "--other"])
        assert argv.count("--noUI") == 1
        assert argv[-2:] == ["--noUI", "--other"]

    def test_an_empty_profile_name_leaves_out_the_profile(self, tmp_path: Path) -> None:
        argv = self._argv(tmp_path, profile_name="")
        assert not [a for a in argv if a.startswith("--profile")]
        assert argv[0].startswith("--project=")

    def test_a_given_profile_name_needs_no_profiles_folder(self, tmp_path: Path) -> None:
        binary = _stand_in(tmp_path, RECORDING)
        (tmp_path / "install" / "Profiles" / "Test Profile.profile.xml").unlink()
        adapter = Codesys35Adapter(binary, env=_env(tmp_path))
        adapter._run_script(str(tmp_path / "p.project"), "pass\n", profile_name="Given")
        assert _record(tmp_path)["argv"][0] == "--profile=Given"

    def test_the_profile_is_the_file_name_without_the_suffix(self, tmp_path: Path) -> None:
        # `Path(binary).resolve().parent.parent / "Profiles"`: a path with `..` resolves too
        binary = _stand_in(tmp_path, RECORDING)
        indirect = str(Path(binary).parent / ".." / "Common" / Path(binary).name)
        Codesys35Adapter(indirect, env=_env(tmp_path))._run_script(
            str(tmp_path / "p.project"), "pass\n"
        )
        assert _record(tmp_path)["argv"][0] == "--profile=Test Profile"

    @pytest.mark.parametrize("profiles", ["none", "several", "no folder"])
    def test_without_exactly_one_profile_nothing_is_started(
        self, tmp_path: Path, profiles: str
    ) -> None:
        binary = _stand_in(tmp_path, RECORDING)
        folder = tmp_path / "install" / "Profiles"
        if profiles == "none":
            (folder / "Test Profile.profile.xml").unlink()
        elif profiles == "several":
            (folder / "Other.profile.xml").write_text("<p/>", encoding="utf-8")
        else:
            shutil.rmtree(folder)
        adapter = Codesys35Adapter(binary, env=_env(tmp_path))
        with pytest.raises(RuntimeError, match=r"Headless CODESYS execution requires an explicit"):
            adapter._run_script(str(tmp_path / "p.project"), "pass\n")
        assert not (tmp_path / "rec.json").exists()  # the stand-in was not run

    def test_other_files_in_the_profiles_folder_do_not_count(self, tmp_path: Path) -> None:
        binary = _stand_in(tmp_path, RECORDING)
        (tmp_path / "install" / "Profiles" / "notes.txt").write_text("x", encoding="utf-8")
        Codesys35Adapter(binary, env=_env(tmp_path))._run_script(str(tmp_path / "p"), "pass\n")
        assert _record(tmp_path)["argv"][0] == "--profile=Test Profile"

    @windows_only
    def test_paths_are_given_without_the_extended_prefix(self, tmp_path: Path) -> None:
        extended = "\\\\?\\" + str(tmp_path / "p.project")
        adapter = Codesys35Adapter(_stand_in(tmp_path, RECORDING), env=_env(tmp_path))
        adapter._run_script(extended, "pass\n")
        argv = _record(tmp_path)["argv"]
        assert argv[1] == f"--project={tmp_path / 'p.project'}"
        assert "\\\\?\\" not in " ".join(argv)

    def test_the_result_is_a_completed_process_with_the_command_and_the_output(
        self, tmp_path: Path
    ) -> None:
        body = """
            import sys
            sys.stdout.write("to-stdout")
            sys.stderr.write("to-stderr")
        """
        adapter = Codesys35Adapter(_stand_in(tmp_path, body), env=_env(tmp_path))
        result = adapter._run_script(str(tmp_path / "p.project"), "pass\n")
        assert isinstance(result, subprocess.CompletedProcess)
        assert result.returncode == 0
        assert result.stdout == "to-stdout"
        assert result.stderr == "to-stderr"
        command = result.args if isinstance(result.args, str) else " ".join(result.args)
        assert "--runscript=" in command
        assert command.rstrip().endswith("--noUI")
        assert '--profile="Test Profile"' in command  # run through the shell as one string

    def test_a_failure_without_output_has_no_output_section(self, tmp_path: Path) -> None:
        adapter = Codesys35Adapter(
            _stand_in(tmp_path, "import sys\nsys.exit(4)\n"), env=_env(tmp_path)
        )
        with pytest.raises(RuntimeError) as caught:
            adapter._run_script(str(tmp_path / "p.project"), "pass\n")
        assert str(caught.value).startswith("CODESYS script failed with exit code 4.")
        assert "CODESYS output:" not in str(caught.value)

    def test_stderr_is_part_of_a_failures_output(self, tmp_path: Path) -> None:
        body = """
            import sys
            sys.stderr.write("only-on-stderr-77")
            sys.exit(2)
        """
        adapter = Codesys35Adapter(_stand_in(tmp_path, body), env=_env(tmp_path))
        with pytest.raises(RuntimeError, match=r"CODESYS output:[\s\S]*only-on-stderr-77"):
            adapter._run_script(str(tmp_path / "p.project"), "pass\n")


# ----------------------------------------------------------------------------- waiting


class TestWaiting:
    def test_a_job_that_prints_a_lot_on_both_streams_still_ends(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(Codesys35Adapter, "SCRIPT_TIMEOUT_SECONDS", 20)
        body = """
            import sys
            sys.stdout.write("o" * 300000)
            sys.stderr.write("e" * 300000)
        """
        adapter = Codesys35Adapter(_stand_in(tmp_path, body), env=_env(tmp_path))
        started = time.monotonic()
        result = adapter._run_script(str(tmp_path / "p.project"), "pass\n")
        assert time.monotonic() - started < 15
        assert result.stdout == "o" * 300000
        assert result.stderr == "e" * 300000

    def test_a_timeout_reports_the_output_without_secrets_and_removes_the_files(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(Codesys35Adapter, "SCRIPT_TIMEOUT_SECONDS", 6)
        body = """
            import json, os, sys, time
            script = [a.split("=", 1)[1] for a in sys.argv if a.startswith("--runscript=")][0]
            json.dump({"script": script, "pid": os.getpid()}, open(os.environ["REC"], "w"))
            print("still working with pw-timeout-secret", flush=True)
            hang()
        """
        adapter = Codesys35Adapter(
            _stand_in(tmp_path, body), env=_env(tmp_path), secrets=("pw-timeout-secret",)
        )
        with pytest.raises(RuntimeError) as caught:
            adapter._run_script(str(tmp_path / "p.project"), "pass\n")
        text = str(caught.value)
        assert re.search(r"CODESYS script did not signal completion within \d+ seconds", text)
        assert "still working with ***" in text
        assert "pw-timeout-secret" not in text
        record = json.loads((tmp_path / "rec.json").read_text(encoding="utf-8"))
        assert _wait_dead(record["pid"])
        assert not Path(record["script"]).exists()


# ----------------------------------------------------------------------------- killing the tree


SLEEPER = """
    import json, os, sys, time
    script = [a.split("=", 1)[1] for a in sys.argv if a.startswith("--runscript=")][0]
    json.dump({"script": script, "pid": os.getpid()}, open(os.environ["REC"], "w"))
    hang(120)  # until the test kills it, never by itself
"""

REAL_RUN = subprocess.run
REAL_POPEN = subprocess.Popen


def _taskkill_tokens(command: Any) -> list[str]:
    return [str(t) for t in command] if isinstance(command, (list, tuple)) else str(command).split()


def _is_taskkill(command: Any) -> bool:
    tokens = _taskkill_tokens(command)
    return bool(tokens) and "taskkill" in tokens[0].lower()


class _SpiedPopen(REAL_POPEN):  # type: ignore[type-arg]
    started: ClassVar[list[int]] = []
    killed: ClassVar[list[int]] = []
    instances: ClassVar[list[Any]] = []

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.started.append(self.pid)
        self.instances.append(self)

    def kill(self) -> None:
        self.killed.append(self.pid)
        super().kill()


@windows_only
class TestKillingTheTree:
    """Contract: `taskkill /F /T /PID <pid>` (exit code ignored), then `process.kill()` if the
    process is still running; a `taskkill` that cannot start leaves `_run_script` as `OSError`.

    ``subprocess.run`` is replaced for the `taskkill` command only; the stand-in waits until it is
    killed (cleanup kills it), and the 6 s timeout leaves room for a slow start under load.
    """

    def _setup(
        self, monkeypatch: pytest.MonkeyPatch, fake_taskkill: Callable[[Any], Any]
    ) -> list[Any]:
        monkeypatch.setattr(Codesys35Adapter, "SCRIPT_TIMEOUT_SECONDS", 6)
        seen: list[Any] = []

        def run(command: Any, *args: Any, **kwargs: Any) -> Any:
            if _is_taskkill(command):
                seen.append(command)
                return fake_taskkill(command)
            return REAL_RUN(command, *args, **kwargs)

        monkeypatch.setattr(subprocess, "run", run)
        _SpiedPopen.started.clear()
        _SpiedPopen.killed.clear()
        _SpiedPopen.instances.clear()
        monkeypatch.setattr(subprocess, "Popen", _SpiedPopen)
        return seen

    def _cleanup(self, tmp_path: Path) -> None:
        record = tmp_path / "rec.json"
        if record.exists():
            pid = json.loads(record.read_text(encoding="utf-8"))["pid"]
            REAL_RUN(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, check=False)
        for process in _SpiedPopen.instances:  # leave nothing running or open
            process.kill()
            process.wait()
            for stream in (process.stdin, process.stdout, process.stderr):
                if stream is not None:
                    stream.close()

    def test_a_failing_taskkill_is_ignored_and_the_process_is_then_killed_directly(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        seen = self._setup(
            monkeypatch,
            lambda command: subprocess.CompletedProcess(command, 128, "", "ERROR: not found"),
        )
        adapter = Codesys35Adapter(_stand_in(tmp_path, SLEEPER), env=_env(tmp_path))
        try:
            with pytest.raises(RuntimeError, match=r"did not signal completion"):
                adapter._run_script(str(tmp_path / "p.project"), "pass\n")
            killed = list(_SpiedPopen.killed)
        finally:
            self._cleanup(tmp_path)
        assert len(seen) == 1
        tokens = _taskkill_tokens(seen[0])
        assert [t.upper() for t in tokens[1:4]] == ["/F", "/T", "/PID"]
        assert tokens[4] == str(_SpiedPopen.started[0])  # the process the adapter started
        assert killed == [_SpiedPopen.started[0]]  # still running: killed directly
        record = json.loads((tmp_path / "rec.json").read_text(encoding="utf-8"))
        assert not Path(record["script"]).exists()  # temp files removed

    def test_a_taskkill_that_cannot_start_leaves_run_script_as_an_os_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def cannot_start(command: Any) -> Any:
            msg = "taskkill cannot be started"
            raise OSError(msg)

        self._setup(monkeypatch, cannot_start)
        adapter = Codesys35Adapter(_stand_in(tmp_path, SLEEPER), env=_env(tmp_path))
        try:
            with pytest.raises(OSError, match=r"taskkill cannot be started") as caught:
                adapter._run_script(str(tmp_path / "p.project"), "pass\n")
        finally:
            self._cleanup(tmp_path)
        assert not isinstance(caught.value, RuntimeError)
        record = json.loads((tmp_path / "rec.json").read_text(encoding="utf-8"))
        assert not Path(record["script"]).exists()  # the temp files are still removed
