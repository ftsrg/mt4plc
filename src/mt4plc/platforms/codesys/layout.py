"""Native CODESYS 4 project discovery and source-layout validation.

Copied (plan §9.0, copy-first) from the old tool, ``adapters/codesys4_project.py`` at the commit
pinned in ``docs/reference-pins.md``. It is the input of the copied conversion, materializer and
harness (device, libraries, tasks and source files of a project). Changes: typing only (mypy
strict); fix (phase 4 clean-room finding): a ``TaskConfiguration.json`` that is not an object
(``[]``, ``null``) is a ``Codesys4ProjectError``, not an ``AttributeError``. The mutation
positions come from ``project.py`` (the ``Project`` protocol), not from here. After checkpoint 3
(author's decision 2026-12-10, nothing else changes): the "same parent" error names both files by
their path relative to the project root (it printed the first as an absolute path with the Windows extended-length prefix);
``_infer_parent_object_name`` has no dead ``continue`` branch (no change of behaviour); the
encoding names come from ``mt4plc.textfile``; equivalent mutants carry ``# pragma: no mutate``
(rows in ``docs/mutation-exclusions.md``).
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mt4plc.textfile import ENCODING, ENCODING_SIG

_POU_DECLARATION = re.compile(
    r"(?im)^\s*(PROGRAM|FUNCTION_BLOCK|FUNCTION|INTERFACE|METHOD|PROPERTY)\s+"
    r"([A-Za-z_][A-Za-z0-9_]*)\b"
)
_APPLICATION_SUFFIX = ".iecapp^"
_PROJECT_SUFFIX = ".fbsdev"
_SOURCE_SUFFIXES = {".st", ".itf", ".meth", ".prop", ".alias"}
_IGNORED_DIRECTORY_NAMES = {
    ".bootapp",
    ".compileContexts",
    ".intermediate",
    ".library-cache",
}
_OBJECT_SUFFIXES = (
    ".alias",
    ".prg.st",
    ".fb.st",
    ".fn.st",
    ".itf.st",
    ".meth.st",
    ".prop.st",
    ".itf",
    ".meth",
    ".prop",
)
_TASK_TYPES = {
    "Cyclic",
    "Freewheeling",
    "Event",
    "ExternalEvent",
    "Status",
    "ParentSynchron",
}
_PLACEHOLDER_DEFAULT_RESOLUTIONS = {
    "Standard": "Standard, * (System)",
}


class Codesys4ProjectError(ValueError):
    """Raised when a CODESYS 4 project cannot be mapped safely."""


def to_extended_path(p: str | Path) -> Path:
    """Ensure a Windows path uses the extended-length path prefix to bypass MAX_PATH."""
    if os.name == "nt":
        s = str(p)
        prefix = "\\\\?\\"
        if not (s.startswith(prefix) or s.startswith("//?/")):
            abs_path = os.path.abspath(s)
            return Path(f"{prefix}{abs_path}")
    return Path(p)


def to_normal_path(p: str | Path) -> Path:
    """Remove extended-length prefix if present, for external CLIs that do not support it."""
    prefix = "\\\\?\\"
    s = str(p)
    if s.startswith(prefix) or s.startswith("//?/"):
        return Path(s[4:])
    return Path(p)


@dataclass(frozen=True)
class Codesys4SourceFile:
    """A source file and its inferred native CODESYS 4 object metadata."""

    path: Path
    relative_path: Path
    object_name: str
    object_kind: str
    parent_object_name: str | None
    declarations: tuple[tuple[str, str], ...]
    folder_path: tuple[str, ...] = ()


@dataclass(frozen=True)
class Codesys4ProjectLayout:
    """Resolved paths and source files for a native CODESYS 4 project."""

    project_root: Path
    application_root: Path
    source_files: tuple[Codesys4SourceFile, ...]
    libraries_path: Path | None
    libraries_lock_path: Path | None
    task_configuration_path: Path | None
    device_tree_path: Path | None
    device_name: str | None
    device_type: int | None
    device_id: str | None
    device_version: str | None
    library_ids: tuple[str, ...]
    library_placeholders: tuple[tuple[str, str], ...]
    task_groups: tuple[dict[str, object], ...]

    @property
    def application_path(self) -> Path:
        """Return the application directory accepted by the CODESYS 4 CLI."""
        return self.application_root


def discover_codesys4_project(path: str | Path) -> Codesys4ProjectLayout:
    """Discover and validate a native CODESYS 4 project layout.

    ``path`` may be a ``*.fbsdev`` directory or a directory containing exactly
    one such project directory. The detector intentionally does not inspect
    generated binaries or cache directories.
    """

    project_root = _resolve_project_root(Path(path))
    application_roots = sorted(
        candidate
        for candidate in project_root.rglob(
            "*"  # pragma: no mutate - rglob(None) adds the .fbsdev root, never an .iecapp^ folder
        )
        if candidate.is_dir() and candidate.name.endswith(_APPLICATION_SUFFIX)
    )
    if len(application_roots) != 1:
        raise Codesys4ProjectError(
            f"Expected exactly one CODESYS 4 application directory under "
            f"{project_root}, found {len(application_roots)}"
        )

    application_root = application_roots[0]
    source_files = tuple(
        _describe_source_file(project_root, application_root, source_path)
        for source_path in _iter_source_files(application_root)
    )
    _validate_unique_object_files(source_files)

    return Codesys4ProjectLayout(
        project_root=project_root,
        application_root=application_root,
        source_files=source_files,
        libraries_path=_optional_file(application_root / "Libraries.json"),
        libraries_lock_path=_optional_file(application_root / "Libraries.lock.json"),
        task_configuration_path=_optional_file(
            application_root / "TaskConfiguration.json"
        ),
        **_device_metadata(project_root),
        library_ids=_library_ids(application_root / "Libraries.json"),
        library_placeholders=_library_placeholders(
            application_root / "Libraries.json"
        ),
        task_groups=_task_groups(application_root / "TaskConfiguration.json"),
    )


def _resolve_project_root(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    if resolved.is_dir() and resolved.name.endswith(_PROJECT_SUFFIX):
        return resolved
    if not resolved.is_dir():
        raise Codesys4ProjectError(f"CODESYS 4 project directory not found: {path}")

    candidates = sorted(
        candidate
        for candidate in resolved.iterdir()
        if candidate.is_dir() and candidate.name.endswith(_PROJECT_SUFFIX)
    )
    if len(candidates) != 1:
        raise Codesys4ProjectError(
            f"Expected exactly one { _PROJECT_SUFFIX } directory in {resolved}, "
            f"found {len(candidates)}"
        )
    return candidates[0]


def _iter_source_files(application_root: Path) -> Iterable[Path]:
    ext_root = to_extended_path(application_root)
    for candidate in sorted(ext_root.rglob("*")):
        if not candidate.is_file() or candidate.suffix.lower() not in _SOURCE_SUFFIXES:
            continue
        relative_parts = candidate.relative_to(ext_root).parts
        if any(part in _IGNORED_DIRECTORY_NAMES for part in relative_parts[:-1]):
            continue
        yield candidate


def _describe_source_file(
    project_root: Path,
    application_root: Path,
    source_path: Path,
) -> Codesys4SourceFile:
    relative_path = to_normal_path(source_path).relative_to(to_normal_path(project_root))
    object_name, object_kind = _infer_object_metadata(source_path)
    parent_object_name = _infer_parent_object_name(source_path)
    contents = to_extended_path(source_path).read_text(encoding=ENCODING_SIG)
    if source_path.name.endswith(".alias"):
        alias_match = re.search(
            r"(?im)^\s*TYPE\s+([A-Za-z_][A-Za-z0-9_]*)\s*:",  # pragma: no mutate - (?i): any case
            contents,
        )
        declarations: tuple[tuple[str, str], ...] = (
            (("TYPE", alias_match.group(1)),) if alias_match else ()
        )
    else:
        declarations = tuple(
            (match.group(1).upper(), match.group(2))
            for match in _POU_DECLARATION.finditer(contents)
        )
    if len(declarations) > 1:
        names = ", ".join(f"{kind} {name}" for kind, name in declarations)
        raise Codesys4ProjectError(
            f"Multiple POU/object declarations are not supported in one source "
            f"file: {relative_path} ({names})"
        )
    return Codesys4SourceFile(
        path=source_path,
        relative_path=relative_path,
        object_name=object_name,
        object_kind=object_kind,
        parent_object_name=parent_object_name,
        declarations=declarations,
        folder_path=_infer_folder_path(application_root, source_path),
    )


def _infer_object_metadata(source_path: Path) -> tuple[str, str]:
    filename = source_path.name
    for suffix in _OBJECT_SUFFIXES:
        if filename.endswith(suffix):
            return filename[: -len(suffix)], suffix.removesuffix(".st").lstrip(
                "."  # pragma: no mutate - no object suffix has an upper-case X after its dot
            )
    return source_path.stem, "unknown"


def _infer_parent_object_name(source_path: Path) -> str | None:
    for parent in source_path.parents:
        if parent.name.endswith(_APPLICATION_SUFFIX):
            return None
        if parent.name.endswith("^"):
            name, _ = _infer_object_metadata(Path(parent.name[:-1]))
            return name
    return None


def _infer_folder_path(application_root: Path, source_path: Path) -> tuple[str, ...]:
    relative_parts = to_normal_path(source_path).relative_to(to_normal_path(application_root)).parts[:-1]
    return tuple(part for part in relative_parts if not part.endswith("^"))


def _validate_unique_object_files(source_files: tuple[Codesys4SourceFile, ...]) -> None:
    seen: dict[tuple[str | None, str], Path] = {}  # key -> relative path of the first file
    for source_file in source_files:
        key = (source_file.parent_object_name, source_file.object_name)
        previous = seen.get(key)
        if previous is not None:
            raise Codesys4ProjectError(
                f"Object {source_file.object_name!r} is represented by multiple "
                f"source files in the same parent: "
                f"{previous} and {source_file.relative_path}"
            )
        seen[key] = source_file.relative_path


def _optional_file(path: Path) -> Path | None:
    return path if path.is_file() else None


def _device_metadata(project_root: Path) -> dict[str, Any]:
    path = project_root / "Devices" / "DeviceTree.json"
    if not path.is_file():
        return {
            "device_tree_path": None,
            "device_name": None,
            "device_type": None,
            "device_id": None,
            "device_version": None,
        }
    try:
        data = json.loads(path.read_text(encoding=ENCODING))
        identification = data["identification"]
        return {
            "device_tree_path": path,
            "device_name": data["deviceName"],
            "device_type": int(identification["type"]),
            "device_id": str(identification["id"]),
            "device_version": str(identification["version"]),
        }
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise Codesys4ProjectError(
            f"Invalid CODESYS 4 device metadata: {path}: {error}"
        ) from error


def _library_ids(path: Path) -> tuple[str, ...]:
    if not path.is_file():
        return ()
    try:
        data = json.loads(path.read_text(encoding=ENCODING))
        references = data.get("references", {})
        library_ids = []
        for reference in references.values():
            if reference.get("$type") == "ManagedLibrary":
                library_id = reference.get("libraryId")
                if not isinstance(library_id, str) or not library_id:
                    raise ValueError("managed library reference has no libraryId")
                library_ids.append(library_id)
        return tuple(library_ids)
    except (OSError, AttributeError, TypeError, ValueError, json.JSONDecodeError) as error:
        raise Codesys4ProjectError(
            f"Invalid CODESYS 4 library metadata: {path}: {error}"
        ) from error


def _library_placeholders(path: Path) -> tuple[tuple[str, str], ...]:
    if not path.is_file():
        return ()
    try:
        data = json.loads(path.read_text(encoding=ENCODING))
        references = data.get("references", {})
        placeholders = []
        for reference in references.values():
            if reference.get("$type") == "Placeholder":
                placeholder = reference.get("placeholder")
                if not isinstance(placeholder, str) or not placeholder:
                    raise ValueError("placeholder library reference has no placeholder")
                try:
                    resolution = _PLACEHOLDER_DEFAULT_RESOLUTIONS[placeholder]
                except KeyError as error:
                    raise ValueError(
                        f"no CODESYS 3.5 default resolution is known for "
                        f"placeholder {placeholder!r}"
                    ) from error
                placeholders.append((placeholder, resolution))
        return tuple(placeholders)
    except (OSError, AttributeError, TypeError, ValueError, json.JSONDecodeError) as error:
        raise Codesys4ProjectError(
            f"Invalid CODESYS 4 library metadata: {path}: {error}"
        ) from error


def _task_groups(path: Path) -> tuple[dict[str, object], ...]:
    if not path.is_file():
        return ()
    try:
        data = json.loads(path.read_text(encoding=ENCODING))
        groups = data.get("taskGroups", [])
        if not isinstance(groups, list):
            raise ValueError("taskGroups must be an array")
        result: list[dict[str, object]] = []
        for group in groups:
            if not isinstance(group, dict):
                raise ValueError("task group must be an object")
            group_name = group.get("groupName")
            tasks = group.get("tasks", {})
            if not isinstance(group_name, str) or not group_name:
                raise ValueError("task group has no groupName")
            if not isinstance(tasks, dict):
                raise ValueError("task group tasks must be an object")
            normalized_tasks = {}
            for task_name, task in tasks.items():
                if not isinstance(task_name, str) or not isinstance(task, dict):
                    raise ValueError("task must have a string name and object value")
                task_type = task.get("type")
                interval = task.get("interval")
                priority = task.get("priority")
                calls = task.get("calls", [])
                if (
                    not isinstance(task_type, str)
                    or task_type not in _TASK_TYPES
                    or not isinstance(interval, int)
                    or not isinstance(priority, int)
                    or not isinstance(calls, list)
                    or not all(isinstance(call, str) and call for call in calls)
                ):
                    raise ValueError(f"invalid task fields: {task_name}")
                if interval <= 0 or priority <= 0:
                    raise ValueError(f"invalid task interval or priority: {task_name}")
                watchdog_time = task.get("watchdogTime", 0)
                watchdog_sensitivity = task.get("watchdogSensitivity", 0)
                if (
                    not isinstance(watchdog_time, int)
                    or watchdog_time < 0
                    or not isinstance(watchdog_sensitivity, int)
                    or watchdog_sensitivity < 0
                ):
                    raise ValueError(f"invalid task watchdog settings: {task_name}")
                if interval % 1000:
                    raise ValueError(
                        f"task interval is not a whole number of milliseconds: "
                        f"{task_name}"
                    )
                normalized_tasks[task_name] = {
                    "type": task_type,
                    "interval_ms": interval // 1000,
                    "priority": priority,
                    "calls": tuple(calls),
                    "watchdog_enable": bool(
                        task.get(
                            "watchdogEnable",
                            False,  # pragma: no mutate - bool(None) is False
                        )
                    ),
                    "watchdog_time": watchdog_time,
                    "watchdog_sensitivity": watchdog_sensitivity,
                }
            result.append({"name": group_name, "tasks": normalized_tasks})
        return tuple(result)
    except (OSError, AttributeError, TypeError, ValueError, json.JSONDecodeError) as error:
        raise Codesys4ProjectError(
            f"Invalid CODESYS 4 task configuration: {path}: {error}"
        ) from error
