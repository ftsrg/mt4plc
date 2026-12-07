"""One run at a time per project: ``.mt4plc/run.lock`` (plan §3.8).

The lock file holds the pid, command, start time and host of the holder. It is created
exclusively, so two processes cannot both hold it. A lock whose holder process no longer exists on
this host is stale (a crashed run) and is replaced; the replaced holder is reported to the caller.
A lock held by a live process, by another host, or unreadable as a holder record is busy.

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
from mt4plc.textfile import ENCODING

if TYPE_CHECKING:
    from pathlib import Path
    from types import TracebackType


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

    def _create(self) -> bool:
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(
            fd,
            "w",
            encoding=ENCODING,  # pragma: no mutate - json.dump escapes non-ASCII: text is ASCII
        ) as handle:
            json.dump(asdict(self.holder), handle)
        return True

    def _is_stale(self, other: LockHolder) -> bool:
        return other.host == self.holder.host and not self._is_alive(other.pid)

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self._create():
            return
        try:
            text = self.path.read_text(encoding=ENCODING, errors="replace")
        except FileNotFoundError:
            text = None  # released between our attempt and the read: try once more below
        other = None if text is None else LockHolder.from_text(text)
        if text is not None:
            if other is None or not self._is_stale(other):
                raise RunLockBusy(_busy_message(self.path, other))
            self.path.unlink(missing_ok=True)
            self.replaced = other
        if not self._create():
            raise RunLockBusy(_busy_message(self.path, None))

    def release(self) -> None:
        try:
            current = LockHolder.from_text(self.path.read_text(encoding=ENCODING, errors="replace"))
        except FileNotFoundError:
            return
        if current == self.holder:
            self.path.unlink(missing_ok=True)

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


def _busy_message(path: Path, holder: LockHolder | None) -> str:
    if holder is None:
        return f"another run holds {path} (holder unreadable); remove it if no run is active"
    return (
        f"another run holds {path}: pid {holder.pid} on {holder.host}, "
        f"`{holder.command}`, since {holder.started_at}"
    )
