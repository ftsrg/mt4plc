"""Reading a CODESYS 4 project (``<name>.fbsdev`` folder) through the ``Project`` protocol.

Layout (as found in the reference projects R1-R6, plan §5.0)::

    <name>.fbsdev/
      Application.iecapp                 the application object
      Application.iecapp^/               its contents: one object per file
        FB_Valve.fb.st                   FUNCTION_BLOCK   (*.fn.st FUNCTION, *.prg.st PROGRAM)
        FB_Valve.fb.st^/Open.meth.st     a METHOD of FB_Valve
        FB_Valve.fb.st^/IsOpen.prop.st   a PROPERTY of FB_Valve
        INCLUDE/FLOOR.fn.st              folders are allowed
        Libraries.json, *.alias, ...     other objects and settings
      Devices/, ProjectInfo.json

* POUs are the ``*.fb.st``, ``*.fn.st`` and ``*.prg.st`` files outside a ``^`` folder; their name
  is the file name (checked against the header when read). Names resolve case-insensitively.
* The children of a POU are the ``*.meth.st`` and ``*.prop.st`` files in its ``<file>^`` folder,
  sorted by file name. A child's ``SourceRef`` has the POU's name and the child's name.
* Every other file in a ``^`` folder (an ACTION ``*.act.st``, a POU file nested there, ...) is
  skipped on purpose, without an error: it is neither a POU nor a child, so it is not read or
  mutated, and its changes do not make the POU's verdicts stale (it is in the source hash, so
  ``check`` goes stale). Author decision 2026-12-07: phase 4 reads and mutates ACTIONs together
  with the harness (TODO.md, Phase 4).
* ``SourceRef.file`` is the path relative to the application folder, with ``/``.
* Texts are the files' UTF-8 text as stored: CRLF line endings are kept, so a mutated text written
  back is byte-exact outside the mutation.
* The source hash covers an allow-list (author decision 2026-12-07): the application object
  ``Application.iecapp`` and, in its ``^`` folder and sub-folders, the source objects ``*.st``
  (POUs, METHODs, PROPERTYs and any other ST object) and ``*.alias`` (``TYPE`` declarations),
  plus the application's library and task settings ``Libraries.json``, ``Libraries.lock.json``
  and ``TaskConfiguration.json`` (author decision 2026-12-07: they change how the project
  compiles and runs). Nothing else is hashed: no other settings (``Communication.settings.json``:
  connection settings are part of the config hash through ``[codesys]``), no ``Devices/`` or
  ``ProjectInfo.json``, no folder whose name starts with ``.`` (caches and build output) and no
  other file. These are also the only files read.
* The working copy copies the project without build output (``.bootapp``, ``.intermediate``,
  ``.compileContexts``) and the cache files ``*.opt``, ``*.precompilecache``, ``*.compileinfo``
  and ``*.bootinfo*``.

The project is read once, when it is opened: later reads see that snapshot.
"""

from __future__ import annotations

import errno
import hashlib
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Final

from mt4plc.errors import ConfigError
from mt4plc.model import PouInterface, PouKind, PouSource, SourceRef
from mt4plc.platforms.base import AmbiguousName, UnknownName
from mt4plc.platforms.codesys.source import FormatError, Structure, parse
from mt4plc.textfile import ENCODING

if TYPE_CHECKING:
    from mt4plc.config.schema import Target
    from mt4plc.platforms.base import PlatformSettings, Project

POU_SUFFIXES: Final = {
    ".fb.st": PouKind.FUNCTION_BLOCK,
    ".fn.st": PouKind.FUNCTION,
    ".prg.st": PouKind.PROGRAM,
}
CHILD_SUFFIXES: Final = {".meth.st": PouKind.METHOD, ".prop.st": PouKind.PROPERTY}
APP_SUFFIX: Final = ".iecapp^"
# The source objects in the application folder that the source hash covers (and that are read).
SOURCE_SUFFIXES: Final = (".st", ".alias")
# The settings files directly in the application folder that the source hash also covers.
HASHED_SETTINGS: Final = frozenset(
    {"libraries.json", "libraries.lock.json", "taskconfiguration.json"}
)
# Never copied: user options and compiler caches.
CACHE_SUFFIXES: Final = (".opt", ".precompilecache", ".compileinfo", ".bootinfo", ".bootinfo_guids")
# Not copied into a working copy: build output.
BUILD_DIRS: Final = frozenset({".bootapp", ".intermediate", ".compileContexts"})
# Windows: a path with this prefix is not limited to 260 characters. A UNC path
# (\\server\share\...) takes the prefix \\?\UNC\ in place of its two backslashes.
EXTENDED_PREFIX: Final = "\\\\?\\"
UNC_PREFIX: Final = "\\\\"
EXTENDED_UNC_PREFIX: Final = EXTENDED_PREFIX + "UNC\\"
WINDOWS: Final = os.name == "nt"


