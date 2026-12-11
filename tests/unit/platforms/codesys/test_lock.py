"""The machine-wide CODESYS lock taken by mt4plc (AGENTS.md: one CODESYS run at a time)."""

from __future__ import annotations

import json
import os
from typing import IO, TYPE_CHECKING

import pytest

from mt4plc.errors import ToolFailure
from mt4plc.platforms.codesys.lock import HELD_VARIABLE, POLL_S, codesys_lock, lock_dir

if TYPE_CHECKING:
    from pathlib import Path


class _FakeOsLock:
    """Free after ``busy_polls`` failed attempts; records lock and unlock calls."""

    def __init__(self, busy_polls: int = 0) -> None:
        self.busy_polls = busy_polls
        self.attempts = 0
        self.unlocked = 0

    def try_lock(self, handle: IO[bytes]) -> bool:
        self.attempts += 1
        return self.attempts > self.busy_polls

    def unlock(self, handle: IO[bytes]) -> None:
        self.unlocked += 1


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def test_lock_dir_is_under_localappdata_like_the_developer_tool(tmp_path: Path) -> None:
    assert lock_dir({"LOCALAPPDATA": str(tmp_path)}) == tmp_path / "mt4plc"


def test_lock_writes_the_holder_record_while_held_and_removes_it_after(tmp_path: Path) -> None:
    os_lock = _FakeOsLock()
    environ = {"LOCALAPPDATA": str(tmp_path)}
    info = tmp_path / "mt4plc" / "codesys.lock.json"
    with codesys_lock(
        "check R6", wait_s=10, environ=environ, try_lock=os_lock.try_lock, unlock=os_lock.unlock
    ):
        record = json.loads(info.read_text(encoding="utf-8"))
        assert record["label"] == "check R6"
        assert isinstance(record["pid"], int)
        assert {"cwd", "command", "started"} <= record.keys()
    assert not info.exists()
    assert (tmp_path / "mt4plc" / "codesys.lock").exists()
    assert (os_lock.attempts, os_lock.unlocked) == (1, 1)


def test_lock_is_released_when_the_block_raises(tmp_path: Path) -> None:
    os_lock = _FakeOsLock()
    environ = {"LOCALAPPDATA": str(tmp_path)}
    with (
        pytest.raises(RuntimeError, match="boom"),
        codesys_lock(
            "x", wait_s=1, environ=environ, try_lock=os_lock.try_lock, unlock=os_lock.unlock
        ),
    ):
        raise RuntimeError("boom")
    assert os_lock.unlocked == 1
    assert not (tmp_path / "mt4plc" / "codesys.lock.json").exists()


def test_lock_waits_polling_and_tells_once_who_holds_it(tmp_path: Path) -> None:
    directory = tmp_path / "mt4plc"
    directory.mkdir()
    (directory / "codesys.lock.json").write_text(
        json.dumps({"pid": 42, "label": "phase 3 build"}), encoding="utf-8"
    )
    os_lock = _FakeOsLock(busy_polls=3)
    clock = _Clock()
    told: list[str] = []
    with codesys_lock(
        "run",
        wait_s=60,
        environ={"LOCALAPPDATA": str(tmp_path)},
        on_wait=told.append,
        try_lock=os_lock.try_lock,
        unlock=os_lock.unlock,
        sleep=clock.sleep,
        monotonic=clock.monotonic,
    ):
        pass
    assert told == ["waiting for the CODESYS lock (held by pid 42: phase 3 build)"]
    assert clock.sleeps == [POLL_S, POLL_S, POLL_S]
    assert os_lock.attempts == 4


def test_lock_gives_up_after_the_wait_with_a_tool_failure(tmp_path: Path) -> None:
    os_lock = _FakeOsLock(busy_polls=1000)
    clock = _Clock()
    with (
        pytest.raises(ToolFailure, match=r"CODESYS is busy \(held by another process\)"),
        codesys_lock(
            "run",
            wait_s=5,
            environ={"LOCALAPPDATA": str(tmp_path)},
            try_lock=os_lock.try_lock,
            unlock=os_lock.unlock,
            sleep=clock.sleep,
            monotonic=clock.monotonic,
        ),
    ):
        pass  # pragma: no cover - the lock is never acquired
    # 0, 2, 4 are before the deadline (5); at 6 it gives up: 3 sleeps, 4 attempts.
    assert clock.sleeps == [POLL_S] * 3
    assert os_lock.attempts == 4
    assert os_lock.unlocked == 0


def _holder_record(tmp_path: Path, pid: int) -> None:
    directory = tmp_path / "mt4plc"
    directory.mkdir(exist_ok=True)
    (directory / "codesys.lock.json").write_text(
        json.dumps({"pid": pid, "label": "phase 4 run"}), encoding="utf-8"
    )


