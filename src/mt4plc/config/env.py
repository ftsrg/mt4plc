r"""Machine-specific settings from the environment and ``.env`` files (plan §3.1).

Tool paths and credentials never live in ``mt4plc.toml``. A setting is looked up in this order:

1. the real environment variables;
2. ``.env`` in the project folder (the folder of the config file);
3. ``.env`` in the repo root: the nearest folder above the project folder that holds ``.git``.

An empty value counts as not set, so the lookup goes on (``.env.example`` has empty values).

``.env`` format (the subset of python-dotenv's that mt4plc needs, written here to avoid a
dependency): ``KEY=VALUE`` lines; blank lines and lines starting with ``#`` are skipped; an
``export`` prefix is allowed; a value in matching single or double quotes is taken without them,
and may be followed by blanks and a ``#`` comment (``KEY="C:\x\y.exe"  # note``); otherwise a
`` #`` starts a comment. A leading UTF-8 byte order mark (Windows PowerShell 5.1 ``Out-File``
writes one) is ignored. Nothing is expanded and no escape is decoded: unlike python-dotenv, a
backslash in double quotes stays a backslash, which keeps Windows paths as written.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from pathlib import Path

from mt4plc.textfile import ENCODING

ENV_FILE = ".env"
PLCVERIF = "MT4PLC_PLCVERIF"
NUSMV = "MT4PLC_NUSMV"

_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")
# A quoted value: the shortest text between matching quotes that leaves only a comment after it.
_QUOTED = re.compile(r"^(['\"])(.*?)\1\s*(?:#.*)?$")
BOM = "\ufeff"  # the UTF-8 byte order mark, as a character


def parse_dotenv(text: str) -> dict[str, str]:
    """The ``KEY=VALUE`` pairs of a ``.env`` text (see the module docstring)."""
    values: dict[str, str] = {}
    for line in text.removeprefix(BOM).splitlines():
        match = _LINE.match(line)  # a blank or comment line does not match: no key first
        if match is None:
            continue
        key, raw = match.groups()
        quoted = _QUOTED.match(raw)
        if quoted is not None:
            values[key] = quoted.group(2)
        else:
            values[key] = raw.partition(" #")[0].rstrip()
    return values


def repo_root(start: Path) -> Path | None:
    """The nearest folder at or above ``start`` that holds ``.git``; ``None`` if there is none."""
    for folder in (start, *start.parents):
        if (folder / ".git").exists():
            return folder
    return None


def env_files(project_dir: Path) -> tuple[Path, ...]:
    """The ``.env`` files to read, in lookup order (whether they exist or not)."""
    project_dir = project_dir.resolve()
    files = [project_dir / ENV_FILE]
    root = repo_root(project_dir)
    if root is not None and root != project_dir:
        files.append(root / ENV_FILE)
    return tuple(files)


def lookup(name: str, project_dir: Path, environ: Mapping[str, str] | None = None) -> str | None:
    """The value of the setting ``name``, or ``None`` when it is set nowhere."""
    environ = os.environ if environ is None else environ
    value = environ.get(name)
    if value:
        return value
    for path in env_files(project_dir):
        try:
            text = path.read_text(encoding=ENCODING)
        except FileNotFoundError:
            continue
        value = parse_dotenv(text).get(name)
        if value:
            return value
    return None
