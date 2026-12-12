"""Clean-room tests of the scriptengine's "Mutation triage clauses (checkpoint 3)": S-U2 to S-U8.

docs/contracts/codesys-scriptengine.md. (S-U9 is the S-T10 test in
``test_scriptengine_drain_text``.)
The process tests use the S-T7 stand-in of ``test_scriptengine.py`` (``.cmd`` on Windows,
``#!/bin/sh`` on POSIX), which here reads the marker and error file paths from the script text
and writes those files itself.

Expected texts are the contract's, or the contract's replacement rules applied by hand.
"""

from __future__ import annotations

import builtins
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

import pytest

from mt4plc.platforms.codesys import scriptengine
from mt4plc.platforms.codesys.scriptengine import Codesys35Adapter, ScriptBuilder
from tests.unit.platforms.codesys.test_scriptengine import (
    AMBIGUOUS,
    DUMP,
    FakeRunScript,
    _adapter,
    _env,
    _materialize,
    _stand_in,
)


@pytest.fixture(autouse=True)
def _short_drain_join(monkeypatch: pytest.MonkeyPatch) -> None:
    """A stand-in that leaves a grandchild holding the pipes must not cost 30 s per reader."""
    monkeypatch.setattr(scriptengine._Drain, "JOIN_SECONDS", 3.0)


# ----------------------------------------------------------------------------- S-U2 _kill_tree


class FakeProcess:
    """``pid``, ``poll`` and ``kill``; ``events`` is the order of the calls."""

    def __init__(self, events: list[str], pid: int = 4321, *, alive: bool = True) -> None:
        self.events = events
        self.pid = pid
        self.alive = alive
        self.kills = 0

    def poll(self) -> int | None:
        self.events.append("poll")
        return None if self.alive else 0

    def kill(self) -> None:
        self.events.append("kill")
        self.kills += 1
        self.alive = False


class RecordingRun:
    """A ``subprocess.run`` that records its calls; ``ends_the_process`` makes taskkill succeed."""

    def __init__(self, process: FakeProcess, *, ends_the_process: bool = False) -> None:
        self.process = process
        self.ends_the_process = ends_the_process
        self.calls: list[tuple[Any, dict[str, Any]]] = []
        self.error: BaseException | None = None

    def __call__(self, command: Any, *args: Any, **kwargs: Any) -> Any:
        assert not args
        self.calls.append((command, kwargs))
        self.process.events.append("taskkill")
        if self.error is not None:
            raise self.error
        if self.ends_the_process:
            self.process.alive = False
        return subprocess.CompletedProcess(command, 0, b"", b"")


def kill_tree(
    monkeypatch: pytest.MonkeyPatch, process: FakeProcess, run: RecordingRun, os_name: str
) -> None:
    """One call of ``_kill_tree`` with ``os.name`` (the module's ``os``) set only around it."""
    original = os.name
    with monkeypatch.context() as patch:
        patch.setattr(os, "name", os_name)  # the module `os` that scriptengine uses
        patch.setattr(subprocess, "run", run)
        scriptengine._kill_tree(process)  # type: ignore[arg-type]
    assert os.name == original