def test_lock_held_by_the_developer_tool_is_not_taken_again(tmp_path: Path) -> None:
    # The developer tool (pid 1234) holds the lock and started this process.
    _holder_record(tmp_path, 1234)
    os_lock = _FakeOsLock(busy_polls=1000)
    environ = {"LOCALAPPDATA": str(tmp_path), HELD_VARIABLE: "1234"}
    with codesys_lock(
        "check", wait_s=0, environ=environ, try_lock=os_lock.try_lock, unlock=os_lock.unlock
    ):
        pass
    assert os_lock.attempts == 1  # one look: held, and by the pid the variable names
    assert os_lock.unlocked == 0
    record = json.loads((tmp_path / "mt4plc" / "codesys.lock.json").read_text(encoding="utf-8"))
    assert record["pid"] == 1234  # the holder's record is left alone


def test_a_stale_held_variable_with_a_free_lock_takes_the_lock(tmp_path: Path) -> None:
    # Review L6: the variable survived (a copied environment), but nobody holds the lock.
    os_lock = _FakeOsLock()
    info = tmp_path / "mt4plc" / "codesys.lock.json"
    environ = {"LOCALAPPDATA": str(tmp_path), HELD_VARIABLE: "1234"}
    with codesys_lock(
        "check", wait_s=0, environ=environ, try_lock=os_lock.try_lock, unlock=os_lock.unlock
    ):
        assert json.loads(info.read_text(encoding="utf-8"))["label"] == "check"
    assert (os_lock.attempts, os_lock.unlocked) == (1, 1)
    assert not info.exists()


def test_a_held_variable_naming_another_pid_waits_for_the_real_holder(tmp_path: Path) -> None:
    # Review L6: the lock is held by pid 42, not by the pid 1234 the variable names.
    _holder_record(tmp_path, 42)
    os_lock = _FakeOsLock(busy_polls=2)
    clock = _Clock()
    told: list[str] = []
    environ = {"LOCALAPPDATA": str(tmp_path), HELD_VARIABLE: "1234"}
    with codesys_lock(
        "run",
        wait_s=60,
        environ=environ,
        on_wait=told.append,
        try_lock=os_lock.try_lock,
        unlock=os_lock.unlock,
        sleep=clock.sleep,
        monotonic=clock.monotonic,
    ):
        pass
    assert told == ["waiting for the CODESYS lock (held by pid 42: phase 4 run)"]
    assert (os_lock.attempts, os_lock.unlocked) == (3, 1)


@pytest.mark.parametrize("record", ["{not json", "[1234]", '{"label": "no pid"}'])
def test_a_held_variable_without_a_matching_record_is_not_trusted(
    tmp_path: Path, record: str
) -> None:
    directory = tmp_path / "mt4plc"
    directory.mkdir()
    (directory / "codesys.lock.json").write_text(record, encoding="utf-8")
    os_lock = _FakeOsLock(busy_polls=1000)
    clock = _Clock()
    environ = {"LOCALAPPDATA": str(tmp_path), HELD_VARIABLE: "1234"}
    with (
        pytest.raises(ToolFailure, match=r"CODESYS is busy \(held by "),
        codesys_lock(
            "run",
            wait_s=1,
            environ=environ,
            try_lock=os_lock.try_lock,
            unlock=os_lock.unlock,
            sleep=clock.sleep,
            monotonic=clock.monotonic,
        ),
    ):
        pass  # pragma: no cover - the lock is never acquired


def test_real_os_lock_held_for_this_pid_is_not_taken_again(tmp_path: Path) -> None:
    # As under tools/codesys_lock.py: the holder's pid is in the variable and in the record.
    environ = {"LOCALAPPDATA": str(tmp_path)}
    with codesys_lock("holder", wait_s=0, environ=environ):
        inner = {**environ, HELD_VARIABLE: str(os.getpid())}
        with codesys_lock("child", wait_s=0, environ=inner):
            record = (tmp_path / "mt4plc" / "codesys.lock.json").read_text(encoding="utf-8")
            assert json.loads(record)["label"] == "holder"


def test_holder_with_an_unreadable_record_is_another_process(tmp_path: Path) -> None:
    directory = tmp_path / "mt4plc"
    directory.mkdir()
    (directory / "codesys.lock.json").write_text("{not json", encoding="utf-8")
    told: list[str] = []
    clock = _Clock()
    with codesys_lock(
        "x",
        wait_s=10,
        environ={"LOCALAPPDATA": str(tmp_path)},
        on_wait=told.append,
        try_lock=_FakeOsLock(busy_polls=1).try_lock,
        unlock=lambda handle: None,
        sleep=clock.sleep,
        monotonic=clock.monotonic,
    ):
        pass
    assert told == ["waiting for the CODESYS lock (held by another process)"]


def test_real_os_lock_excludes_a_second_holder(tmp_path: Path) -> None:
    environ = {"LOCALAPPDATA": str(tmp_path)}
    with (
        codesys_lock("first", wait_s=0, environ=environ),
        pytest.raises(ToolFailure, match="held by pid"),
        codesys_lock("second", wait_s=0, environ=environ),
    ):
        pass  # pragma: no cover - the lock is never acquired
    with codesys_lock("third", wait_s=0, environ=environ):
        pass


