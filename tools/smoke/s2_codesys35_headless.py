"""S2: CODESYS 3.5 headless Script Engine run, same command-line form as the old repo's _run_script.

Variant A: no --project (script creates a project and writes a file).
Variant B: --project=<that project> (the old repo always passes --project).
Records whether the process exits by itself after system.exit(), or only after a kill
(old repo waits for a marker file and kills the process it started).
"""
import datetime
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
exe = os.environ.get("MT4PLC_CODESYS35") or r"C:\Program Files\CODESYS 3.5.21.50\CODESYS\Common\CODESYS.exe"
profiles = list((Path(exe).resolve().parent.parent / "Profiles").glob("*.profile.xml"))
assert len(profiles) == 1, profiles
profile = profiles[0].stem.removesuffix(".profile")
work = Path(tempfile.mkdtemp(prefix="s2_", dir="C:\\"))
TIMEOUT = 600

SCRIPT = '''# -*- coding: utf-8 -*-
import os
out = {out!r}
with open(out, "w") as f:
    f.write("hello from script engine\\n")
{extra}
with open({marker!r}, "w") as m:
    m.write("0")
system.exit(0)
'''


def run(name, project, extra=""):
    out = work / f"{name}_out.txt"
    marker = work / f"{name}.marker"
    script = work / f"{name}.py"
    script.write_text(SCRIPT.format(out=str(out), marker=str(marker), extra=extra), encoding="utf-8")
    cmd = [exe, "--profile", profile]
    if project:
        cmd.append(f"--project={project}")
    cmd += [f"--runscript={script}", "--noUI"]
    # same form as old repo: list2cmdline with --profile="<name>", shell=True
    line = subprocess.list2cmdline(cmd).replace(
        subprocess.list2cmdline(["--profile", profile]), f'--profile="{profile}"')
    start = datetime.datetime.now().isoformat(timespec="seconds")
    t0 = time.monotonic()
    p = subprocess.Popen(line, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, shell=True)
    t_marker = t_exit = None
    killed = False
    while True:
        if t_marker is None and marker.is_file():
            t_marker = time.monotonic() - t0
        if p.poll() is not None:
            t_exit = time.monotonic() - t0
            break
        if t_marker is not None and time.monotonic() - t0 > t_marker + 30:
            p.kill()  # only the process we started
            killed = True
            t_exit = time.monotonic() - t0
            break
        if time.monotonic() - t0 > TIMEOUT:
            p.kill()
            killed = True
            print("TIMEOUT: killed process we started")
            break
        time.sleep(0.25)
    so, se = p.communicate()
    print(f"--- {name} ---\nCOMMAND: {line}\nSTART: {start}")
    print(f"marker after: {t_marker}\nprocess end: {t_exit}  (killed by us: {killed})\nreturncode: {p.returncode}")
    print("output file exists:", out.is_file(), out.read_text() if out.is_file() else "")
    print("STDOUT:\n" + so + "\nSTDERR:\n" + se)


proj = work / "p.project"
run("A", None, extra=f"p = projects.create({str(proj)!r}, True)\np.save()\np.close()\n")
if proj.is_file():
    run("B", str(proj))
print("WORKDIR:", work)
sys.stdout.flush()
