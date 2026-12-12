"""Phase 4b: build the SampleObjects fixture (GVL, enum, struct, union, alias) in c4-cli.

Usage (always under the machine lock; one project):
    python tools/codesys_lock.py run --label 'phase4b SampleObjects c4-cli build' -- \
        uv run python tools/smoke/build_sample_objects.py

Steps: open the fixture with the codesys reader (which refuses objects of unknown kinds) and copy
it with `Project.working_copy` to a short scratch root outside `tests/fixtures` (the fixture is
never built in place: a build leaves `.library-cache` and `.compileContexts` behind); then
`c4-cli library restore` and `c4-cli bootapp compile`. Exit code 0 when the compile reports
"Build complete -- 0 errors". The scratch copy is removed afterwards.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from mt4plc.platforms.codesys import CodesysSettings  # noqa: E402
from mt4plc.platforms.codesys.project import open_project  # noqa: E402

CLI = os.environ.get("MT4PLC_C4CLI") or r"C:\Program Files\CODESYS-4\c4-cli.exe"
FIXTURE = ROOT / "tests" / "fixtures" / "reference" / "SampleObjects" / "SampleObjects.fbsdev"
EXT = "\\\\?\\"


def run(cmd: list[str], timeout: int = 900) -> tuple[int, str]:
    t0 = time.monotonic()
    p = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout)
    text = p.stdout + p.stderr
    print(f"$ c4-cli {cmd[1]} {cmd[2]} ...  exit={p.returncode}  {time.monotonic() - t0:.1f}s")
    print(text.strip())
    return p.returncode, text


def main() -> int:
    project = open_project(FIXTURE, CodesysSettings(gateway="unused", device="unused"))
    print("POUs:", ", ".join(p.ref.pou for p in project.pous))
    print("declarations:", len(project.declarations()))
    work = Path(tempfile.mkdtemp(prefix="p4b_", dir="C:\\"))  # short root, outside the fixtures
    try:
        copy = project.working_copy(work / FIXTURE.name)
        app = copy.root / "Application.iecapp^"
        out = work / "out"
        out.mkdir()
        rc, _ = run([CLI, "library", "restore", str(app)])
        if rc != 0:
            return 1
        rc, text = run([CLI, "bootapp", "compile", str(app), str(out)])
        ok = rc == 0 and "Build complete -- 0 errors" in text
        print("RESULT:", "OK" if ok else "FAILED")
        return 0 if ok else 1
    finally:
        shutil.rmtree(EXT + str(work), ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
