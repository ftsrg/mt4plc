"""Clean-room tests of the materializer's mutation triage clauses M-T1 and M-T2.

docs/contracts/codesys-materializer.md, "Mutation triage clauses (phase 4)".
"""

from __future__ import annotations

import dataclasses
import hashlib
import shutil
from pathlib import Path
from typing import Any

import pytest

from mt4plc.platforms.codesys.layout import Codesys4ProjectLayout, discover_codesys4_project
from mt4plc.platforms.codesys.materializer import Codesys4Materializer
from tests.unit.platforms.codesys.test_materializer import (
    R6_FBSDEV,
    _hash_of,
)


@pytest.fixture
def layout(tmp_path: Path) -> Codesys4ProjectLayout:
    destination = tmp_path / "src" / "R6.fbsdev"
    shutil.copytree(R6_FBSDEV, destination)
    return discover_codesys4_project(destination)


@pytest.mark.parametrize("field", ["device_name", "device_type", "device_id", "device_version"])
def test_m_t1_the_missing_metadata_text_is_exact(
    layout: Codesys4ProjectLayout, tmp_path: Path, field: str
) -> None:
    changes: dict[str, Any] = {field: None}
    incomplete = dataclasses.replace(layout, **changes)
    with pytest.raises(ValueError, match=r"^CODESYS 4 project does not provide") as caught:
        Codesys4Materializer().prepare(incomplete, tmp_path / "p.project", tmp_path / "c.log")
    assert str(caught.value) == "CODESYS 4 project does not provide complete device metadata"


def test_m_t2_an_iterable_value_that_json_cannot_encode_is_hashed_as_a_list(
    layout: Codesys4ProjectLayout, tmp_path: Path
) -> None:
    as_set = dataclasses.replace(
        layout, task_groups=({"name": "G", "calls": frozenset({"PLC_PRG"})},)
    )
    as_list = dataclasses.replace(layout, task_groups=({"name": "G", "calls": ["PLC_PRG"]},))
    assert _hash_of(as_set, tmp_path, "set") == _hash_of(as_list, tmp_path, "list")


def test_m_t2_the_task_group_is_part_of_the_hash(
    layout: Codesys4ProjectLayout, tmp_path: Path
) -> None:
    one = dataclasses.replace(layout, task_groups=({"calls": frozenset({"PLC_PRG"})},))
    other = dataclasses.replace(layout, task_groups=({"calls": frozenset({"OTHER"})},))
    assert _hash_of(one, tmp_path, "one") != _hash_of(other, tmp_path, "other")


def test_m_t2_a_hand_built_layout_with_a_frozenset_hashes_to_the_contracts_digest(
    layout: Codesys4ProjectLayout, tmp_path: Path
) -> None:
    small = dataclasses.replace(
        layout,
        device_name="Dev",
        device_type=4096,
        device_id="0000 0004",
        device_version="3.5.1.0",
        library_ids=(),
        library_placeholders=(),
        task_groups=({"calls": frozenset({"PLC_PRG"})},),
        source_files=(),
    )
    head = (
        '{"device": ["Dev", 4096, "0000 0004", "3.5.1.0"], "libraries": [], '
        '"placeholders": [], "tasks": [{"calls": ["PLC_PRG"]}]}'
    )
    assert _hash_of(small, tmp_path, "h") == hashlib.sha256(head.encode("utf-8")).hexdigest()
