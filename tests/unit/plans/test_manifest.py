from __future__ import annotations

import copy
from typing import Any

import pytest

from mt4plc.plans import Manifest, ManifestFormatError

DATA: dict[str, Any] = {
    "schema": "mt4plc.manifest/1",
    "plan_id": "sha256:p",
    "renderer": "codesys/counit@1",
    "test_fb": "TS_FB_A_12345678",
    "semantics": {"cycles": "one call per state"},
    "cases": {"test1": ["TS_FB_A_12345678.Test_test1"], "test2": ["TS_FB_A_12345678.Test_test2"]},
    "files": ["TS_FB_A_12345678.fb.st"],
}


def test_reads_and_writes() -> None:
    manifest = Manifest.from_json(DATA)
    assert manifest == Manifest(
        plan_id="sha256:p",
        renderer="codesys/counit@1",
        test_fb="TS_FB_A_12345678",
        cases={
            "test1": ("TS_FB_A_12345678.Test_test1",),
            "test2": ("TS_FB_A_12345678.Test_test2",),
        },
        semantics={"cycles": "one call per state"},
        files=("TS_FB_A_12345678.fb.st",),
    )
    assert manifest.to_json() == DATA


def test_case_of_traces_a_test_back_to_its_plan_case() -> None:
    manifest = Manifest.from_json(DATA)
    assert manifest.case_of("TS_FB_A_12345678.Test_test2") == "test2"
    assert manifest.case_of("TS_Other.Test_test2") is None


def _with(key: str, value: object) -> dict[str, Any]:
    data = copy.deepcopy(DATA)
    data[key] = value
    return data


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ([], "not a mt4plc.manifest/1 manifest"),
        (_with("schema", "mt4plc.manifest/2"), "not a mt4plc.manifest/1 manifest"),
        (_with("plan_id", 1), r"manifest\.plan_id: expected a string"),
        (_with("renderer", None), r"manifest\.renderer: expected a string"),
        (_with("test_fb", []), r"manifest\.test_fb: expected a string"),
        (_with("cases", []), r"^manifest\.cases: expected an object$"),
        (_with("cases", {"test1": "x"}), r"manifest\.cases\.test1: expected a list of strings"),
        (_with("files", [1]), r"manifest\.files: expected a list of strings"),
        (_with("semantics", {"a": 1}), r"manifest\.semantics: expected an object of strings"),
        (_with("semantics", []), r"manifest\.semantics: expected an object of strings"),
    ],
)
def test_rejects_malformed_manifests(data: object, message: str) -> None:
    with pytest.raises(ManifestFormatError, match=message):
        Manifest.from_json(data)
