"""sysinfo.py: process liveness and the OS file lock behind the run lock (plan §3.8 item 3)."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from mt4plc.sysinfo import host_name, pid_alive, try_lock_file, unlock_file, wait_lock_file


def test_this_process_is_alive() -> None:
    assert pid_alive(os.getpid())


def test_non_positive_pids_are_never_alive() -> None:
    assert not pid_alive(0)
    assert not pid_alive(-1)


def test_a_finished_process_is_not_alive() -> None:
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    # The Popen object still holds the process handle, so the pid is not reused yet; the
    # process has exited, so it is not alive.
    assert not pid_alive(proc.pid)


# A process that exists but may not be queried by this user: on Windows the System process (pid 4
# by definition), whose OpenProcess fails with ERROR_ACCESS_DENIED for a non-admin user; on POSIX
# init (pid 1), where signal 0 fails with EPERM for a non-root user. Both are alive.
PROTECTED_PID = 4 if sys.platform == "win32" else 1


def test_a_live_process_that_may_not_be_queried_is_alive() -> None:
    assert pid_alive(PROTECTED_PID)


def test_a_pid_that_names_no_process_is_not_alive() -> None:
    # POSIX: no pid exceeds the kernel's pid_max, which is at most 2**22. Windows: pids that high
    # are not handed out in practice; OpenProcess then fails with ERROR_INVALID_PARAMETER.
    assert not pid_alive(2**22 + 1)


def test_host_name() -> None:
    assert host_name() == socket.gethostname()


HOLD = """
import os, sys
from mt4plc.sysinfo import try_lock_file
fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0))
os.write(fd, b"record")
print("locked" if try_lock_file(fd) else "busy", flush=True)
sys.stdin.read()  # hold the lock until killed
"""


def _open(path: Path) -> int:
    return os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0))


def test_the_file_lock_excludes_other_handles_in_this_process(tmp_path: Path) -> None:
    path = tmp_path / "run.lock"
    first, second = _open(path), _open(path)
    try:
        assert try_lock_file(first)
        assert not try_lock_file(second)
        unlock_file(first)
        assert try_lock_file(second)
        unlock_file(second)
    finally:
        os.close(first)
        os.close(second)


def test_the_file_lock_excludes_other_processes_and_dies_with_its_holder(tmp_path: Path) -> None:
    path = tmp_path / "run.lock"
    command = [sys.executable, "-c", HOLD, str(path)]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as holder:
        fd = _open(path)
        try:
            assert holder.stdout is not None
            assert holder.stdout.readline().strip() == b"locked"
            assert not try_lock_file(fd)
            # The record stays readable while the lock is held.
            assert path.read_bytes() == b"record"
            holder.kill()  # a crash: the OS releases the lock
            holder.wait()
            # Windows releases the locks of an ended process shortly after, not at once.
            deadline = time.monotonic() + 10
            while not try_lock_file(fd):
                assert time.monotonic() < deadline, "the lock outlived its holder"
                time.sleep(0.05)
            unlock_file(fd)
        finally:
            os.close(fd)
            holder.kill()


def test_waiting_for_the_file_lock(tmp_path: Path) -> None:
    path = tmp_path / "session.lock"
    first, second = _open(path), _open(path)
    try:
        assert wait_lock_file(first, 0.0)  # free: taken at once
        started = time.monotonic()
        assert not wait_lock_file(second, 0.2)  # held: gives up after the timeout
        assert time.monotonic() - started >= 0.2
        unlock_file(first)
        assert wait_lock_file(second, 0.0)
        unlock_file(second)
    finally:
        os.close(first)
        os.close(second)
