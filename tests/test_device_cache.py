"""tests/device_cache.py: a project copy's device cache, filled from device repositories."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.device_cache import (
    CACHE,
    FIXTURES,
    DeviceCacheError,
    DeviceId,
    default_repositories,
    devices,
    fill,
    main,
)

WIN = DeviceId(4096, "0000 0004", "3.5.21.50")
CHILD = DeviceId(4096, "0000 0001", "3.5.22.30")


def _project(root: Path, tree: dict[str, object], *, bom: bool = False) -> Path:
    fbsdev = root / "p.fbsdev"
    (fbsdev / "Devices").mkdir(parents=True)
    text = json.dumps(tree)
    (fbsdev / "Devices" / "DeviceTree.json").write_text(("﻿" if bom else "") + text, "utf-8")
    return fbsdev


def _node(device: DeviceId, children: list[dict[str, object]] | None = None) -> dict[str, object]:
    ident = {"type": device.type, "id": device.id, "version": device.version}
    return {"deviceName": "d", "identification": ident, "children": children or []}


def _repo(root: Path, device: DeviceId, name: str, data: bytes) -> Path:
    folder = root / device.folder
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(data)
    return root


def test_devices_reads_the_tree_with_its_children_once_each(tmp_path: Path) -> None:
    tree = _node(WIN, [_node(CHILD), _node(WIN)])
    assert devices(_project(tmp_path, tree, bom=True)) == [CHILD, WIN]


def test_fill_copies_the_description_byte_for_byte_under_the_cached_name(tmp_path: Path) -> None:
    fbsdev = _project(tmp_path / "copy", _node(WIN))
    repo = _repo(tmp_path / "repo", WIN, "device.xml", b"\xef\xbb\xbf<DeviceDescription/>\r\n")
    target = fbsdev / CACHE / "4096" / "0000 0004" / "3.5.21.50" / "device.devdesc.xml"
    assert fill(fbsdev, [repo]) == [target]
    assert target.read_bytes() == b"\xef\xbb\xbf<DeviceDescription/>\r\n"
    assert fill(fbsdev, [repo]) == []  # already complete: nothing written again


def test_the_first_repository_with_the_device_wins(tmp_path: Path) -> None:
    fbsdev = _project(tmp_path / "copy", _node(WIN))
    empty = tmp_path / "empty"
    empty.mkdir()
    first = _repo(tmp_path / "first", WIN, "a.xml", b"first")
    second = _repo(tmp_path / "second", WIN, "device.xml", b"second")
    fill(fbsdev, [empty, first, second])
    assert (fbsdev / CACHE / WIN.folder / "device.devdesc.xml").read_bytes() == b"first"


def test_files_other_than_xml_are_not_descriptions(tmp_path: Path) -> None:
    fbsdev = _project(tmp_path / "copy", _node(WIN))
    repo = _repo(tmp_path / "repo", WIN, "device.ico", b"icon")
    with pytest.raises(DeviceCacheError):
        fill(fbsdev, [repo])


def test_a_missing_device_is_named_and_nothing_is_written(tmp_path: Path) -> None:
    fbsdev = _project(tmp_path / "copy", _node(WIN, [_node(CHILD)]))
    repo = _repo(tmp_path / "repo", CHILD, "device.xml", b"child")
    with pytest.raises(DeviceCacheError) as info:
        fill(fbsdev, [repo])
    message = str(info.value)
    assert "(4096, 0000 0004, 3.5.21.50)" in message
    assert "0000 0001" not in message
    assert str(repo) in message
    assert not (fbsdev / CACHE).exists()


def test_a_project_inside_the_fixtures_is_refused() -> None:
    with pytest.raises(ValueError, match="copy the fixture first"):
        fill(FIXTURES / "reference" / "R6_handmade" / "R6_handmade.fbsdev", [])


def test_default_repositories_are_codesys35_then_the_codesys4_extensions(tmp_path: Path) -> None:
    c4 = tmp_path / "C4"
    (c4 / "extensions" / "B.Ext" / "1.0" / "cdsV3Devs").mkdir(parents=True)
    (c4 / "extensions" / "A.Ext" / "2.0" / "cdsV3Devs").mkdir(parents=True)
    (c4 / "extensions" / "C.Ext" / "1.0" / "other").mkdir(parents=True)
    env = {"ProgramData": str(tmp_path / "PD"), "MT4PLC_C4CLI": str(c4 / "c4-cli.exe")}
    assert default_repositories(env) == [
        tmp_path / "PD" / "CODESYS" / "Devices",
        c4 / "extensions" / "A.Ext" / "2.0" / "cdsV3Devs",
        c4 / "extensions" / "B.Ext" / "1.0" / "cdsV3Devs",
    ]


def test_main_reports_usage_missing_devices_and_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([]) == 2
    fbsdev = _project(tmp_path / "copy", _node(WIN))
    monkeypatch.setenv("ProgramData", str(tmp_path / "PD"))
    monkeypatch.setenv("MT4PLC_C4CLI", str(tmp_path / "none" / "c4-cli.exe"))
    assert main([str(fbsdev)]) == 1
    _repo(tmp_path / "PD" / "CODESYS" / "Devices", WIN, "device.xml", b"x")
    assert main([str(fbsdev)]) == 0
    assert main([str(fbsdev)]) == 0
    out = capsys.readouterr().out
    assert "wrote " in out
    assert "cache complete" in out
