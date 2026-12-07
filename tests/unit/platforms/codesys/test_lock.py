"""The machine-wide CODESYS lock taken by mt4plc (AGENTS.md: one CODESYS run at a time)."""

from __future__ import annotations

import json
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


def test_lock_held_by_the_developer_tool_is_not_taken_again(tmp_path: Path) -> None:
    os_lock = _FakeOsLock(busy_polls=1000)
    environ = {"LOCALAPPDATA": str(tmp_path), HELD_VARIABLE: "1234"}
    with codesys_lock(
        "check", wait_s=0, environ=environ, try_lock=os_lock.try_lock, unlock=os_lock.unlock
    ):
        pass
    assert os_lock.attempts == 0
    assert not (tmp_path / "mt4plc").exists()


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
