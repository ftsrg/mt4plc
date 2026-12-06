"""Build a fixture's CODESYS 4 project with c4-cli on a throwaway short-path copy.

Usage (always under the machine lock):
    python tools/codesys_lock.py run --wait 1800 --label 'build <fixture>' -- \
        uv run --no-project --python 3.12 --with python-dotenv python tools/smoke/build_fixture.py <path/to/X.fbsdev>

Steps, as found in phase 0: `c4-cli library restore <app>` (fills .library-cache), then
`c4-cli bootapp compile <app> <outdir>` (as the old Codesys4Cli.compile). The fixture itself is never
modified. Exit code: 0 when the compile reports success, else 1.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
CLI = os.environ.get("MT4PLC_C4CLI") or r"C:\Program Files\CODESYS-4\c4-cli.exe"
EXT = "\\\\?\\"


def run(cmd: list[str], timeout: int = 900) -> int:
    t0 = time.monotonic()
    p = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout)
    tail = "\n".join((p.stdout + p.stderr).strip().splitlines()[-8:])
    print(f"$ {' '.join(cmd[1:3])} ...  exit={p.returncode}  {time.monotonic() - t0:.1f}s\n{tail}\n")
    return p.returncode


def main(fbsdev: Path) -> int:
    fbsdev = fbsdev.resolve()
    work = Path(tempfile.mkdtemp(prefix="bf_", dir="C:\\"))  # short root: paths exceed MAX_PATH
    try:
        dst = work / fbsdev.name
        shutil.copytree(EXT + str(fbsdev), EXT + str(dst))
        app = dst / "Application.iecapp^"
        out = work / "out"
        out.mkdir()
        if run([CLI, "library", "restore", str(app)]) != 0:
            return 1
        rc = run([CLI, "bootapp", "compile", str(app), str(out)])
        return 0 if rc == 0 else 1
    finally:
        shutil.rmtree(EXT + str(work), ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
