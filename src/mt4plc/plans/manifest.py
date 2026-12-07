"""``manifest.json``: how a rendered plan maps to tests (plan §3.4).

Verdicts and kills belong to tests; the manifest traces a test back to the plan case it came from.
Test names in ``cases`` are qualified as they appear in a run's ``killing_tests``
(for example ``TS_FB_Conveyor_1a2b3c4d.Test_test1``).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

MANIFEST_SCHEMA = "mt4plc.manifest/1"


class ManifestFormatError(ValueError):
    """The manifest does not follow the schema."""


@dataclass(frozen=True)
class Manifest:
    plan_id: str
    renderer: str
    test_fb: str
    cases: Mapping[str, tuple[str, ...]]
    semantics: Mapping[str, str] = field(default_factory=dict)
    files: tuple[str, ...] = ()

    def case_of(self, test: str) -> str | None:
        """The plan case a (qualified) test was rendered from."""
        return next((case for case, tests in self.cases.items() if test in tests), None)

    def to_json(self) -> dict[str, object]:
        return {
            "schema": MANIFEST_SCHEMA,
            "plan_id": self.plan_id,
            "renderer": self.renderer,
            "test_fb": self.test_fb,
            "semantics": dict(self.semantics),
            "cases": {case: list(tests) for case, tests in self.cases.items()},
            "files": list(self.files),
        }

    @staticmethod
    def from_json(data: object) -> Manifest:
        if not isinstance(data, dict) or data.get("schema") != MANIFEST_SCHEMA:
            raise ManifestFormatError(f"not a {MANIFEST_SCHEMA} manifest")
        strings = {}
        for key in ("plan_id", "renderer", "test_fb"):
            value = data.get(key)
            if not isinstance(value, str):
                raise ManifestFormatError(f"manifest.{key}: expected a string")
            strings[key] = value
        return Manifest(
            plan_id=strings["plan_id"],
            renderer=strings["renderer"],
            test_fb=strings["test_fb"],
            semantics=_str_map(data.get("semantics"), "semantics"),
            cases={k: _str_tuple(v, f"cases.{k}") for k, v in _obj(data.get("cases")).items()},
            files=_str_tuple(data.get("files"), "files"),
        )


def _obj(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ManifestFormatError("manifest.cases: expected an object")
    return {str(k): v for k, v in value.items()}


def _str_tuple(value: object, where: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
        raise ManifestFormatError(f"manifest.{where}: expected a list of strings")
    return tuple(value)


def _str_map(value: object, where: str) -> dict[str, str]:
    if not isinstance(value, dict) or not all(isinstance(v, str) for v in value.values()):
        raise ManifestFormatError(f"manifest.{where}: expected an object of strings")
    return {str(k): v for k, v in value.items()}