def _suffix(name: str, suffixes: dict[str, PouKind]) -> str | None:
    lowered = name.lower()
    return next((s for s in suffixes if lowered.endswith(s) and len(name) > len(s)), None)


def _source_files(root: Path, app: str) -> dict[str, bytes]:
    """The files under ``root`` that the source hash covers, by their ``/`` path (see above)."""
    files: dict[str, bytes] = {}
    application = root / app.removesuffix("^")  # required: CODESYS needs it too
    files[application.name] = application.read_bytes()
    for folder, dirs, names in os.walk(root / app):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        top = Path(folder) == root / app
        for name in names:
            if name.lower().endswith(SOURCE_SUFFIXES) or (top and name.lower() in HASHED_SETTINGS):
                path = Path(folder) / name
                files[path.relative_to(root).as_posix()] = path.read_bytes()
    return files


@dataclass(frozen=True)
class _Pou:
    ref: SourceRef
    kind: PouKind


@dataclass
class CodesysProject:
    """A CODESYS 4 project as read when it was opened (see the module docstring)."""

    root: Path
    settings: PlatformSettings
    files: dict[str, bytes]  # the source files (hashed), by their path relative to ``root``
    app: str  # the application folder, relative to ``root``
    pous: tuple[_Pou, ...]
    children_of: dict[SourceRef, tuple[_Pou, ...]]
    _parsed: dict[str, Structure] = field(default_factory=dict)

    # ------------------------------------------------------------------ Project protocol
    def resolve(self, name: str) -> SourceRef:
        found = [p.ref for p in self.pous if p.ref.pou.upper() == name.upper()]
        if not found:
            raise UnknownName(name)
        if len(found) > 1:
            raise AmbiguousName(f"{name}: {', '.join(r.file for r in found)}")
        return found[0]

    def read(self, ref: SourceRef) -> PouSource:
        pou = self._find(ref)
        text, structure = self._structure(pou)
        return PouSource(ref, pou.kind, text, structure.extent, structure.body)

    def children(self, ref: SourceRef) -> tuple[SourceRef, ...]:
        pou = self._find(ref)
        return tuple(c.ref for c in self.children_of.get(pou.ref, ()))

    def interface(self, ref: SourceRef) -> PouInterface:
        pou = self._find(ref)
        _, s = self._structure(pou)
        return PouInterface(ref, pou.kind, s.inputs, s.outputs, s.in_outs, s.extends, s.locals)

    def declarations(self) -> tuple[str, ...]:
        """The ``*.st`` and ``*.alias`` objects of the application that are not POUs or children.

        A file inside a ``^`` folder is never a declaration (it belongs to its object). Sorted by
        path; texts are as stored.
        """
        prefix = self.app + "/"
        found: list[str] = []
        for path in sorted(self.files):
            inner = path.removeprefix(prefix)
            if inner == path or not inner.lower().endswith(SOURCE_SUFFIXES):
                continue
            folders = inner.split("/")[:-1]
            if any(f.endswith("^") for f in folders) or _suffix(inner, POU_SUFFIXES):
                continue
            try:
                found.append(self.files[path].decode(ENCODING))
            except UnicodeDecodeError as error:
                raise ConfigError(f"{path}: not UTF-8 text ({error.reason})") from None
        return tuple(found)

    def working_copy(self, dest: Path) -> CodesysProject:
        source, target = self.root.resolve(), dest.resolve()
        if target == source or source in target.parents:
            raise ValueError(f"the working copy {dest} must be outside the project {self.root}")

        def ignore(folder: str, names: list[str]) -> set[str]:
            return {
                n
                for n in names
                if n in BUILD_DIRS
                or (n.lower().endswith(CACHE_SUFFIXES) and (Path(folder) / n).is_file())
            }

        shutil.copytree(_long(self.root), _long(dest), ignore=ignore)
        return open_project(dest, self.settings)

    def source_hash(self) -> str:
        digest = hashlib.sha256()
        for path in sorted(self.files):
            data = self.files[path]
            digest.update(f"{path}\0{len(data)}\0".encode())
            digest.update(data)
        return "sha256:" + digest.hexdigest()

    # ------------------------------------------------------------------ helpers
    def _find(self, ref: SourceRef) -> _Pou:
        for pou in self.pous:
            if pou.ref == ref:
                return pou
            for child in self.children_of.get(pou.ref, ()):
                if child.ref == ref:
                    return child
        raise UnknownName(f"{ref.child or ref.pou} ({ref.file})")

    def _structure(self, pou: _Pou) -> tuple[str, Structure]:
        file = pou.ref.file
        where = f"{self.app}/{file}"
        try:
            text = self.files[where].decode(ENCODING)
        except UnicodeDecodeError as error:
            raise ConfigError(f"{where}: not UTF-8 text ({error.reason})") from None
        if file not in self._parsed:
            try:
                structure = parse(text)
            except FormatError as error:
                raise ConfigError(f"{where}: {error}") from None
            expected = pou.ref.child or pou.ref.pou
            if structure.kind is not pou.kind or structure.name.upper() != expected.upper():
                raise ConfigError(
                    f"{where}: holds {structure.kind} {structure.name}, "
                    f"expected {pou.kind} {expected}"
                )
            self._parsed[file] = structure
        return text, self._parsed[file]


