"""Materializer: contract clauses the copied code does not meet (findings, not xfail).

Each test follows docs/contracts/codesys-materializer.md literally. Everything else of the
clean-room suite is in tests/unit/platforms/codesys/test_materializer.py.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from mt4plc.platforms.codesys.layout import discover_codesys4_project
from tests.unit.platforms.codesys.test_materializer import (
    R6_FBSDEV,
    FakeAdapter,
    _manifest,
    _materialize,
)


def test_a_manifest_that_is_not_utf8_means_rebuild(tmp_path: Path) -> None:
    # Contract: "A damaged manifest means rebuild, never an error: unreadable, not valid JSON, ..."
    # The manifest holds bytes that are not UTF-8 (a damaged file); `materialize` raises
    # UnicodeDecodeError instead of building again.
    project = tmp_path / "src" / "R6.fbsdev"
    shutil.copytree(R6_FBSDEV, project)
    layout = discover_codesys4_project(project)
    out = tmp_path / "out"
    adapter = FakeAdapter()
    _materialize(layout, adapter, out)
    (out / "p.manifest.json").write_bytes(b"\xff\xfe\x00\x01")
    adapter.calls.clear()
    result = _materialize(layout, adapter, out)
    assert result.reused is False
    assert adapter.kinds == ["run", "validate"]
    assert _manifest(out)["manifest_version"] == 2
