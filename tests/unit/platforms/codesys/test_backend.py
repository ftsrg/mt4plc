"""The two pure parts of the real tool backend (phase 4 review L4).

``ToolBackend`` itself drives c4-cli, CODESYS 3.5 and the virtual PLC (``pytest -m codesys``);
these are the parts that decide something without a tool: how a tool command's failure is
reported, and what the installation folder says about the CODESYS 3.5 version.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from mt4plc.errors import ToolFailure
from mt4plc.platforms.codesys.backend import installation_versions, run_logged


def _completed(returncode: int, stdout: str = "", stderr: str = "") -> Any:
    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, returncode, stdout, stderr)

    return run


def _raises(error: BaseException) -> Any:
    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        raise error

    return run


def test_a_command_that_succeeds_leaves_its_output_in_the_log(tmp_path: Path) -> None:
    log = tmp_path / "restore.log"
    run_logged(["c4"], log, "c4-cli library restore", 900, run=_completed(0, "out\n", "err\n"))
    assert log.read_text(encoding="utf-8") == "out\nerr\n"


def test_a_command_that_fails_is_a_tool_failure_naming_the_log(tmp_path: Path) -> None:
    log = tmp_path / "restore.log"
    with pytest.raises(
        ToolFailure, match=r"c4-cli library restore failed \(3\); see .*restore\.log"
    ):
        run_logged(["c4"], log, "c4-cli library restore", 900, run=_completed(3, "no\n"))
    assert log.read_text(encoding="utf-8") == "no\n"


def test_a_command_that_times_out_is_a_tool_failure(tmp_path: Path) -> None:
    timeout = subprocess.TimeoutExpired(["c4"], 900)
    with pytest.raises(ToolFailure, match="c4-cli library restore did not finish within 900 s"):
        run_logged(["c4"], tmp_path / "x.log", "c4-cli library restore", 900, run=_raises(timeout))


def test_a_command_that_cannot_start_is_a_tool_failure(tmp_path: Path) -> None:
    missing = FileNotFoundError(2, "The system cannot find the file specified")
    with pytest.raises(ToolFailure, match="c4-cli library restore could not be started"):
        run_logged(["c4"], tmp_path / "x.log", "c4-cli library restore", 900, run=_raises(missing))


def test_versions_come_from_the_installation_layout(tmp_path: Path) -> None:
    # <install>\CODESYS\Common\CODESYS.exe, one profile in <install>\CODESYS\Profiles.
    install = tmp_path / "CODESYS 3.5.21.5"
    profiles = install / "CODESYS" / "Profiles"
    profiles.mkdir(parents=True)
    (profiles / "CODESYS V3.5 SP21 Patch 5.profile.xml").write_text("", encoding="utf-8")
    exe = install / "CODESYS" / "Common" / "CODESYS.exe"
    assert installation_versions(exe) == {
        "codesys35": "CODESYS 3.5.21.5",
        "codesys35_profile": "CODESYS V3.5 SP21 Patch 5",
    }


def test_two_profiles_give_no_profile(tmp_path: Path) -> None:
    profiles = tmp_path / "I" / "CODESYS" / "Profiles"
    profiles.mkdir(parents=True)
    for name in ("A", "B"):
        (profiles / f"{name}.profile.xml").write_text("", encoding="utf-8")
    assert installation_versions(tmp_path / "I" / "CODESYS" / "Common" / "CODESYS.exe") == {
        "codesys35": "I"
    }


@pytest.mark.parametrize("path", ["CODESYS.exe", "C:/CODESYS.exe", "C:/Common/CODESYS.exe"])
def test_a_shallow_path_gives_what_it_can_and_no_index_error(path: str) -> None:
    # Review L4: parents[2] of a path with fewer than three parents raised IndexError. None of
    # these has a named folder two levels up, and none has a Profiles folder.
    assert installation_versions(Path(path)) == {}
