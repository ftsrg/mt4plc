"""The machine-wide CODESYS lock, taken by mt4plc itself while it drives CODESYS (AGENTS.md).

There is one CODESYS 3.5 installation and one virtual PLC per machine, so one CODESYS job runs at a
time across every process. This is the same lock as ``tools/codesys_lock.py`` (same file, same
byte-range lock, same holder record), so the developer tool and mt4plc exclude each other.

When mt4plc itself runs under ``tools/codesys_lock.py``, that tool already holds the lock for it
and says so in ``MT4PLC_CODESYS_LOCK_HELD``; the lock is then not taken again (it is not
re-entrant across processes, so waiting for it would wait for ourselves).
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import IO

if sys.platform == "win32":  # pragma: no cover - one branch per OS
    import msvcrt
else:  # pragma: no cover - one branch per OS
    import fcntl

from mt4plc.errors import ToolFailure
from mt4plc.textfile import ENCODING

HELD_VARIABLE = "MT4PLC_CODESYS_LOCK_HELD"
POLL_S = 2.0


def lock_dir(environ: Mapping[str, str]) -> Path:
    """Where the lock lives: ``%LOCALAPPDATA%\\mt4plc`` (as ``tools/codesys_lock.py``)."""
    base = environ.get("LOCALAPPDATA")
    return Path(base) / "mt4plc" if base else Path.home() / ".local" / "state" / "mt4plc"


def _try_lock(handle: IO[bytes]) -> bool:  # pragma: no cover - OS lock primitive
    try:
        if sys.platform == "win32":
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _unlock(handle: IO[bytes]) -> None:  # pragma: no cover - OS lock primitive
    try:
        if sys.platform == "win32":
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass


@contextmanager
def codesys_lock(
    label: str,
    *,
    wait_s: float,
    environ: Mapping[str, str] | None = None,
    on_wait: Callable[[str], None] = lambda message: None,
    try_lock: Callable[[IO[bytes]], bool] = _try_lock,
    unlock: Callable[[IO[bytes]], None] = _unlock,
    sleep: Callable[[float], None] = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
) -> Iterator[None]:
    """Hold the CODESYS lock for the block; :class:`ToolFailure` after ``wait_s`` seconds."""
    env = os.environ if environ is None else environ
    if env.get(HELD_VARIABLE):
        yield
        return
    directory = lock_dir(env)
    directory.mkdir(parents=True, exist_ok=True)
    info = directory / "codesys.lock.json"
    with (directory / "codesys.lock").open("a+b") as handle:
        deadline = monotonic() + wait_s
        told = False
        while not try_lock(handle):
            if monotonic() >= deadline:
                raise ToolFailure(f"CODESYS is busy (held by {_holder(info)}); try again later")
            if not told:
                on_wait(f"waiting for the CODESYS lock (held by {_holder(info)})")
                told = True
            sleep(POLL_S)
        record = {
            "pid": os.getpid(),
            "label": label,
            "cwd": os.getcwd(),
            "command": ["mt4plc", label],
            "started": dt.datetime.now().isoformat(timespec="seconds"),
        }
        info.write_text(json.dumps(record), encoding=ENCODING)
        try:
            yield
        finally:
            info.unlink(missing_ok=True)
            unlock(handle)


def _holder(info: Path) -> str:
    try:
        data = json.loads(info.read_text(encoding=ENCODING))
    except (OSError, ValueError):
        return "another process"
    return f"pid {data.get('pid')}: {data.get('label') or data.get('command')}"
