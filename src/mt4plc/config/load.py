"""Reading and validating ``mt4plc.toml`` (plan §3.1). File-based; never starts a tool.

Order of validation:

1. ``platform`` is checked first, before anything else in the file: a value in ``PLANNED`` stops
   with its message (exit code 5); any other unknown or missing value lists the valid platforms.
2. The file's structure: sections, keys and types; ``[[target]]`` entries with exactly one of
   ``test`` / ``plan``; the ``[mutation]`` and ``[<platform>]`` sections.
3. The name-level rules that need no project: rule 4 (``mutate_helpers`` must not contain the
   target's own ``fb`` or any test FB) and rule 5 (each ``fb`` is the target of at most one
   ``[[target]]``). Names are compared case-insensitively.

Rules 2, 3 and 6 need the project; see :mod:`mt4plc.config.validate`.
"""

from __future__ import annotations

import dataclasses
import hashlib
import tomllib
import typing
from collections.abc import Mapping
from pathlib import Path

from mt4plc.config.schema import DEFAULT_OPERATORS, Config, MutationConfig, Target
from mt4plc.errors import ConfigError, PlatformNotSupported
from mt4plc.mutation.operators import OPERATORS
from mt4plc.platforms.base import PLANNED, Platform, PlatformSettings

TOP_LEVEL = ("project", "target", "mutation")
PROJECT_KEYS = ("platform", "path")
TARGET_KEYS = ("fb", "mutate_helpers", "test", "plan")
MUTATION_KEYS = ("operators", "skip_division_mod")


def load_config(path: Path, platforms: Mapping[str, Platform]) -> Config:
    """Read and validate the config file at ``path``."""
    try:
        data = path.read_bytes()
    except OSError as error:
        raise ConfigError(f"cannot read {path}: {error.strerror or error}") from None
    return parse_config(data, path, platforms)


def parse_config(data: bytes, path: Path, platforms: Mapping[str, Platform]) -> Config:
    """Validate the config file contents ``data``; ``path`` locates it (relative paths)."""
    name = path.name
    try:
        text = data.decode("utf-8")  # pragma: no mutate - "UTF-8" is utf-8
        doc = tomllib.loads(text)
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ConfigError(f"{name}: not valid TOML: {error}") from None

    platform, project = _platform(doc, name, platforms)  # rule 1: before any other validation
    _check_sections(doc, name, platform, platforms)
    _check_keys(project, PROJECT_KEYS, f"{name}: [project]")
    project_path = _required_str(project, "path", f"{name}: [project]")
    targets = _targets(doc, name)
    _check_names(targets, name)
    return Config(
        path=path,
        config_hash="sha256:" + hashlib.sha256(data).hexdigest(),
        platform=platform,
        project_path=(path.parent / project_path).resolve(),
        targets=targets,
        mutation=_mutation(doc, name),
        settings=parse_settings(
            platform.settings, doc.get(platform.name, {}), f"{name}: [{platform.name}]"
        ),
    )


def _platform(
    doc: Mapping[str, object], name: str, platforms: Mapping[str, Platform]
) -> tuple[Platform, dict[str, object]]:
    """The platform named in ``[project]`` and the ``[project]`` table it was found in."""
    project = doc.get("project")
    table: dict[str, object] = project if isinstance(project, dict) else {}
    value = table.get("platform")
    if isinstance(value, str) and value in PLANNED:
        raise PlatformNotSupported(PLANNED[value])
    if isinstance(value, str) and value in platforms:
        return platforms[value], table
    valid = ", ".join(sorted(platforms))
    if value is None:
        raise ConfigError(f"{name}: [project] platform is missing; valid platforms: {valid}")
    raise ConfigError(f"{name}: unknown platform {value!r}; valid platforms: {valid}")


def _check_sections(
    doc: Mapping[str, object], name: str, platform: Platform, platforms: Mapping[str, Platform]
) -> None:
    known_platforms = set(platforms) | set(PLANNED)
    for key in doc:
        if key in TOP_LEVEL or key == platform.name:
            continue
        if key in known_platforms:
            raise ConfigError(
                f'{name}: [{key}] is only valid when platform = "{key}" '
                f'(this project is "{platform.name}")'
            )
        raise ConfigError(f"{name}: unknown section [{key}]")


