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


def test_host_name() -> None:
    assert host_name() == socket.gethostname()
