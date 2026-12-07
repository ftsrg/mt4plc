"""Machine settings and secrets from the environment and ``.env`` files (plan §3.1).

Tool paths and credentials never appear in ``mt4plc.toml``. They are looked up, for each key:

1. in the real environment variables;
2. in ``.env`` in the project folder (the folder that holds the platform project);
3. in ``.env`` in the repo root: the nearest folder above the project folder that holds ``.git``.
   When that ``.git`` is a file (a linked git worktree), the main working tree's root is used too,
   after the worktree's own root (provisional, TODO.md "Phase 4").

A ``.env`` file holds ``KEY=VALUE`` lines. Blank lines and lines starting with ``#`` are ignored;
``export KEY=VALUE`` is accepted; a value in matching single or double quotes is taken without the
quotes (no escapes); otherwise the value is stripped and ends at a `` #`` comment. An empty value
counts as unset.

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
_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")
_GITDIR = re.compile(r"^gitdir:\s*(.+?)\s*$", re.MULTILINE)


def parse_dotenv(text: str) -> dict[str, str]:
    """The ``KEY=VALUE`` pairs of a ``.env`` text (see the module docstring); later keys win."""
    values: dict[str, str] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = _LINE.match(line)
        if match is None:
            continue
        key, raw = match.group(1), match.group(2).strip()
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "'\"":
            value = raw[1:-1]
        else:
            value = raw.split(" #", 1)[0].strip()
        values[key] = value
    return values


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
    parts = gitdir.parts
    if len(parts) >= 3 and parts[-2] == "worktrees" and parts[-3] == ".git":
        return Path(*parts[:-3])
    return None


def env_files(project_folder: Path) -> tuple[Path, ...]:
    """The ``.env`` files to read for a project in ``project_folder``, first one first."""
    folders = [project_folder]
    for folder in (project_folder, *project_folder.parents):
        git = folder / ".git"
        if git.is_dir():
            folders.append(folder)
            break
        if git.is_file():
            folders.append(folder)
            main = _main_worktree(git)
            if main is not None:
                folders.append(main)
            break
    unique = dict.fromkeys(f / ENV_FILE for f in folders)
    return tuple(unique)


@dataclass(frozen=True)
class Env(Mapping[str, str]):
    """Settings by key: the first non-empty value of the sources, in order."""

    sources: tuple[Mapping[str, str], ...] = ()
    names: tuple[str, ...] = field(default=())  # where each source came from, for messages

    def __getitem__(self, key: str) -> str:
        for source in self.sources:
            value = source.get(key, "")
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


def redact(text: str, secrets: Iterable[str]) -> str:
    """``text`` with every non-empty secret replaced by ``***`` (longest secrets first)."""
    for secret in sorted({s for s in secrets if s}, key=len, reverse=True):
        text = text.replace(secret, REDACTED)
    return text
