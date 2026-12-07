"""Small operating-system queries that the pure layers receive as injected functions."""

from __future__ import annotations

import ctypes
import os
import socket
import sys

_STILL_ACTIVE = 259
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_ERROR_INVALID_PARAMETER = 87  # OpenProcess: no process has this pid


def pid_alive(pid: int) -> bool:
    """Whether a process with ``pid`` exists on this machine.

    Windows: ``OpenProcess`` + ``GetExitCodeProcess`` (``os.kill(pid, 0)`` would terminate the
    process there). POSIX: signal 0.

    A process that exists but may not be queried (Windows ``ERROR_ACCESS_DENIED``, POSIX ``EPERM``)
    is alive. On Windows only ``ERROR_INVALID_PARAMETER`` from ``OpenProcess`` means "no such
    process"; any other failure counts as alive, so a live holder is never taken for dead.
    """
    if pid <= 0:
        return False
    if sys.platform == "win32":
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return ctypes.get_last_error() != _ERROR_INVALID_PARAMETER
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == _STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def host_name() -> str:
    return socket.gethostname()