def _extended(absolute: str, windows: bool) -> str:
    """``absolute`` with the Windows prefix that lifts the 260-character limit (once)."""
    if not windows or absolute.startswith(EXTENDED_PREFIX):
        return absolute
    if absolute.startswith(UNC_PREFIX):
        return EXTENDED_UNC_PREFIX + absolute.removeprefix(UNC_PREFIX)
    return EXTENDED_PREFIX + absolute


def _long(path: Path) -> str:
    """``path`` in a form that is not limited to 260 characters on Windows."""
    return _extended(str(path.resolve()), WINDOWS)


def open_project(path: Path, settings: PlatformSettings) -> CodesysProject:
    """Read the project in the ``.fbsdev`` folder ``path``."""
    long = Path(_long(path))  # the same folder, without the 260-character limit on Windows
    if not long.is_dir():
        raise FileNotFoundError(errno.ENOENT, "No such project folder", str(path))
    apps = sorted(p.name for p in long.iterdir() if p.is_dir() and p.name.endswith(APP_SUFFIX))
    if len(apps) != 1:
        found = ", ".join(apps) or "none"
        raise ConfigError(f"{path} needs exactly one application folder *{APP_SUFFIX} ({found})")
    app = apps[0]
    files = _source_files(long, app)
    pous: list[_Pou] = []
    children: dict[SourceRef, tuple[_Pou, ...]] = {}
    in_app = {
        PurePosixPath(p).relative_to(app): p for p in files if PurePosixPath(p).parts[0] == app
    }
    containers: dict[PurePosixPath, list[tuple[str, str, PouKind]]] = {}
    for relative in sorted(in_app, key=str):
        inside = any(part.endswith("^") for part in relative.parts[:-1])
        if not inside and (suffix := _suffix(relative.name, POU_SUFFIXES)) is not None:
            ref = SourceRef(relative.name[: -len(suffix)], relative.as_posix())
            pous.append(_Pou(ref, POU_SUFFIXES[suffix]))
        elif inside and (suffix := _suffix(relative.name, CHILD_SUFFIXES)) is not None:
            child = (relative.as_posix(), relative.name[: -len(suffix)], CHILD_SUFFIXES[suffix])
            containers.setdefault(relative.parent, []).append(child)
    for pou in pous:
        if parts := containers.get(PurePosixPath(pou.ref.file + "^")):
            children[pou.ref] = tuple(
                _Pou(SourceRef(pou.ref.pou, file, name), kind) for file, name, kind in parts
            )
    return CodesysProject(path, settings, files, app, tuple(pous), children)


def validate_target(project: Project, target: Target) -> None:
    """Config rule 3, ``codesys`` part (plan §3.1): the test FB is a CoUnit suite for ``fb``.

    ``test`` extends ``FB_TestSuite`` (any namespace, ``CoUnit.FB_TestSuite``) and declares
    exactly one variable of the type ``fb`` (any section, names compared case-insensitively).
    A target with a plan instead of a test FB has nothing to check here.
    """
    if target.test is None:
        return
    test = project.interface(project.resolve(target.test))
    extends = test.extends
    if extends is None or extends.rpartition(".")[2].upper() != "FB_TESTSUITE":
        found = "extends nothing" if extends is None else f"extends {extends}"
        raise ConfigError(f"test {target.test} must extend FB_TestSuite (CoUnit); it {found}")
    variables = (*test.inputs, *test.outputs, *test.in_outs, *test.locals)
    instances = [v.name for v in variables if v.type.upper() == target.fb.upper()]
    if len(instances) != 1:
        names = f" ({', '.join(instances)})" if instances else ""
        raise ConfigError(
            f"test {target.test} declares {len(instances)} instances of {target.fb}{names}; "
            "it needs exactly one"
        )
