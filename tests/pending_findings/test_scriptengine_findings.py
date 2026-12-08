"""Script engine: contract clauses the copied code does not meet (findings, not xfail).

Each test follows docs/contracts/codesys-scriptengine.md literally. Everything else of the
clean-room suite is in tests/unit/platforms/codesys/test_scriptengine.py.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from mt4plc.platforms.codesys.scriptengine import Codesys35Adapter, ScriptBuilder


def test_the_campaign_script_needs_a_project_path() -> None:
    # "Each method ... raises ValueError when a required path is empty": the project path of
    # build_run_campaign_script is empty here (result_path and remote_result_path do raise).
    with pytest.raises(ValueError, match=r"."):
        ScriptBuilder().build_run_campaign_script("", ["TS_Shadow"], "Gateway-1", "0001")


@pytest.mark.skipif(sys.platform != "win32", reason="the stand-in is a .cmd file")
def test_a_script_run_that_prints_a_lot_still_ends(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Contract: _run_script "waits for the marker or the process end" and returns the process's
    # result. A process that ends after writing 200 KB to stdout (more than a pipe holds) must
    # not make the adapter wait for the whole timeout (here 8 s instead of 900 s).
    monkeypatch.setattr(Codesys35Adapter, "SCRIPT_TIMEOUT_SECONDS", 8)
    root = tmp_path / "install"
    (root / "Common").mkdir(parents=True)
    (root / "Profiles").mkdir()
    (root / "Profiles" / "P.profile.xml").write_text("<profile/>", encoding="utf-8")
    program = root / "standin.py"
    program.write_text("print('x' * 200000)\n", encoding="utf-8")
    command = root / "Common" / "CODESYS.cmd"
    command.write_text(f'@"{sys.executable}" "{program}" %*\r\n', encoding="utf-8")
    adapter = Codesys35Adapter(str(command), env=dict(os.environ))
    result = adapter._run_script(str(tmp_path / "p.project"), "pass\n")
    assert result.returncode == 0
    assert len(result.stdout) >= 200000
