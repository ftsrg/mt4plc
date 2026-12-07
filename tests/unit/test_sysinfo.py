"""sysinfo.py: process liveness for the run lock's stale check (plan §3.8 item 3)."""

from __future__ import annotations

import os
import socket
import subprocess
import sys

from mt4plc.sysinfo import host_name, pid_alive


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
