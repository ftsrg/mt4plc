"""app/runlock.py: one run at a time, stale locks detected (plan §3.8 item 3)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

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
        "",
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
    with _lock(path, alive={100, 200}), pytest.raises(RunLockBusy):
        _lock(path, alive={100, 200}, holder=OTHER).acquire()
    with _lock(path, alive={100, 200}, holder=OTHER):
        assert path.exists()


def test_a_lock_released_meanwhile_is_taken_on_the_second_try(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "run.lock"
    _write(path, OTHER)
    lock = _lock(path, alive={200})
    original = type(path).read_text

    def read_then_vanish(self: Path, *args: object, **kwargs: object) -> str:
        if self == path and path.exists():
            path.unlink()
            raise FileNotFoundError(str(path))
        return original(self, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(type(path), "read_text", read_then_vanish)
    lock.acquire()
    monkeypatch.undo()
    assert lock.replaced is None
    assert LockHolder.from_text(path.read_text(encoding="utf-8")) == ME


def test_losing_the_second_try_is_busy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "run.lock"
    _write(path, OTHER)
    lock = _lock(path, alive=set())
    monkeypatch.setattr(RunLock, "_create", lambda self: False)
    with pytest.raises(RunLockBusy, match="holder unreadable"):
        lock.acquire()  # stale holder removed, but someone else wins the race


# ---------------------------------------------------------------------- triage additions


def test_the_lock_folder_is_created_with_its_parents(tmp_path: Path) -> None:
    path = tmp_path / "a" / "b" / "run.lock"
    with _lock(path, alive=set()):
        assert path.is_file()
    # A second lock in the now existing folder is fine too.
    with _lock(path, alive=set()):
        assert path.is_file()


def test_an_unreadable_second_try_names_the_lock_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "run.lock"
    _write(path, OTHER)
    lock = _lock(path, alive=set())
    monkeypatch.setattr(RunLock, "_create", lambda self: False)
    with pytest.raises(RunLockBusy) as info:
        lock.acquire()
    assert str(info.value) == (
        f"another run holds {path} (holder unreadable); remove it if no run is active"
    )


def _delete_after_reading(path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The next read of ``path`` returns the file's text, and the file is gone right after."""
    original = type(path).read_text
    done: list[bool] = []

    def read_then_delete(self: Path, *args: object, **kwargs: object) -> str:
        text = original(self, *args, **kwargs)  # type: ignore[arg-type]
        if self == path and not done:
            done.append(True)
            path.unlink()
        return text

    monkeypatch.setattr(type(path), "read_text", read_then_delete)


def test_a_stale_lock_that_vanishes_before_it_is_replaced_is_taken(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "run.lock"
    _write(path, OTHER)
    _delete_after_reading(path, monkeypatch)
    lock = _lock(path, alive=set())
    lock.acquire()
    monkeypatch.undo()
    assert lock.replaced == OTHER
    assert LockHolder.from_text(path.read_text(encoding="utf-8")) == ME


def test_releasing_a_lock_that_vanishes_meanwhile_is_harmless(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "run.lock"
    lock = _lock(path, alive=set())
    lock.acquire()
    _delete_after_reading(path, monkeypatch)
    lock.release()
    monkeypatch.undo()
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
    # Releasing recognises the very same record, so it removes the file.
    _lock(path, alive={200}, holder=holder).release()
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