class TestSU2KillTree:
    @pytest.mark.parametrize("pid", [4321, 7, 123456])
    def test_on_nt_taskkill_runs_with_the_exact_arguments_and_then_the_process_is_killed(
        self, monkeypatch: pytest.MonkeyPatch, pid: int
    ) -> None:
        events: list[str] = []
        process = FakeProcess(events, pid)
        run = RecordingRun(process)
        kill_tree(monkeypatch, process, run, "nt")
        assert run.calls == [
            (["taskkill", "/F", "/T", "/PID", str(pid)], {"capture_output": True, "check": False})
        ]
        assert process.kills == 1
        assert events.index("taskkill") < events.index("kill")

    def test_the_process_that_taskkill_ended_is_not_killed_again(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        events: list[str] = []
        process = FakeProcess(events)
        run = RecordingRun(process, ends_the_process=True)
        kill_tree(monkeypatch, process, run, "nt")
        assert len(run.calls) == 1
        assert process.kills == 0  # `poll()` is asked after taskkill ran
        assert events[0] == "taskkill"
        assert "poll" in events

    def test_a_process_that_is_already_gone_still_gets_taskkill_but_no_kill(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        process = FakeProcess([], alive=False)
        run = RecordingRun(process)
        kill_tree(monkeypatch, process, run, "nt")
        assert len(run.calls) == 1
        assert process.kills == 0

    @pytest.mark.parametrize("os_name", ["posix", "java", "NT", "nt "])
    def test_with_any_other_os_name_no_taskkill_runs_but_the_process_is_killed(
        self, monkeypatch: pytest.MonkeyPatch, os_name: str
    ) -> None:
        process = FakeProcess([])
        run = RecordingRun(process)
        kill_tree(monkeypatch, process, run, os_name)
        assert run.calls == []
        assert process.kills == 1

    def test_with_another_os_name_an_ended_process_is_not_killed(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        process = FakeProcess([], alive=False)
        run = RecordingRun(process)
        kill_tree(monkeypatch, process, run, "posix")
        assert run.calls == []
        assert process.kills == 0

    def test_a_taskkill_that_cannot_start_leaves_as_an_os_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        process = FakeProcess([])
        run = RecordingRun(process)
        run.error = OSError("taskkill cannot be started")
        with pytest.raises(OSError, match="taskkill cannot be started"):
            kill_tree(monkeypatch, process, run, "nt")


# ----------------------------------------------------------------------------- the process stand-in

# Writes what the environment says, in this order: the error file (ERR_HEX, bytes in hex), stdout
# (OUT), stderr (ERR), the marker (MARKER_HEX); then hangs (HANG) or sleeps (SLEEP) and exits EXIT.
# It records the script path and the script's raw bytes (hex) in REC.
JOB_STAND_IN = r"""
    import ast, json, os, re, sys, time
    script = [a.split("=", 1)[1] for a in sys.argv if a.startswith("--runscript=")][0]
    raw = open(script, "rb").read()
    text = raw.decode("utf-8")

    def named(pattern):
        found = re.search(pattern, text)
        return ast.literal_eval(found.group(1)) if found else None

    error_path = named(r"('[^'\n]*mt4plc_codesys_error_[^'\n]*\.log')")
    marker_path = named(r"('[^'\n]*mt4plc_codesys_done_[^'\n]*\.marker')")
    record = {"script_path": script, "script_hex": raw.hex(), "argv": sys.argv[1:]}
    json.dump(record, open(os.environ["REC"], "w", encoding="utf-8"))
    if os.environ.get("ERR_HEX") is not None and error_path:
        open(error_path, "wb").write(bytes.fromhex(os.environ["ERR_HEX"]))
    sys.stdout.write(os.environ.get("OUT", ""))
    sys.stdout.flush()
    sys.stderr.write(os.environ.get("ERR", ""))
    sys.stderr.flush()
    if os.environ.get("MARKER_HEX") is not None and marker_path:
        open(marker_path + ".tmp", "wb").write(bytes.fromhex(os.environ["MARKER_HEX"]))
        os.replace(marker_path + ".tmp", marker_path)
    if os.environ.get("HANG"):
        hang(60)
    if os.environ.get("SLEEP"):
        time.sleep(float(os.environ["SLEEP"]))
    sys.exit(int(os.environ.get("EXIT", "0")))
"""

JOB = "system.exit(0)\n"  # a job with an exit call: its script names the marker file


def hexed(text: str) -> str:
    return text.encode("utf-8").hex()


def adapter_for(tmp_path: Path, *, on_log: Any = None, **env: str) -> Codesys35Adapter:
    kwargs: dict[str, Any] = {} if on_log is None else {"on_log": on_log}
    return Codesys35Adapter(_stand_in(tmp_path, JOB_STAND_IN), env=_env(tmp_path, **env), **kwargs)


def record_of(tmp_path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((tmp_path / "rec.json").read_text(encoding="utf-8"))
    return data


def script_bytes(tmp_path: Path) -> bytes:
    return bytes.fromhex(record_of(tmp_path)["script_hex"])


def run_job(
    tmp_path: Path, job: str = JOB, *, step_name: str = "script", **env: str
) -> subprocess.CompletedProcess[str]:
    return adapter_for(tmp_path, **env)._run_script(
        str(tmp_path / "p.project"), job, step_name=step_name
    )


def failure_message(tmp_path: Path, job: str = JOB, **env: str) -> str:
    with pytest.raises(RuntimeError) as caught:
        run_job(tmp_path, job, **env)
    return str(caught.value)


@pytest.fixture
def own_temp_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The temp folder of the adapter's files: an existing folder of its own."""
    folder = tmp_path / "temp-folder"
    folder.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(folder))
    return folder


# ----------------------------------------------------------------------------- S-U3 script file

CODING = "# -*- coding: utf-8 -*-\nimport traceback\n"
HOOK_PREFIX = "__plcmutation_error_path = "
HOOK_REST = (
    "\ndef _plcmutation_report_error(error):\n"
    "    with open(__plcmutation_error_path, 'w') as error_log:\n"
    "        error_log.write(traceback.format_exc())\n"
)

CONTRACT_EXAMPLE = (
    "try:\n    pass\nexcept Exception:\n    exit_code = 1\n"
    "def f(code):\n    system.exit(code)\n"
    "system.exit(0)\n"
    "if x:\n    system.exit(1)\n"
)


def expected_job(marker: str) -> str:
    """The contract's example result for ``CONTRACT_EXAMPLE``; ``marker`` is ``repr(<marker>)``."""
    return (
        "try:\n    pass\nexcept Exception as error:\n    _plcmutation_report_error(error)\n"
        "    exit_code = 1\n"
        "def f(code):\n"
        f"    with open({marker}, 'w') as marker:\n        marker.write(str(code))\n"
        "    system.exit(code)\n"
        f"with open({marker}, 'w') as marker:\n    marker.write('0')\n"
        "system.exit(0)\n"
        "if x:\n"
        f"    with open({marker}, 'w') as marker:\n        marker.write('1')\n"
        "    system.exit(1)\n"
    )


def split_script(data: bytes) -> tuple[str, str, str]:
    """(the repr of the error file, the repr of the marker file, the text after the hook)."""
    text = data.decode("utf-8")
    assert text.startswith(CODING)
    rest = text[len(CODING) :]
    assert rest.startswith(HOOK_PREFIX)
    line_end = rest.index("\n")
    error_repr = rest[len(HOOK_PREFIX) : line_end]
    assert rest[line_end:].startswith(HOOK_REST)
    job = rest[line_end + len(HOOK_REST) :]
    marker_repr = job.split("with open(", 1)[1].split(", 'w')", 1)[0]
    return error_repr, marker_repr, job


class TestSU3ScriptFile:
    def test_the_file_is_exactly_the_additions_and_the_replacements_of_the_contract(
        self, tmp_path: Path, own_temp_folder: Path
    ) -> None:
        run_job(tmp_path, CONTRACT_EXAMPLE, step_name="X-aX")
        error_repr, marker_repr, job = split_script(script_bytes(tmp_path))
        assert job == expected_job(marker_repr)
        # the names: <temp folder>/mt4plc_codesys_error_<random>.log, ..._done_<random>.marker
        error_file = Path(eval(error_repr))  # a repr of a path, written by the adapter
        marker_file = Path(eval(marker_repr))
        assert repr(str(error_file)) == error_repr
        assert repr(str(marker_file)) == marker_repr
        assert os.path.samefile(error_file.parent, own_temp_folder)
        assert os.path.samefile(marker_file.parent, own_temp_folder)
        assert error_file.name.startswith("mt4plc_codesys_error_")
        assert error_file.name.endswith(".log")
        assert len(error_file.name) > len("mt4plc_codesys_error_.log")  # a random part
        assert marker_file.name.startswith("mt4plc_codesys_done_")
        assert marker_file.name.endswith(".marker")
        assert len(marker_file.name) > len("mt4plc_codesys_done_.marker")

    @pytest.mark.parametrize(
        ("step", "expected"),
        [("X-aX", "X-aX"), ("_X-aX_", "X-aX"), ("__a_b__", "a_b"), ("-a-", "-a-")],
    )
    def test_the_name_starts_with_the_step_and_ends_with_py(
        self, tmp_path: Path, own_temp_folder: Path, step: str, expected: str
    ) -> None:
        run_job(tmp_path, step_name=step)
        script = Path(record_of(tmp_path)["script_path"])
        assert script.name.startswith(f"mt4plc_codesys_{expected}__")
        assert script.name.endswith(".py")
        assert os.path.samefile(script.parent, own_temp_folder)

    def test_replacement_three_also_matches_an_indented_exit_zero(
        self, tmp_path: Path, own_temp_folder: Path
    ) -> None:
        # the contract's quirk: its two lines are written without the indent
        run_job(tmp_path, "if x:\n    system.exit(0)\n")
        _, marker_repr, job = split_script(script_bytes(tmp_path))
        assert job == (
            f"if x:\n    with open({marker_repr}, 'w') as marker:\n    marker.write('0')\n"
            "system.exit(0)\n"
        )

    def test_a_job_without_the_patterns_is_only_prefixed(
        self, tmp_path: Path, own_temp_folder: Path
    ) -> None:
        run_job(tmp_path, "x = 1\n# no exit here\n")
        text = script_bytes(tmp_path).decode("utf-8")
        assert text.startswith(CODING + HOOK_PREFIX)
        assert text.endswith(HOOK_REST + "x = 1\n# no exit here\n")

    def test_the_replacements_are_applied_in_order_and_every_occurrence(
        self, tmp_path: Path, own_temp_folder: Path
    ) -> None:
        job = "system.exit(1)\n    system.exit(1)\nexcept Exception:\n    exit_code = 1\n"
        run_job(tmp_path, job)
        _, marker_repr, text = split_script(script_bytes(tmp_path))
        # `system.exit(1)` with no indent matches none of the four patterns except none:
        # replacement 4 needs four spaces in front; the indented one is replaced.
        assert text == (
            "system.exit(1)\n"
            f"    with open({marker_repr}, 'w') as marker:\n        marker.write('1')\n"
            "    system.exit(1)\n"
            "except Exception as error:\n    _plcmutation_report_error(error)\n    exit_code = 1\n"
        )

    def test_the_script_file_is_removed_afterwards(
        self, tmp_path: Path, own_temp_folder: Path
    ) -> None:
        run_job(tmp_path)
        assert not Path(record_of(tmp_path)["script_path"]).exists()
        assert list(own_temp_folder.iterdir()) == []


# ----------------------------------------------------------------------------- S-U4 coding line


class TestSU4TheCodingLineRule:
    @staticmethod
    def first_lines(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, folder: str) -> list[str]:
        temp = tmp_path / folder
        temp.mkdir(parents=True)
        monkeypatch.setattr(tempfile, "tempdir", str(temp))
        run_job(tmp_path / "run")
        return script_bytes(tmp_path / "run").decode("utf-8").split("\n")[:3]

    @pytest.fixture(autouse=True)
    def _run_folder(self, tmp_path: Path) -> None:
        (tmp_path / "run").mkdir()

    def test_a_temp_folder_with_both_words_leaves_the_line_out(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        lines = self.first_lines(tmp_path, monkeypatch, "coding-utf-8")
        assert lines[0] == "import traceback"
        assert lines[1].startswith(HOOK_PREFIX)

    def test_both_words_in_different_parts_of_the_path_count_too(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        lines = self.first_lines(tmp_path, monkeypatch, "coding/utf-8")
        assert lines[0] == "import traceback"

    @pytest.mark.parametrize("folder", ["utf-8", "coding", "Coding-UTF-8", "coding-utf8"])
    def test_one_word_only_or_other_case_gives_the_coding_line(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, folder: str
    ) -> None:
        lines = self.first_lines(tmp_path, monkeypatch, folder)
        assert lines[0] == "# -*- coding: utf-8 -*-"
        assert lines[1] == "import traceback"


# ----------------------------------------------------------------------------- S-U5 exact texts


class TestSU5ExactTexts:
    def test_without_a_unique_profile_the_error_text_is_exact(self, tmp_path: Path) -> None:
        binary = _stand_in(tmp_path, JOB_STAND_IN)
        (tmp_path / "install" / "Profiles" / "Test Profile.profile.xml").unlink()
        with pytest.raises(RuntimeError) as caught:
            Codesys35Adapter(binary, env=_env(tmp_path))._run_script(str(tmp_path / "p"), "pass\n")
        assert str(caught.value) == (
            "Headless CODESYS execution requires an explicit profile when it cannot identify a "
            "unique installed profile"
        )

    def test_with_two_profiles_the_error_text_is_the_same(self, tmp_path: Path) -> None:
        binary = _stand_in(tmp_path, JOB_STAND_IN)
        (tmp_path / "install" / "Profiles" / "Other.profile.xml").write_text(
            "<p/>", encoding="utf-8"
        )
        with pytest.raises(RuntimeError) as caught:
            Codesys35Adapter(binary, env=_env(tmp_path))._run_script(str(tmp_path / "p"), "pass\n")
        assert str(caught.value).startswith("Headless CODESYS execution requires an explicit")
        assert str(caught.value).endswith("unique installed profile")

    @pytest.mark.parametrize(
        ("profile_name", "profile_items"),
        [
            (None, ["--profile", "Test Profile"]),  # the one profile of the stand-in's folder
            ("Given", ["--profile", "Given"]),
            ("Given Name", ["--profile", "Given Name"]),  # list2cmdline quotes it
            ("", []),  # an empty name leaves --profile out
        ],
    )
    def test_on_log_gets_executing_and_the_list2cmdline_text(
        self, tmp_path: Path, profile_name: str | None, profile_items: list[str]
    ) -> None:
        logged: list[str] = []
        adapter = adapter_for(tmp_path, on_log=logged.append)
        project = str(tmp_path / "p.project")
        adapter._run_script(project, "pass\n", profile_name=profile_name)
        script = record_of(tmp_path)["script_path"]
        command = [
            _binary(tmp_path),
            *profile_items,
            f"--project={project}",
            f"--runscript={script}",
            "--noUI",
        ]
        executing = [m for m in logged if m.startswith("Executing:")]
        assert executing == ["Executing: " + subprocess.list2cmdline([str(c) for c in command])]

    def test_the_script_arguments_and_the_extra_arguments_are_in_the_logged_list(
        self, tmp_path: Path
    ) -> None:
        logged: list[str] = []
        adapter = adapter_for(tmp_path, on_log=logged.append)
        project = str(tmp_path / "p.project")
        adapter._run_script(
            project, "pass\n", script_args=["a", "b c"], extra_args=["--x", "--noUI", "--y"]
        )
        script = record_of(tmp_path)["script_path"]
        command = [
            _binary(tmp_path),
            "--profile",
            "Test Profile",
            f"--project={project}",
            f"--runscript={script}",
            "--scriptargs",
            json.dumps(["a", "b c"]),
            "--x",
            "--noUI",
            "--y",
        ]
        assert [m for m in logged if m.startswith("Executing:")] == [
            "Executing: " + subprocess.list2cmdline(command)
        ]


def _binary(tmp_path: Path) -> str:
    install = tmp_path / "install" / "Common"
    return str(next(p for p in install.iterdir() if p.name.startswith("CODESYS")))


# ----------------------------------------------------------------------------- S-U6 results


class TestSU6ResultsAndFailures:
    def test_exit_zero_without_a_marker_is_the_result_with_the_command_and_both_streams(
        self, tmp_path: Path
    ) -> None:
        project = str(tmp_path / "p.project")
        result = adapter_for(tmp_path, OUT="job-stdout", ERR="job-stderr")._run_script(
            project, "pass\n"
        )
        assert isinstance(result, subprocess.CompletedProcess)
        assert result.returncode == 0
        assert result.stdout == "job-stdout"
        assert result.stderr == "job-stderr"
        script = record_of(tmp_path)["script_path"]
        profile = '--profile="Test Profile"'
        assert isinstance(result.args, str)
        assert result.args.count(profile) == 1
        without_profile = " ".join(result.args.replace(profile, "").split())
        rest = [_binary(tmp_path), f"--project={project}", f"--runscript={script}", "--noUI"]
        assert without_profile == " ".join(subprocess.list2cmdline(rest).split())

    def test_a_failure_with_both_streams_has_exactly_one_line_break_between_them(
        self, tmp_path: Path
    ) -> None:
        # the job writes `1` to the marker, writes OUT and ERR, and keeps running
        message = failure_message(tmp_path, OUT="OUT", ERR="ERR", MARKER_HEX=hexed("1"), HANG="1")
        assert message == "CODESYS script failed with exit code 1.\nCODESYS output:\nOUT\nERR"

    @pytest.mark.parametrize(
        ("out", "err", "tail"),
        [("OUT", "", "OUT"), ("", "ERR", "ERR")],
        ids=["stdout only", "stderr only"],
    )
    def test_a_failure_with_one_stream_has_no_extra_separator(
        self, tmp_path: Path, out: str, err: str, tail: str
    ) -> None:
        message = failure_message(tmp_path, OUT=out, ERR=err, EXIT="4")
        assert message == f"CODESYS script failed with exit code 4.\nCODESYS output:\n{tail}"

    def test_a_failure_without_any_output_has_no_output_part(self, tmp_path: Path) -> None:
        assert failure_message(tmp_path, EXIT="4") == "CODESYS script failed with exit code 4."


# S-U6 item 3: the traceback of the script (E is the error file's text).
E_PLAIN = "  Traceback (most recent call last):\n    KeyError: e\n\n"
E_BYTES = b"caf\xc3\xa9 \xff"
E_DECODED = "café \ufffd"  # UTF-8, the undecodable byte is U+FFFD


class TestSU6Traceback:
    def test_an_exit_with_code_n_and_no_marker_appends_the_error_file_unstripped(
        self, tmp_path: Path
    ) -> None:
        message = failure_message(tmp_path, OUT="OUT", ERR="ERR", ERR_HEX=hexed(E_PLAIN), EXIT="3")
        assert message == (
            "CODESYS script failed with exit code 3.\nCODESYS output:\nOUT\nERR"
            "\nCODESYS script traceback:\n" + E_PLAIN
        )

    def test_a_marker_with_code_n_appends_the_stripped_error_file(self, tmp_path: Path) -> None:
        message = failure_message(
            tmp_path,
            OUT="OUT",
            ERR="ERR",
            ERR_HEX=hexed(E_PLAIN),
            MARKER_HEX=hexed("3"),
            HANG="1",
        )
        assert message == (
            "CODESYS script failed with exit code 3.\nCODESYS output:\nOUT\nERR"
            "\nCODESYS script traceback:\n" + E_PLAIN.strip()
        )

    @pytest.mark.parametrize("blank", ["", "   ", "\n", " \n\t\n"])
    def test_a_marker_with_a_blank_error_file_leaves_stderr_unchanged(
        self, tmp_path: Path, blank: str
    ) -> None:
        message = failure_message(
            tmp_path, OUT="OUT", ERR="ERR", ERR_HEX=hexed(blank), MARKER_HEX=hexed("3"), HANG="1"
        )
        assert message == "CODESYS script failed with exit code 3.\nCODESYS output:\nOUT\nERR"
        assert "CODESYS script traceback:" not in message

    def test_a_marker_without_an_error_file_leaves_stderr_unchanged(self, tmp_path: Path) -> None:
        message = failure_message(tmp_path, OUT="OUT", ERR="ERR", MARKER_HEX=hexed("3"), HANG="1")
        assert message == "CODESYS script failed with exit code 3.\nCODESYS output:\nOUT\nERR"

    def test_a_timeout_appends_the_error_file_unstripped(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(Codesys35Adapter, "SCRIPT_TIMEOUT_SECONDS", 6)
        message = failure_message(tmp_path, OUT="OUT", ERR="ERR", ERR_HEX=hexed(E_PLAIN), HANG="1")
        assert message.startswith("CODESYS script did not signal completion within")
        assert "CODESYS output:\nOUT\nERR\nCODESYS script traceback:\n" + E_PLAIN in message

    @pytest.mark.parametrize("mode", ["exit", "marker", "timeout"])
    def test_the_error_file_is_read_as_utf8_with_replacement(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        request: pytest.FixtureRequest,
        mode: str,
    ) -> None:
        env = {"OUT": "OUT", "ERR": "ERR", "ERR_HEX": E_BYTES.hex()}
        if mode == "exit":
            env["EXIT"] = "3"
        elif mode == "marker":
            env.update(MARKER_HEX=hexed("3"), HANG="1")
        else:
            monkeypatch.setattr(Codesys35Adapter, "SCRIPT_TIMEOUT_SECONDS", 6)
            env["HANG"] = "1"
        # The stand-in is written first: under the Windows defaults its text file would get CRLF
        # line ends, and on POSIX `#!/bin/sh\r` is not an interpreter. The defaults apply from here.
        adapter = adapter_for(tmp_path, **env)
        request.getfixturevalue("windows_text_defaults")
        with pytest.raises(RuntimeError) as caught:
            adapter._run_script(str(tmp_path / "p.project"), JOB)
        message = str(caught.value)
        assert "\nCODESYS script traceback:\n" + E_DECODED in message
        assert message.endswith(E_DECODED)


class TestSU6TimingAndTheMarker:
    @pytest.fixture
    def sleeps(self, monkeypatch: pytest.MonkeyPatch) -> list[float]:
        calls: list[float] = []
        real_sleep = time.sleep

        def recording_sleep(seconds: float) -> None:
            calls.append(seconds)
            real_sleep(min(seconds, 0.05))  # the same checks, sooner

        monkeypatch.setattr(scriptengine, "time", _TimeProxy(sleep=recording_sleep))
        return calls

    def test_between_two_checks_it_sleeps_exactly_a_quarter_of_a_second(
        self, tmp_path: Path, sleeps: list[float]
    ) -> None:
        # a job that runs for a while without a marker: it is checked several times
        result = adapter_for(tmp_path, SLEEP="1")._run_script(str(tmp_path / "p.project"), "pass\n")
        assert result.returncode == 0
        assert sleeps
        assert set(sleeps) == {0.25}

    def test_the_timeout_check_is_greater_or_equal_to_the_deadline(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # a constant clock and a timeout of 0: the first check while the job runs times out
        monkeypatch.setattr(Codesys35Adapter, "SCRIPT_TIMEOUT_SECONDS", 0)
        monkeypatch.setattr(
            scriptengine, "time", _TimeProxy(monotonic=lambda: 1000.0, sleep=lambda s: None)
        )
        with pytest.raises(RuntimeError) as caught:
            adapter_for(tmp_path, HANG="1")._run_script(str(tmp_path / "p.project"), "pass\n")
        assert str(caught.value).startswith("CODESYS script did not signal completion within")

    def test_before_the_deadline_there_is_no_timeout(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # the control: the same constant clock, a timeout of one second: the job ends by itself
        monkeypatch.setattr(Codesys35Adapter, "SCRIPT_TIMEOUT_SECONDS", 1)
        monkeypatch.setattr(scriptengine, "time", _TimeProxy(monotonic=lambda: 1000.0))
        result = adapter_for(tmp_path, SLEEP="0.5")._run_script(str(tmp_path / "p.project"), "x\n")
        assert result.returncode == 0


class _TimeProxy:
    """The ``time`` module as the scriptengine sees it, with some functions replaced."""

    def __init__(self, **replaced: Any) -> None:
        self._replaced = replaced

    def __getattr__(self, name: str) -> Any:
        if name in self._replaced:
            return self._replaced[name]
        return getattr(time, name)


def test_su6_item6_contrived_a_marker_with_an_arabic_indic_digit_is_read_as_utf8(
    tmp_path: Path,
) -> None:
    # Contrived (the author may drop it): U+0663 is a digit `int()` accepts. As UTF-8 it is the
    # two bytes D9 A3: read as cp1252 they would not be an int, and the run would not fail with 3.
    message = failure_message(tmp_path, MARKER_HEX=hexed("\u0663"), HANG="1")
    assert message == "CODESYS script failed with exit code 3."


# ----------------------------------------------------------------------------- S-U7 built-in open


def windows_open(file: Any, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
    """The built-in ``open`` with the defaults of a Windows machine (cp1252 and CRLF)."""
    arguments = list(args)
    names = ("buffering", "encoding", "errors", "newline")
    given = dict(zip(names, arguments, strict=False))
    given.update(kwargs)
    if "b" not in mode:
        if given.get("encoding") is None:
            given["encoding"] = "cp1252"
        if given.get("newline") is None and any(c in mode for c in "wax"):
            given["newline"] = "\r\n"
    return builtins.open(file, mode, **given)


class TestSU7BuiltInOpen:
    def test_the_script_file_is_utf8_with_lf(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(scriptengine, "open", windows_open, raising=False)
        # the stand-in records the file's bytes, the file is removed after the run
        adapter_for(tmp_path)._run_script(
            str(tmp_path / "p.project"), "# Prüfung \u2713\nsystem.exit(0)\n"
        )
        data = script_bytes(tmp_path)
        assert "# Prüfung \u2713\n".encode() in data
        assert b"\r" not in data

    def test_the_recovered_build_text_is_appended_as_utf8_with_crlf_line_ends(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(scriptengine, "open", windows_open, raising=False)
        messages = tmp_path / "msgs.log"
        error_text = (
            "CODESYS script failed with exit code 1. CODESYS output:\n"
            f"Build complete -- 0 errors - Prüfung \u2713\n{AMBIGUOUS}"
        )

        def effect(call: dict[str, Any]) -> None:
            messages.write_bytes(DUMP.encode("utf-8"))
            raise RuntimeError(error_text)

        _adapter(monkeypatch, FakeRunScript(effect)).validate_project_build(
            str(tmp_path / "p.project"), str(messages), str(tmp_path / "inv.txt")
        )
        appended = (
            "\nCODESYS PROCESS OUTPUT\n" + error_text + "\n\nBUILD RESULT\nPASSED\n"
            "Compiler output confirmed 0 errors; the headless Script Engine did not expose "
            "build messages.\n"
        )
        # S-T5 quirk: no `newline`, so on a Windows machine each `\n` is written as `\r\n`
        assert messages.read_bytes() == DUMP.encode("utf-8") + appended.replace(
            "\n", "\r\n"
        ).encode("utf-8")
        assert "Prüfung \u2713".encode() in messages.read_bytes()


# ----------------------------------------------------------------------------- S-U8 templates


@pytest.mark.usefixtures("windows_text_defaults")
def test_su8_the_materialize_template_is_read_as_utf8() -> None:
    script = _materialize(ScriptBuilder(), [])
    assert "u'co\u267be'" in script  # u'co♻e' (U+267B), not mojibake
    assert "\u00e2\u2122\u00bb" not in script
