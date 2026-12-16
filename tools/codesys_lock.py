"""Machine-wide mutex for CODESYS 3.5 / virtual-PLC work during development.

There is one CODESYS 3.5 installation and one virtual PLC on this machine, so only one
CODESYS job may run at a time, across every agent session and git worktree.

Usage:
    python tools/codesys_lock.py status
    python tools/codesys_lock.py run [--wait SECONDS] [--label TEXT] -- <command> [args...]

`run` holds an OS-level lock on a file in %LOCALAPPDATA%\\mt4plc while the command runs.
The OS releases the lock when the process dies, so a crash never leaves a stale lock.
The holder's pid, label, command and start time are written next to it for `status`.
The command runs with MT4PLC_CODESYS_LOCK_HELD=<holder pid> in its environment, so that mt4plc
(which takes the same lock itself when it drives CODESYS) knows the lock is already held for it.

Stdlib only. Windows (msvcrt) with a POSIX (fcntl) fallback.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path

LOCK_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "state")) / "mt4plc"
LOCK_FILE = LOCK_DIR / "codesys.lock"
INFO_FILE = LOCK_DIR / "codesys.lock.json"


def _try_lock(fh) -> bool:
    try:
        if os.name == "nt":
            import msvcrt

            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _unlock(fh) -> None:
    try:
        if os.name == "nt":
            import msvcrt

            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass


def _read_info() -> dict:
    try:
        return json.loads(INFO_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _held() -> bool:
    LOCK_DIR.mkdir(parents=True, exist_ok=True)
    with open(LOCK_FILE, "a+b") as fh:
        if _try_lock(fh):
            _unlock(fh)
            return False
        return True


def cmd_status() -> int:
    if _held():
        print("HELD " + json.dumps(_read_info()))
        return 1
    print("FREE")
    return 0


def cmd_run(wait: float, label: str, command: list[str]) -> int:
    if not command:
        print("codesys_lock: no command given after --", file=sys.stderr)
        return 2
    LOCK_DIR.mkdir(parents=True, exist_ok=True)
    fh = open(LOCK_FILE, "a+b")
    deadline = time.monotonic() + wait
    while not _try_lock(fh):
        if time.monotonic() >= deadline:
            print(
                "codesys_lock: CODESYS is busy, held by " + json.dumps(_read_info()) +
                ". Wait for it, or retry with --wait SECONDS.",
                file=sys.stderr,
            )
            fh.close()
            return 75  # EX_TEMPFAIL
        time.sleep(2.0)
    info = {
        "pid": os.getpid(),
        "label": label,
        "cwd": os.getcwd(),
        "command": command,
        "started": _dt.datetime.now().isoformat(timespec="seconds"),
    }
    INFO_FILE.write_text(json.dumps(info), encoding="utf-8")
    started = time.monotonic()
    try:
        env = dict(os.environ, MT4PLC_CODESYS_LOCK_HELD=str(os.getpid()))
        rc = subprocess.call(command, env=env)
    finally:
        try:
            INFO_FILE.unlink()
        except OSError:
            pass
        _unlock(fh)
        fh.close()
    print(f"codesys_lock: command exited {rc} after {time.monotonic() - started:.1f}s", file=sys.stderr)
    return rc


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="codesys_lock")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    r = sub.add_parser("run")
    r.add_argument("--wait", type=float, default=0.0, help="seconds to wait for the lock (default 0)")
    r.add_argument("--label", default="", help="free text shown by `status`, e.g. 'phase4 R1 check'")
    r.add_argument("command", nargs=argparse.REMAINDER)
    a = p.parse_args(argv)
    if a.cmd == "status":
        return cmd_status()
    command = a.command[1:] if a.command[:1] == ["--"] else a.command
    return cmd_run(a.wait, a.label, command)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
