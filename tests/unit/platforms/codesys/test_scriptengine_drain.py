"""Script engine, contract S-T6: `_Drain.collect` with a grandchild that keeps the pipes open.

Written by the clean-room tester as a finding (phase 4 mutation triage); the code was fixed, and
the test moved here from tests/pending_findings/ unchanged.
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from mt4plc.platforms.codesys import scriptengine
from tests.unit.platforms.codesys.test_scriptengine_triage import _kill_pid, _spawn

GRANDCHILD = (
    "import subprocess, sys\n"
    "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(25)'])\n"
    "open(sys.argv[1], 'w').write(str(child.pid))\n"
    "sys.stdout.write('parent-out'); sys.stdout.flush()\n"
    "sys.stderr.write('parent-err'); sys.stderr.flush()\n"
)


def test_collect_returns_after_join_seconds_when_a_grandchild_keeps_the_pipes_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Contract S-T6: `collect` returns after at most JOIN_SECONDS per reader even when a
    # grandchild process keeps a pipe open. Here JOIN_SECONDS is 1 s and the grandchild lives
    # 25 s: `collect` returns only when the grandchild is gone (about 25 s), on Windows and in
    # WSL alike.
    monkeypatch.setattr(scriptengine._Drain, "JOIN_SECONDS", 1.0)
    pid_file = tmp_path / "grandchild.pid"
    process = _spawn(GRANDCHILD, str(pid_file))
    try:
        drain = scriptengine._Drain(process)
        process.wait(timeout=60)
        started = time.monotonic()
        stdout, stderr = drain.collect()
        elapsed = time.monotonic() - started
        assert (stdout, stderr) == ("parent-out", "parent-err")
        assert elapsed < 8
    finally:
        # The readers close the streams themselves when they end (contract S-U10); closing them
        # here too is not needed, and could race with a reader that closes them at the same time.
        if pid_file.exists():
            _kill_pid(int(pid_file.read_text(encoding="utf-8")))
