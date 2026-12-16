"""Clean-room tests of the materializer's "Mutation triage clauses (checkpoint 3)": M-U2.

docs/contracts/codesys-materializer.md. Under ``windows_text_defaults`` (cp1252 for ``Path.open``
without ``encoding``, CRLF for writes without ``newline``).

The write half of M-U2 is a plain contract clause. The read half (a contrived manifest text) is
not tested, by author decision 2026-12-12 (checkpoint 6).
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from mt4plc.platforms.codesys.layout import Codesys4ProjectLayout, discover_codesys4_project
from tests.unit.platforms.codesys.test_materializer import (
    N_SOURCES,
    R6_FBSDEV,
    FakeAdapter,
    _materialize,
)


@pytest.fixture
def layout(tmp_path: Path) -> Codesys4ProjectLayout:
    destination = tmp_path / "src" / "R6.fbsdev"
    shutil.copytree(R6_FBSDEV, destination)
    return discover_codesys4_project(destination)


@pytest.mark.usefixtures("windows_text_defaults")
def test_mu2_the_written_manifest_has_lf_line_endings_and_no_cr(
    layout: Codesys4ProjectLayout, tmp_path: Path
) -> None:
    _materialize(layout, FakeAdapter(), tmp_path)
    raw = (tmp_path / "p.manifest.json").read_bytes()
    assert b"\r" not in raw
    assert b"\n" in raw  # indent=2: several lines
    data = json.loads(raw.decode("utf-8"))
    assert raw == json.dumps(data, indent=2).encode("utf-8")
    assert data["object_count"] == N_SOURCES
