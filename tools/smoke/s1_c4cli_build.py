"""S1: build R1 with c4-cli exactly as the old repo's Codesys4Cli.compile does (on a copy)."""
import datetime
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
cli = os.environ.get("MT4PLC_C4CLI") or r"C:\Program Files\CODESYS-4\c4-cli.exe"
src = Path(os.environ.get("S1_SOURCE")
           or Path.home() / "c4-ws" / "G4LTL_Example_IndustrialAutomation_Example4_simple")
work = Path(tempfile.mkdtemp(prefix="s1_", dir="C:\\"))  # short root: project paths exceed MAX_PATH
proj = work / "R1"
EXT = "\\\\?\\"
shutil.copytree(EXT + str(src / (src.name + ".fbsdev")), EXT + str(proj / (src.name + ".fbsdev")))
if os.environ.get("S1_CLEAN") == "1":  # drop cached compile state, as fixtures will (no .compileinfo/.bootinfo*)
    for d in (".compileContexts", ".intermediate", ".bootapp"):
        shutil.rmtree(EXT + str(proj / (src.name + ".fbsdev") / "Application.iecapp^" / d), ignore_errors=True)
app = proj / (src.name + ".fbsdev") / "Application.iecapp^"
out = work / "out"
out.mkdir()


def run(cmd, timeout=600):
    t0 = time.monotonic()
    start = datetime.datetime.now().isoformat(timespec="seconds")
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    d = time.monotonic() - t0
    print(f"COMMAND: {subprocess.list2cmdline(cmd)}\nSTART: {start}\nDURATION: {d:.2f}s\nEXIT: {p.returncode}")
    print("STDOUT:\n" + p.stdout + "\nSTDERR:\n" + p.stderr)


run([cli, "version", "--verbose"])
run([cli, "bootapp", "compile", str(app), str(out)])
print("OUTPUT FILES:", sorted(x.name for x in out.rglob("*")))
print("WORKDIR:", work)
