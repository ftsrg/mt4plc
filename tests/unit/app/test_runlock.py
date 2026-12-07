"""app/runlock.py: one run at a time, stale locks detected (plan §3.8 item 3)."""

from __future__ import annotations

import json
import os
import sys
from typing import TYPE_CHECKING

import pytest

from mt4plc.app import runlock
from mt4plc.app.runlock import LockHolder, RunLock, RunLockBusy
from mt4plc.errors import EXIT_TOOL

if TYPE_CHECKING:
    from pathlib import Path

ME = LockHolder(pid=100, command="run", started_at="2026-12-07T10:00:00+00:00", host="pc")
OTHER = LockHolder(pid=200, command="check", started_at="2026-12-07T09:00:00+00:00", host="pc")


def _lock(path: Path, alive: set[int], holder: LockHolder = ME) -> RunLock:
    return RunLock(path, holder, is_alive=lambda pid: pid in alive)


def _write(path: Path, holder: LockHolder) -> None:
    path.write_text(
        json.dumps(
            {
                "pid": holder.pid,
                "command": holder.command,
                "started_at": holder.started_at,
                "host": holder.host,
            }
        ),
        encoding="utf-8",
    )


def test_acquire_writes_pid_command_start_time_and_host(tmp_path: Path) -> None:
    path = tmp_path / ".mt4plc" / "run.lock"
    with _lock(path, alive=set()) as lock:
        assert json.loads(path.read_text(encoding="utf-8")) == {
            "pid": 100,
            "command": "run",
            "started_at": "2026-12-07T10:00:00+00:00",
            "host": "pc",
        }
        assert lock.replaced is None
    assert not path.exists()


def test_a_live_holder_makes_the_lock_busy(tmp_path: Path) -> None:
    path = tmp_path / "run.lock"
    _write(path, OTHER)
    with pytest.raises(RunLockBusy) as info:
        _lock(path, alive={200}).acquire()
    assert str(info.value) == (
        f"another run holds {path}: pid 200 on pc, `check`, since 2026-12-07T09:00:00+00:00"
    )
    assert info.value.exit_code == EXIT_TOOL
    assert LockHolder.from_text(path.read_text(encoding="utf-8")) == OTHER


def test_a_dead_holder_on_this_host_is_stale_and_replaced(tmp_path: Path) -> None:
    path = tmp_path / "run.lock"
    _write(path, OTHER)
    lock = _lock(path, alive={100})
    lock.acquire()
    assert lock.replaced == OTHER
    assert LockHolder.from_text(path.read_text(encoding="utf-8")) == ME
    lock.release()
    assert not path.exists()


def test_a_holder_on_another_host_is_never_stale(tmp_path: Path) -> None:
    path = tmp_path / "run.lock"
    _write(path, LockHolder(200, "run", "t", "other-pc"))
    with pytest.raises(RunLockBusy, match="pid 200 on other-pc"):
        _lock(path, alive=set()).acquire()


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        "[1, 2]",
        '{"pid": "1", "command": "c", "started_at": "t", "host": "h"}',
        '{"pid": true, "command": "c", "started_at": "t", "host": "h"}',
        '{"pid": 1, "command": 2, "started_at": "t", "host": "h"}',
        '{"pid": 1, "command": "c", "started_at": null, "host": "h"}',
        '{"pid": 1, "command": "c", "started_at": "t"}',
    ],
)
def test_an_unreadable_holder_is_busy(tmp_path: Path, text: str) -> None:
    path = tmp_path / "run.lock"
    path.write_text(text, encoding="utf-8")
    assert LockHolder.from_text(text) is None
    with pytest.raises(RunLockBusy, match="holder unreadable"):
        _lock(path, alive=set()).acquire()


def test_an_empty_lock_file_is_free(tmp_path: Path) -> None:
    """Releasing empties the file before it is removed. Where it cannot be removed (Windows, while
    someone has it open) the empty file stays behind, and it means "free"."""
    path = tmp_path / "run.lock"
    path.write_bytes(b"")
    lock = _lock(path, alive=set())
    lock.acquire()
    assert lock.replaced is None
    assert LockHolder.from_text(path.read_text(encoding="utf-8")) == ME
    lock.release()
    assert not path.exists()


def test_release_leaves_another_holders_lock_alone(tmp_path: Path) -> None:
    path = tmp_path / "run.lock"
    lock = _lock(path, alive=set())
    lock.acquire()
    _write(path, OTHER)  # someone replaced it (e.g. judged ours stale)
    lock.release()
    assert LockHolder.from_text(path.read_text(encoding="utf-8")) == OTHER


def test_release_without_a_file_is_harmless(tmp_path: Path) -> None:
    _lock(tmp_path / "run.lock", alive=set()).release()


