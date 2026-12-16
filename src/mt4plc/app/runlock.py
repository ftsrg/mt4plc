"""One run at a time per project: ``.mt4plc/run.lock`` (plan §3.8).

The lock is an OS-level lock on ``run.lock`` itself (``sysinfo.try_lock_file``), so taking it is
atomic: two processes can never both hold it, also not while replacing a stale lock. The file
holds the holder record (pid, command, start time and host) for display and for stale detection.

* The OS lock is held by another handle: busy, and the message names the recorded holder.
* The OS lock is free and the file is empty (or new): the lock is free.
* The OS lock is free and the file names a holder: that holder did not release it. It is stale (a
  crashed run) when it was taken on this host by a pid that is no longer alive; it is then
  replaced, and the replaced holder is reported to the caller. A holder that is alive, on another
  host, or not readable as a holder record keeps the lock busy, so a live run is never taken over
  even where OS locks do not work.

Releasing empties the file before the OS lock is given up (an empty file means "free"), then
removes it. On POSIX it is removed while still locked; a process that opened it just before sees
afterwards that the path no longer names its file and starts over. On Windows an open file cannot
be removed, so it is removed after the handle is closed, and only if nobody has opened it since.

This guards the project's ``.mt4plc`` state. The machine-wide CODESYS lock of the development
setup (``tools/codesys_lock.py``) is a separate thing that the CODESYS runner takes in phase 4.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Self

from mt4plc.errors import ToolFailure
from mt4plc.sysinfo import try_lock_file, unlock_file

if TYPE_CHECKING:
    from pathlib import Path
    from types import TracebackType

# How often to start over when the lock file was removed between opening and locking it (each
# time, its holder released it meanwhile).
ATTEMPTS = 3
_OPEN_FLAGS = os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0)


class RunLockBusy(ToolFailure):
    """Another run holds the lock."""


@dataclass(frozen=True)
class LockHolder:
    pid: int
    command: str
    started_at: str
    host: str

    @staticmethod
    def from_text(text: str) -> LockHolder | None:
        """The holder recorded in ``text``, or ``None`` if it is not a holder record."""
        try:
            data = json.loads(text)
        except ValueError:
            return None
        if not isinstance(data, dict):
            return None
        pid, command, started_at, host = (
            data.get(k) for k in ("pid", "command", "started_at", "host")
        )
        if (
            isinstance(pid, bool)
            or not isinstance(pid, int)
            or not isinstance(command, str)
            or not isinstance(started_at, str)
            or not isinstance(host, str)
        ):
            return None
        return LockHolder(pid, command, started_at, host)


def _read(fd: int) -> str:
    os.lseek(fd, 0, os.SEEK_SET)
    data = os.read(fd, os.fstat(fd).st_size)
    return data.decode(errors="replace")  # bytes.decode is always UTF-8 (textfile.ENCODING)


def _same_file(fd: int, path: Path) -> bool:
    """Whether ``path`` still names the file open as ``fd``."""
    try:
        named = os.stat(path)
    except FileNotFoundError:
        return False
    opened = os.fstat(fd)
    return (named.st_dev, named.st_ino) == (opened.st_dev, opened.st_ino)


class RunLock:
    """``with RunLock(...):`` holds the lock for the block."""

    def __init__(
        self,
        path: Path,
        holder: LockHolder,
        *,
        is_alive: Callable[[int], bool],
    ) -> None:
        self.path = path
        self.holder = holder
        self._is_alive = is_alive
        self.replaced: LockHolder | None = None
        self._fd: int | None = None

    def _is_stale(self, other: LockHolder) -> bool:
        return other.host == self.holder.host and not self._is_alive(other.pid)

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(ATTEMPTS):
            fd = os.open(self.path, _OPEN_FLAGS)
            try:
                taken = self._take(fd)
            except BaseException:
                os.close(fd)
                raise
            if taken:
                self._fd = fd
                return
            os.close(fd)
        raise RunLockBusy(f"could not take {self.path}: other runs kept replacing it; try again")

    def _take(self, fd: int) -> bool:
        """Lock ``fd`` and write our record; ``False`` when the file was removed meanwhile."""
        if not try_lock_file(fd):
            raise RunLockBusy(_busy_message(self.path, LockHolder.from_text(_read(fd))))
        try:
            if not _same_file(fd, self.path):
                unlock_file(fd)
                return False
            text = _read(fd)
            if text:
                other = LockHolder.from_text(text)
                if other is None or not self._is_stale(other):
                    raise RunLockBusy(_busy_message(self.path, other))
                self.replaced = other
            record = json.dumps(asdict(self.holder)).encode()  # ASCII: json.dumps escapes the rest
            os.lseek(fd, 0, os.SEEK_SET)
            os.write(fd, record)
            os.ftruncate(fd, len(record))  # cut off the rest of a longer stale record
        except BaseException:
            unlock_file(fd)
            raise
        return True

    def release(self) -> None:
        fd, self._fd = self._fd, None
        if fd is None:
            return
        try:
            if LockHolder.from_text(_read(fd)) == self.holder:
                os.ftruncate(fd, 0)  # empty means free, whatever happens next
                removed = _remove(self.path)  # POSIX: while still locked
            else:
                removed = True  # not our record: leave the file alone
        finally:
            unlock_file(fd)
            os.close(fd)
        if not removed:
            _remove(self.path)  # Windows: only now that our handle is closed

    def __enter__(self) -> Self:
        self.acquire()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.release()


def _remove(path: Path) -> bool:
    """Remove ``path``; ``False`` when that is not possible (Windows: it is open)."""
    try:
        path.unlink(missing_ok=True)
    except PermissionError:
        return False
    return True


def _busy_message(path: Path, holder: LockHolder | None) -> str:
    if holder is None:
        return f"another run holds {path} (holder unreadable); remove it if no run is active"
    return (
        f"another run holds {path}: pid {holder.pid} on {holder.host}, "
        f"`{holder.command}`, since {holder.started_at}"
    )
