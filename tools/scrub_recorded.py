"""Copy a recorded tool output into the fixtures with personal paths scrubbed (phase 4).

    python tools/scrub_recorded.py <source> <destination>

Every ``\\Users\\<name>\\`` (and ``/Users/<name>/``) has ``<name>`` replaced by ``x`` characters
of the same length, so line lengths stay as recorded: c4-cli wraps its output at exactly 80
columns and the tests read that wrapping. A name split by such a wrap is found too (the text is
searched with the line breaks removed, then split again at the original places).

The source is read as UTF-8 (undecodable bytes are kept as escapes) and written with the same line
endings. The script refuses a destination outside ``tests/fixtures``.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

USERS = re.compile(r"(?i)([\\/]Users[\\/])([^\\/\s]+)([\\/])")
FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def scrub(text: str) -> str:
    """``text`` with user names in profile paths replaced, every line keeping its length."""
    lines = text.split("\n")
    joined = "".join(lines)
    scrubbed = USERS.sub(lambda m: m.group(1) + "x" * len(m.group(2)) + m.group(3), joined)
    out, start = [], 0
    for line in lines:
        out.append(scrubbed[start : start + len(line)])
        start += len(line)
    return "\n".join(out)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    source, destination = Path(argv[0]), Path(argv[1]).resolve()
    if FIXTURES not in destination.parents:
        print(f"refusing to write outside {FIXTURES}: {destination}")
        return 2
    text = source.read_bytes().decode("utf-8", errors="backslashreplace")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(scrub(text).encode("utf-8"))
    print(f"{source.name} -> {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