def test_the_lock_is_released_when_the_block_fails(tmp_path: Path) -> None:
    path = tmp_path / "run.lock"
    with pytest.raises(ValueError, match="inside"), _lock(path, alive=set()):
        raise ValueError("inside")
    assert not path.exists()


def test_two_locks_on_one_path_exclude_each_other(tmp_path: Path) -> None:
    path = tmp_path / "run.lock"
    with _lock(path, alive={100, 200}), pytest.raises(RunLockBusy) as info:
        _lock(path, alive={100, 200}, holder=OTHER).acquire()
    assert str(info.value) == (
        f"another run holds {path}: pid 100 on pc, `run`, since 2026-12-07T10:00:00+00:00"
    )
    with _lock(path, alive={100, 200}, holder=OTHER):
        assert path.exists()


def _removed_meanwhile(monkeypatch: pytest.MonkeyPatch, times: int) -> list[int]:
    """The next ``times`` checks find that the lock file was removed after it was opened.

    On POSIX that happens when the holder releases the lock (and removes the file) between our
    open and our OS lock. It cannot be produced on Windows, so the check is replaced here.
    """
    calls: list[int] = []
    real = runlock._same_file

    def same_file(fd: int, path: Path) -> bool:
        calls.append(fd)
        return False if len(calls) <= times else real(fd, path)

    monkeypatch.setattr(runlock, "_same_file", same_file)
    return calls


def test_a_lock_file_removed_after_opening_is_opened_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "run.lock"
    _write(path, OTHER)
    calls = _removed_meanwhile(monkeypatch, 1)
    lock = _lock(path, alive=set())
    lock.acquire()
    assert len(calls) == 2
    assert lock.replaced == OTHER
    assert LockHolder.from_text(path.read_text(encoding="utf-8")) == ME
    lock.release()


def test_it_gives_up_when_the_lock_file_is_replaced_every_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "run.lock"
    calls = _removed_meanwhile(monkeypatch, runlock.ATTEMPTS)
    with pytest.raises(RunLockBusy) as info:
        _lock(path, alive=set()).acquire()
    assert str(info.value) == f"could not take {path}: other runs kept replacing it; try again"
    assert len(calls) == runlock.ATTEMPTS == 3
    monkeypatch.undo()
    # Every attempt let go of its OS lock and its handle: the lock can be taken now.
    with _lock(path, alive=set()) as lock:
        assert lock.replaced is None


def test_same_file(tmp_path: Path) -> None:
    a, b = tmp_path / "a", tmp_path / "b"
    a.write_bytes(b"x")
    b.write_bytes(b"x")
    fd = os.open(a, os.O_RDONLY)
    try:
        assert runlock._same_file(fd, a)
        assert not runlock._same_file(fd, b)
        assert not runlock._same_file(fd, tmp_path / "missing")
    finally:
        os.close(fd)


def test_a_refused_takeover_lets_go_of_the_os_lock(tmp_path: Path) -> None:
    path = tmp_path / "run.lock"
    _write(path, OTHER)
    with pytest.raises(RunLockBusy, match="pid 200 on pc"):
        _lock(path, alive={200}).acquire()
    # Had the refused attempt kept the OS lock, this one would find the lock held, not stale.
    lock = _lock(path, alive=set())
    lock.acquire()
    assert lock.replaced == OTHER
    lock.release()


# ---------------------------------------------------------------------- triage additions


def test_the_lock_folder_is_created_with_its_parents(tmp_path: Path) -> None:
    path = tmp_path / "a" / "b" / "run.lock"
    with _lock(path, alive=set()):
        assert path.is_file()
    # A second lock in the now existing folder is fine too.
    with _lock(path, alive=set()):
        assert path.is_file()


def test_an_unreadable_holder_message_names_the_lock_file(tmp_path: Path) -> None:
    path = tmp_path / "run.lock"
    path.write_text("not json", encoding="utf-8")
    lock = _lock(path, alive=set())
    with pytest.raises(RunLockBusy) as info:
        lock.acquire()
    assert str(info.value) == (
        f"another run holds {path} (holder unreadable); remove it if no run is active"
    )


def _unlink_fails(monkeypatch: pytest.MonkeyPatch, path: Path, times: int | None) -> None:
    """Removing ``path`` fails as on Windows while a handle to it is open (``PermissionError``):
    the first ``times`` tries, or every try when ``times`` is ``None``."""
    real = type(path).unlink
    calls: list[Path] = []

    def unlink(self: Path, missing_ok: bool = False) -> None:
        if self == path:
            calls.append(self)
            if times is None or len(calls) <= times:
                raise PermissionError(13, "The process cannot access the file", str(self))
        real(self, missing_ok=missing_ok)

    monkeypatch.setattr(type(path), "unlink", unlink)