# ---------------------------------------------------------------------- mutation triage (phase 4)


def test_lock_dir_without_localappdata_is_the_developer_tools_fallback() -> None:
    # tools/codesys_lock.py: Path.home() / ".local" / "state" / "mt4plc" without LOCALAPPDATA.
    from pathlib import Path

    assert lock_dir({}) == Path.home() / ".local" / "state" / "mt4plc"


def _told_while_held_by(tmp_path: Path, record: bytes) -> list[str]:
    directory = tmp_path / "mt4plc"
    directory.mkdir()
    (directory / "codesys.lock.json").write_bytes(record)
    told: list[str] = []
    clock = _Clock()
    with codesys_lock(
        "x",
        wait_s=10,
        environ={"LOCALAPPDATA": str(tmp_path)},
        on_wait=told.append,
        try_lock=_FakeOsLock(busy_polls=1).try_lock,
        unlock=lambda handle: None,
        sleep=clock.sleep,
        monotonic=clock.monotonic,
    ):
        pass
    return told


def test_a_holder_without_a_label_is_named_by_its_command(tmp_path: Path) -> None:
    record = {"pid": 42, "label": "", "command": ["pytest", "-m", "codesys"]}
    told = _told_while_held_by(tmp_path, json.dumps(record).encode())
    assert told == ["waiting for the CODESYS lock (held by pid 42: ['pytest', '-m', 'codesys'])"]


def test_the_holder_record_is_read_as_utf8(tmp_path: Path, windows_text_defaults: None) -> None:
    told = _told_while_held_by(tmp_path, '{"pid": 42, "label": "Prüfung"}'.encode())
    assert told == ["waiting for the CODESYS lock (held by pid 42: Prüfung)"]


def test_a_record_without_a_pid_names_no_pid(tmp_path: Path) -> None:
    # _holder_pid: "" when the record has no pid (so no MT4PLC_CODESYS_LOCK_HELD value matches).
    from mt4plc.platforms.codesys.lock import _holder_pid

    info = tmp_path / "codesys.lock.json"
    info.write_text('{"label": "x"}', encoding="utf-8")
    assert _holder_pid(info) == ""
    info.write_text('{"pid": 7}', encoding="utf-8")
    assert _holder_pid(info) == "7"


# -------------------------------------------------------- mutation triage (checkpoint 3 clean-up)


class _FakeMsvcrt:
    """``msvcrt`` as far as the lock uses it: records each ``locking`` call and the file offset."""

    LK_NBLCK = 2  # the values of Windows' msvcrt
    LK_UNLCK = 0

    def __init__(self, refuse: bool = False) -> None:
        self.refuse = refuse
        self.calls: list[tuple[int, int, int, int]] = []

    def locking(self, fd: int, mode: int, nbytes: int) -> None:
        self.calls.append((fd, mode, nbytes, os.lseek(fd, 0, os.SEEK_CUR)))
        if self.refuse:
            raise OSError("locked by another process")


def _as_windows(monkeypatch: pytest.MonkeyPatch) -> _FakeMsvcrt:
    import types

    from mt4plc.platforms.codesys import lock

    fake = _FakeMsvcrt()
    monkeypatch.setattr(lock, "sys", types.SimpleNamespace(platform="win32"))
    monkeypatch.setattr(lock, "msvcrt", fake, raising=False)
    return fake


@pytest.mark.parametrize("name", ["_try_lock", "_unlock"])
def test_on_windows_the_lock_is_the_first_byte_like_the_developer_tool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    # tools/codesys_lock.py locks and unlocks 1 byte at offset 0 with msvcrt.locking; mt4plc must
    # use the same byte range, or the two would not exclude each other (module docstring).
    from mt4plc.platforms.codesys import lock

    fake = _as_windows(monkeypatch)
    mode = {"_try_lock": fake.LK_NBLCK, "_unlock": fake.LK_UNLCK}[name]
    with (tmp_path / "codesys.lock").open("a+b") as handle:
        handle.write(b"x")  # the handle is not at offset 0 before the call
        handle.flush()
        result = getattr(lock, name)(handle)
        assert fake.calls == [(handle.fileno(), mode, 1, 0)]
    assert result is (True if name == "_try_lock" else None)


def test_on_windows_a_refused_lock_is_not_taken(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mt4plc.platforms.codesys import lock

    fake = _as_windows(monkeypatch)
    fake.refuse = True
    with (tmp_path / "codesys.lock").open("a+b") as handle:
        assert lock._try_lock(handle) is False
        lock._unlock(handle)  # an unlock the OS refuses is ignored
    assert [call[1] for call in fake.calls] == [fake.LK_NBLCK, fake.LK_UNLCK]
