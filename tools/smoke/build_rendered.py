"""Phase 3: render a reference project's campaign plan into a CoUnit suite and build it in c4-cli.

Usage (always under the machine lock; one project per call):
    python tools/codesys_lock.py run --wait 1800 --label 'phase3 R1 render build' -- \
        uv run python tools/smoke/build_rendered.py R1_g4ltl_ex4

Steps: render the plan `tests/fixtures/reference/<folder>/*_passed.csv` with the codesys renderer;
copy the project to a short scratch root with `Project.working_copy` (the fixture is never
modified); write the rendered files into the copy; replace `PLC_PRG` by one that runs only the
rendered suite (what the campaign's `update_plc_prg` wrote); `c4-cli library restore`, then
`c4-cli bootapp compile`. Exit code 0 when the compile reports "Build complete -- 0 errors".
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

from mt4plc.config import load_config  # noqa: E402
from mt4plc.platforms.base import PLATFORMS  # noqa: E402
from mt4plc.plans import TestPlan, read_csv  # noqa: E402

CLI = os.environ.get("MT4PLC_C4CLI") or r"C:\Program Files\CODESYS-4\c4-cli.exe"
EXT = "\\\\?\\"


def run(cmd: list[str], timeout: int = 900) -> tuple[int, str]:
    t0 = time.monotonic()
    p = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout)
    text = p.stdout + p.stderr
    tail = "\n".join(text.strip().splitlines()[-8:])
    print(f"$ c4-cli {cmd[1]} {cmd[2]} ...  exit={p.returncode}  {time.monotonic() - t0:.1f}s\n{tail}\n")
    return p.returncode, text


def main(folder: str) -> int:
    root = ROOT / "tests" / "fixtures" / "reference" / folder
    config = load_config(root / "mt4plc.toml", PLATFORMS)
    target = config.targets[0]
    platform = config.platform
    project = platform.open_project(config.project_path, config.settings)
    csv_file = next(root.glob("*_passed.csv"))
    plan = TestPlan(read_csv(csv_file.read_text(encoding="utf-8")))
    rendered = platform.renderer.render(plan, target, project)
    print(f"{folder}: {len(plan.rows)} rows, {len(plan.cases)} cases -> {rendered.manifest.test_fb}")

    work = Path(tempfile.mkdtemp(prefix="p3_", dir="C:\\"))  # short root: paths exceed MAX_PATH
    try:
        copy = project.working_copy(work / config.project_path.name)
        fbsdev = copy.root
        app = fbsdev / "Application.iecapp^"
        for name, text in rendered.files.items():
            path = Path(EXT + str(fbsdev / name))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="")
        suite = rendered.manifest.test_fb
        prg = f"PROGRAM PLC_PRG\nVAR\n\tts_{suite} : {suite};\nEND_VAR\n\ncoUnit.RUN();\nEND_PROGRAM\n"
        Path(EXT + str(app / "PLC_PRG.prg.st")).write_text(prg, encoding="utf-8", newline="")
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
    sys.exit(main(sys.argv[1]))