def test_release_removes_the_file_once_its_handle_is_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Windows: our own handle keeps the file from being removed until release has closed it.
    path = tmp_path / "run.lock"
    lock = _lock(path, alive=set())
    lock.acquire()
    _unlink_fails(monkeypatch, path, times=1)
    lock.release()
    monkeypatch.undo()
    assert not path.exists()


def test_a_released_lock_file_that_cannot_be_removed_is_left_empty_and_free(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Windows: a reader still has the file open, so it stays behind, empty.
    path = tmp_path / "run.lock"
    lock = _lock(path, alive=set())
    lock.acquire()
    _unlink_fails(monkeypatch, path, times=None)
    lock.release()
    monkeypatch.undo()
    assert path.read_bytes() == b""
    # ME (pid 100) is dead for the next one: a record left behind would be "replaced".
    again = _lock(path, alive=set(), holder=OTHER)
    again.acquire()
    assert again.replaced is None
    again.release()


@pytest.mark.skipif(sys.platform == "win32", reason="an open file cannot be removed on Windows")
def test_releasing_a_lock_whose_file_was_removed_meanwhile_is_harmless(tmp_path: Path) -> None:
    path = tmp_path / "run.lock"
    lock = _lock(path, alive=set())
    lock.acquire()
    path.unlink()
    lock.release()
    assert not path.exists()


def test_removing_a_missing_file_is_fine(tmp_path: Path) -> None:
    assert runlock._remove(tmp_path / "missing")


def test_release_twice_or_without_acquire_is_harmless(tmp_path: Path) -> None:
    path = tmp_path / "run.lock"
    _write(path, ME)
    lock = _lock(path, alive=set())
    lock.release()  # never acquired: the file is not ours to touch
    assert LockHolder.from_text(path.read_text(encoding="utf-8")) == ME
    path.unlink()
    lock.acquire()
    lock.release()
    lock.release()
    assert not path.exists()


def test_the_holder_record_is_read_as_utf8(tmp_path: Path, windows_text_defaults: None) -> None:
    holder = LockHolder(pid=200, command="prüfen", started_at="t", host="pc")
    path = tmp_path / "run.lock"
    path.write_bytes(
        json.dumps(
            {"pid": 200, "command": "prüfen", "started_at": "t", "host": "pc"}, ensure_ascii=False
        ).encode("utf-8")
    )
    with pytest.raises(RunLockBusy, match=r"`prüfen`"):
        _lock(path, alive={200}).acquire()
    # A holder with a non-ASCII command takes and releases the lock like any other.
    path.unlink()
    with _lock(path, alive=set(), holder=holder):
        assert LockHolder.from_text(path.read_text(encoding="utf-8")) == holder
    assert not path.exists()


@pytest.mark.parametrize("raw", [b"\xff\xfe\x00", b"\x80", b'{"pid": 1}\xc3'])
def test_a_lock_file_that_is_not_text_is_an_unreadable_holder(tmp_path: Path, raw: bytes) -> None:
    path = tmp_path / "run.lock"
    path.write_bytes(raw)
    with pytest.raises(RunLockBusy, match="holder unreadable"):
        _lock(path, alive=set()).acquire()
    lock = _lock(path, alive=set())
    lock.release()  # not ours: left alone, and no decoding error
    assert path.read_bytes() == raw


# ---------------------------------------------------------------------- review finding 2

THIRD = LockHolder(pid=300, command="run", started_at="2026-12-07T10:00:01+00:00", host="pc")


def test_two_takeovers_of_one_stale_lock_cannot_both_succeed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A and B both find the stale lock of the dead pid 200 and race to take it over.

    The race is forced: as soon as B has read the stale holder record, A runs its whole acquire.
    Whatever happens, at most one of them may hold the lock afterwards (plan §3.8: one run at a
    time), and the record on disk names the one that does.
    """
    path = tmp_path / "run.lock"
    _write(path, OTHER)
    a = _lock(path, alive={100, 300}, holder=ME)
    b = _lock(path, alive={100, 300}, holder=THIRD)
    outcome: dict[str, bool] = {}
    real = LockHolder.from_text

    def b_reads_then_a_acquires(text: str) -> LockHolder | None:
        if "a" not in outcome:
            outcome["a"] = False
            try:
                a.acquire()
            except RunLockBusy:
                pass
            else:
                outcome["a"] = True
        return real(text)

    monkeypatch.setattr(LockHolder, "from_text", staticmethod(b_reads_then_a_acquires))
    try:
        b.acquire()
    except RunLockBusy:
        outcome["b"] = False
    else:
        outcome["b"] = True
    monkeypatch.undo()
    try:
        assert "a" in outcome  # the race really happened
        assert sorted(outcome.values()) == [False, True]
        winner = ME if outcome["a"] else THIRD
        assert LockHolder.from_text(path.read_text(encoding="utf-8")) == winner
    finally:
        a.release()
        b.release()
