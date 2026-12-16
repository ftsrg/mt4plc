r"""Machine settings and secrets from the environment and ``.env`` files (plan §3.1).

Tool paths and credentials never live in ``mt4plc.toml``. A setting is looked up in this order:

1. the real environment variables;
2. ``.env`` in the project folder (the folder of the config file / the platform project);
3. ``.env`` in the repo root: the nearest folder at or above the project folder that holds
   ``.git``. When that ``.git`` is a file (a linked git worktree), the main working tree's root is
   used too, after the worktree's own root (provisional, TODO.md "Phase 4").

An empty value counts as not set, so the lookup goes on (``.env.example`` has empty values).

``.env`` format (the subset of python-dotenv's that mt4plc needs, written here to avoid a
dependency): ``KEY=VALUE`` lines; blank lines and lines starting with ``#`` are skipped; an
``export`` prefix is allowed; the last line of a key wins; a value in matching single or double
quotes is taken without them, and may be followed by blanks and a ``#`` comment
(``KEY="C:\x\y.exe"  # note``); otherwise a `` #`` starts a comment. A leading UTF-8 byte order
mark (Windows PowerShell 5.1 ``Out-File`` writes one) is ignored. Nothing is expanded and no
escape is decoded: unlike python-dotenv, a backslash in double quotes stays a backslash, which
keeps Windows paths as written.

:func:`redact` removes secrets from text before it is logged, stored or shown (plan §3.1: the
password never reaches the logs).
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from mt4plc.errors import ConfigError
from mt4plc.textfile import ENCODING

ENV_FILE = ".env"
REDACTED = "***"
PLCVERIF = "MT4PLC_PLCVERIF"
NUSMV = "MT4PLC_NUSMV"

_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")
# A quoted value: the shortest text between matching quotes that leaves only a comment after it.
_QUOTED = re.compile(r"^(['\"])(.*?)\1\s*(?:#.*)?$")
_GITDIR = re.compile(r"^gitdir:\s*(.+?)\s*$", re.MULTILINE)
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


def _main_worktree(git_file: Path) -> Path | None:
    """The main working tree of the linked worktree whose ``.git`` file is ``git_file``."""
    try:
        match = _GITDIR.search(git_file.read_text(encoding=ENCODING))
    except OSError:
        return None
    if match is None:
        return None
    gitdir = Path(match.group(1))
    if not gitdir.is_absolute():
        gitdir = git_file.parent / gitdir
    # <main>/.git/worktrees/<name>: the main working tree is the parent of that ".git".
    worktrees = gitdir.parent
    if worktrees.name == "worktrees" and worktrees.parent.name == ".git":
        return worktrees.parent.parent
    return None


def env_files(project_dir: Path) -> tuple[Path, ...]:
    """The ``.env`` files to read, in lookup order (whether they exist or not)."""
    project_dir = project_dir.resolve()
    folders = [project_dir]
    root = repo_root(project_dir)
    if root is not None:
        folders.append(root)
        if (root / ".git").is_file():
            main = _main_worktree(root / ".git")
            if main is not None:
                folders.append(main)
    return tuple(dict.fromkeys(folder / ENV_FILE for folder in folders))


@dataclass(frozen=True)
class Env(Mapping[str, str]):
    """Settings by key: the first non-empty value of the sources, in order."""

    sources: tuple[Mapping[str, str], ...] = ()
    names: tuple[str, ...] = field(default=())  # where each source came from, for messages

    def __getitem__(self, key: str) -> str:
        for source in self.sources:
            value = source.get(key)
            if value:
                return value
        raise KeyError(key)

    def __iter__(self) -> Iterator[str]:
        keys = dict.fromkeys(k for s in self.sources for k, v in s.items() if v)
        return iter(keys)

    def __len__(self) -> int:
        return sum(1 for _ in self)

    def require(self, key: str, what: str) -> str:
        """The value of ``key``; a :class:`ConfigError` naming ``what`` and the lookup otherwise."""
        try:
            return self[key]
        except KeyError:
            where = ", ".join(self.names) or "the environment"
            raise ConfigError(f"{what}: set {key} (looked in {where})") from None


def load_env(project_folder: Path, environ: Mapping[str, str] | None = None) -> Env:
    """The settings for a project in ``project_folder`` (lookup order in the module docstring)."""
    sources: list[Mapping[str, str]] = [dict(os.environ if environ is None else environ)]
    names = ["the environment"]
    for path in env_files(project_folder):
        try:
            text = path.read_text(encoding=ENCODING)
        except FileNotFoundError:
            continue
        except OSError as error:
            raise ConfigError(f"cannot read {path}: {error.strerror or error}") from None
        sources.append(parse_dotenv(text))
        names.append(str(path))
    return Env(tuple(sources), tuple(names))


def lookup(name: str, project_dir: Path, environ: Mapping[str, str] | None = None) -> str | None:
    """The value of the setting ``name``, or ``None`` when it is set nowhere."""
    return load_env(project_dir, environ).get(name)


def redact(text: str, secrets: Iterable[str]) -> str:
    """``text`` with every non-empty secret replaced by ``***`` (longest secrets first)."""
    for secret in sorted({s for s in secrets if s}, key=len, reverse=True):
        text = text.replace(secret, REDACTED)
    return text
