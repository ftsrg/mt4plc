"""``report --json`` against docs/schemas/report-1.schema.json.

A small validator for the JSON Schema keywords the schema uses (no jsonschema dependency): type,
const, enum, required, properties, additionalProperties, items, $ref to #/$defs, allOf, minimum.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from mt4plc.report import REPORT_SCHEMA, report_to_json
from tests.support import write_project
from tests.unit.report.test_report import _report

if TYPE_CHECKING:
    from tests.conftest import Cli

SCHEMA_PATH = Path(__file__).parents[3] / "docs" / "schemas" / "report-1.schema.json"
TYPES: dict[str, Any] = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "null": type(None),
}


def _schema() -> dict[str, Any]:
    loaded = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def _is(value: object, name: str) -> bool:
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if name == "number":
        return isinstance(value, int | float) and not isinstance(value, bool)
    return isinstance(value, TYPES[name])


def errors(value: object, schema: dict[str, Any], root: dict[str, Any], at: str = "$") -> list[str]:
    """Where ``value`` breaks ``schema`` (empty: it is valid)."""
    found: list[str] = []
    if "$ref" in schema:
        name = schema["$ref"].removeprefix("#/$defs/")
        found += errors(value, root["$defs"][name], root, at)
    for part in schema.get("allOf", ()):
        found += errors(value, part, root, at)
    if "type" in schema:
        names = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_is(value, n) for n in names):
            return [*found, f"{at}: {value!r} is not {names}"]
    if "const" in schema and value != schema["const"]:
        found.append(f"{at}: {value!r} != {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        found.append(f"{at}: {value!r} not in {schema['enum']}")
    if "minimum" in schema and isinstance(value, int | float) and value < schema["minimum"]:
        found.append(f"{at}: {value!r} < {schema['minimum']}")
    if isinstance(value, dict):
        found += [f"{at}: no {key!r}" for key in schema.get("required", ()) if key not in value]
        properties = schema.get("properties", {})
        extra = schema.get("additionalProperties", True)
        for key, item in value.items():
            if key in properties:
                found += errors(item, properties[key], root, f"{at}.{key}")
            elif extra is False:
                found.append(f"{at}: unexpected {key!r}")
            elif isinstance(extra, dict):
                found += errors(item, extra, root, f"{at}.{key}")
    if isinstance(value, list) and "items" in schema:
        for index, item in enumerate(value):
            found += errors(item, schema["items"], root, f"{at}[{index}]")
    return found


def test_the_schema_names_the_report_schema() -> None:
    assert _schema()["$id"] == REPORT_SCHEMA


def test_a_built_report_matches_the_schema() -> None:
    schema = _schema()
    assert errors(report_to_json(_report()), schema, schema) == []


def test_report_json_of_a_pipeline_matches_the_schema(cli: Cli, tmp_path: Path) -> None:
    config = str(write_project(tmp_path))
    for argv in (["init"], ["check"], ["mutants", "generate"], ["run"]):
        assert cli(*argv, "--config", config).code == 0
    data = cli("report", "--json", "--config", config).json()
    schema = _schema()
    assert errors(data, schema, schema) == []


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ({"schema": "mt4plc.report/0"}, "$.schema: 'mt4plc.report/0' != 'mt4plc.report/1'"),
        ({"scores": "best"}, "$.scores: 'best' not in ['current', 'last-known']"),
        ({"extra": 1}, "$: unexpected 'extra'"),
        ({"scope": [1]}, "$.scope[0]: 1 is not ['string']"),
        ({"plcverif": {"equivalent": True}}, "$.plcverif.equivalent: True is not ['integer']"),
    ],
)
def test_the_validator_finds_errors(change: dict[str, object], error: str) -> None:
    schema = _schema()
    data = {**report_to_json(_report()), **change}
    assert error in errors(data, schema, schema)


def test_the_validator_checks_required_keys_refs_and_minimum() -> None:
    schema = _schema()
    data = report_to_json(_report())
    project = data["project"]
    assert isinstance(project, dict)
    broken = {**data, "project": {**project, "dead": -1}}
    assert errors(broken, schema, schema) == ["$.project.dead: -1 < 0"]
    del broken["mutants"]
    assert "$: no 'mutants'" in errors(broken, schema, schema)
