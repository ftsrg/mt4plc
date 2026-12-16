"""How mt4plc reads and writes its own text files (session, rendered plans, plan CSV, run lock)."""

from __future__ import annotations

import os
from pathlib import Path

# Always UTF-8, whatever the machine's locale says: a Windows default would be the ANSI code page.
ENCODING = "utf-8"
# The same, for reading a file that may start with a byte-order mark (CODESYS 4 sources).
ENCODING_SIG = "utf-8-sig"

# Windows: a path with this prefix is not limited to 260 characters (long paths stay off on this
# machine, TODO.md "Decided"). A UNC path (\\server\share\...) takes \\?\UNC\ in place of its two
# leading backslashes.
EXTENDED_PREFIX = "\\\\?\\"
UNC_PREFIX = "\\\\"
EXTENDED_UNC_PREFIX = EXTENDED_PREFIX + "UNC\\"
WINDOWS = os.name == "nt"


def extended_path(absolute: str, *, windows: bool) -> str:
    """``absolute`` with the Windows prefix that lifts the 260-character limit (once)."""
    if not windows or absolute.startswith(EXTENDED_PREFIX):
        return absolute
    if absolute.startswith(UNC_PREFIX):
        return EXTENDED_UNC_PREFIX + absolute.removeprefix(UNC_PREFIX)
    return EXTENDED_PREFIX + absolute


def long_path(path: Path) -> Path:
    """``path``, made absolute, in a form that is not limited to 260 characters on Windows.

    Use it for the file system calls on paths that mt4plc builds below a user's folder (the
    ``.mt4plc`` store); keep the plain path for anything shown to the user or recorded.
    """
    return Path(extended_path(str(path.resolve()), windows=WINDOWS))
