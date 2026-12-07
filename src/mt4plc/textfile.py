"""How mt4plc reads and writes its own text files (session, rendered plans, plan CSV, run lock)."""

from __future__ import annotations

# Always UTF-8, whatever the machine's locale says: a Windows default would be the ANSI code page.
ENCODING = "utf-8"