def _targets(doc: Mapping[str, object], name: str) -> tuple[Target, ...]:
    raw = doc.get("target")
    if not isinstance(raw, list) or not raw:
        raise ConfigError(f"{name}: at least one [[target]] is required")
    targets: list[Target] = []
    for number, entry in enumerate(raw, start=1):
        where = f"{name}: [[target]] #{number}"
        if not isinstance(entry, dict):
            raise ConfigError(f"{where}: expected a table")
        _check_keys(entry, TARGET_KEYS, where)
        fb = _required_str(entry, "fb", where)
        helpers = _str_list(entry, "mutate_helpers", where)
        test = _optional_str(entry, "test", where)
        plan = _optional_str(entry, "plan", where)
        if (test is None) == (plan is None):
            raise ConfigError(f"{where} ({fb}): set exactly one of test and plan")
        targets.append(Target(fb=fb, mutate_helpers=helpers, test=test, plan=plan))
    return tuple(targets)


def _check_names(targets: tuple[Target, ...], name: str) -> None:
    seen: set[str] = set()
    for target in targets:  # rule 5
        if target.fb.upper() in seen:
            raise ConfigError(f"{name}: {target.fb} is the fb of more than one [[target]]")
        seen.add(target.fb.upper())
    tests = {t.test.upper() for t in targets if t.test is not None}
    for target in targets:  # rule 4
        for helper in target.mutate_helpers:
            if helper.upper() == target.fb.upper():
                raise ConfigError(
                    f"{name}: target {target.fb}: mutate_helpers must not contain its own fb"
                )
            if helper.upper() in tests:
                raise ConfigError(
                    f"{name}: target {target.fb}: mutate_helpers must not contain "
                    f"the test FB {helper}"
                )


def _mutation(doc: Mapping[str, object], name: str) -> MutationConfig:
    if "mutation" not in doc:
        return MutationConfig()
    where = f"{name}: [mutation]"
    table = _table(doc, "mutation", name)
    _check_keys(table, MUTATION_KEYS, where)
    operators = _str_list(table, "operators", where) if "operators" in table else DEFAULT_OPERATORS
    if not operators:
        raise ConfigError(f"{where}: operators must not be empty")
    for operator in operators:
        if operator not in OPERATORS:
            raise ConfigError(
                f"{where}: unknown operator {operator!r}; valid operators: {', '.join(OPERATORS)}"
            )
    skip = table.get("skip_division_mod", True)
    if not isinstance(skip, bool):
        raise ConfigError(f"{where}: skip_division_mod must be true or false")
    return MutationConfig(operators=operators, skip_division_mod=skip)


def parse_settings(schema: type[PlatformSettings], table: object, where: str) -> PlatformSettings:
    """Fill the platform's settings dataclass from its TOML table, by field name and type."""
    if not isinstance(table, dict):
        raise ConfigError(f"{where}: expected a table")
    fields = {f.name: f for f in dataclasses.fields(schema)}
    hints = typing.get_type_hints(schema)
    _check_keys(table, tuple(fields), where)
    values: dict[str, object] = {}
    for key, spec in fields.items():
        if key not in table:
            if spec.default is dataclasses.MISSING:
                raise ConfigError(f"{where}: {key} is required")
            continue
        value = table[key]
        expected = hints[key]
        if type(value) is not expected:
            raise ConfigError(f"{where}: {key} must be of type {expected.__name__}")
        values[key] = value
    return schema(**values)


# ---------------------------------------------------------------------- helpers


def _table(doc: Mapping[str, object], key: str, name: str) -> dict[str, object]:
    value = doc.get(key)
    if not isinstance(value, dict):
        raise ConfigError(f"{name}: [{key}] must be a table")
    return value


def _check_keys(table: Mapping[str, object], allowed: tuple[str, ...], where: str) -> None:
    for key in table:
        if key not in allowed:
            raise ConfigError(f"{where}: unknown key {key!r}; valid keys: {', '.join(allowed)}")


def _required_str(table: Mapping[str, object], key: str, where: str) -> str:
    value = _optional_str(table, key, where)
    if value is None:
        raise ConfigError(f"{where}: {key} is required")
    return value


def _optional_str(table: Mapping[str, object], key: str, where: str) -> str | None:
    if key not in table:
        return None
    value = table[key]
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{where}: {key} must be a non-empty string")
    return value


def _str_list(table: Mapping[str, object], key: str, where: str) -> tuple[str, ...]:
    value = table.get(key, [])
    if not isinstance(value, list) or not all(isinstance(x, str) and x.strip() for x in value):
        raise ConfigError(f"{where}: {key} must be a list of non-empty strings")
    return tuple(value)
