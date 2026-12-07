"""Small operating-system queries and primitives that the pure layers use through thin calls.

Not mutated (pyproject ``[tool.mutmut] do_not_mutate``): each function is one OS call per
platform, and one of the two branches never runs on a given machine.
"""

from __future__ import annotations

import ctypes
import os
import socket
import sys
import time

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

_STILL_ACTIVE = 259
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_ERROR_INVALID_PARAMETER = 87  # OpenProcess: no process has this pid
# Windows locks byte ranges, and a locked range cannot be read through another handle. The lock
# is therefore taken on one byte far beyond the holder record, so others can still read the
# record. Locking past the end of a file is allowed and does not grow it; the offset stays below
# 2**31 because the C runtime's locking() works with 32-bit file positions.
_LOCK_OFFSET = 0x7FFF0000
_LOCK_POLL_S = 0.02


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


def try_lock_file(fd: int) -> bool:
    """Try to take an exclusive OS lock on the open file ``fd``, without waiting.

    ``False`` when another open handle holds it (in this process or another one). The lock belongs
    to this handle: the OS releases it when the handle is closed, also when the process dies, so a
    crash never leaves it held. Windows: ``msvcrt.locking`` on one byte at ``_LOCK_OFFSET``;
    POSIX: ``flock``.
    """
    if sys.platform == "win32":
        os.lseek(fd, _LOCK_OFFSET, os.SEEK_SET)
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except PermissionError:  # EACCES: another handle holds the range
            return False
    else:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
    return True


def wait_lock_file(fd: int, timeout_s: float) -> bool:
    """:func:`try_lock_file`, retried until it succeeds or ``timeout_s`` has passed."""
    deadline = time.monotonic() + timeout_s
    while not try_lock_file(fd):
        if time.monotonic() >= deadline:
            return False
        time.sleep(_LOCK_POLL_S)
    return True


def unlock_file(fd: int) -> None:
    """Release the lock taken by :func:`try_lock_file` on ``fd``."""
    if sys.platform == "win32":
        os.lseek(fd, _LOCK_OFFSET, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(fd, fcntl.LOCK_UN)
