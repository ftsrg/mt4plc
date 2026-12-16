"""Clean-room tests of the layout's "Mutation triage clauses (checkpoint 3)": L-U5.

docs/contracts/codesys-layout.md. The JSON metadata files are written here as UTF-8 bytes and read
under ``windows_text_defaults`` (cp1252 for ``Path.open`` without ``encoding``).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from mt4plc.platforms.codesys.layout import Codesys4ProjectError, discover_codesys4_project
from tests.unit.platforms.codesys.test_layout import (
    APP,
    GOOD_DEVICE,
    GOOD_TASK,
    STANDARD_RESOLUTION,
    make_project,
)

LODZ = "Łódź"


def write_utf8_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json.dumps(data, ensure_ascii=False).encode("utf-8"))


def test_the_contracts_bytes_do_not_decode_as_cp1252() -> None:
    # The premise of L-U5: `Ł` is C5 81 in UTF-8, and 81 is undefined in cp1252.
    assert "Ł".encode() == b"\xc5\x81"
    with pytest.raises(UnicodeDecodeError):
        LODZ.encode("utf-8").decode("cp1252")


@pytest.mark.usefixtures("windows_text_defaults")
class TestLU5JsonFilesAreReadAsUtf8:
    def test_a_device_name(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        write_utf8_json(proj / "Devices" / "DeviceTree.json", {**GOOD_DEVICE, "deviceName": LODZ})
        layout = discover_codesys4_project(proj)
        assert layout.device_name == LODZ
        assert (layout.device_type, layout.device_id, layout.device_version) == (
            4096,
            "0000 0004",
            "3.5.1.0",
        )

    def test_a_managed_library_id(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        library_id = f"{LODZ}, 1.0 (x)"
        write_utf8_json(
            proj / APP / "Libraries.json",
            {
                "references": {"L": {"$type": "ManagedLibrary", "libraryId": library_id}},
                "placeholderOverrides": {},
            },
        )
        layout = discover_codesys4_project(proj)
        assert layout.library_ids == (library_id,)
        assert layout.library_placeholders == ()

    def test_a_known_placeholder_next_to_a_reference_with_non_ascii_text(
        self, tmp_path: Path
    ) -> None:
        proj = make_project(tmp_path)
        write_utf8_json(
            proj / APP / "Libraries.json",
            {
                "references": {
                    "Std": {"$type": "Placeholder", "placeholder": "Standard"},
                    "L": {"$type": "ManagedLibrary", "libraryId": f"{LODZ}, 1.0 (x)"},
                },
                "placeholderOverrides": {},
            },
        )
        layout = discover_codesys4_project(proj)
        assert layout.library_placeholders == (("Standard", STANDARD_RESOLUTION),)
        assert layout.library_ids == (f"{LODZ}, 1.0 (x)",)

    def test_a_task_name(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        write_utf8_json(
            proj / APP / "TaskConfiguration.json",
            {
                "taskGroups": [{"groupName": "G", "tasks": {LODZ: GOOD_TASK}}],
                "systemEvents": [],
            },
        )
        (group,) = discover_codesys4_project(proj).task_groups
        assert list(group["tasks"]) == [LODZ]  # type: ignore[call-overload]
        assert group["tasks"][LODZ]["calls"] == ("PLC_PRG",)  # type: ignore[index]

    def test_a_file_that_is_not_utf8_is_still_an_error(self, tmp_path: Path) -> None:
        # Not part of L-U5; the contrast: bytes that are cp1252 but not UTF-8 do not decode.
        proj = make_project(tmp_path)
        (proj / "Devices").mkdir()
        text = json.dumps({**GOOD_DEVICE, "deviceName": "Prüf"}, ensure_ascii=False)
        (proj / "Devices" / "DeviceTree.json").write_bytes(text.encode("cp1252"))
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)
