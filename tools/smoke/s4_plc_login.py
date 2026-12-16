"""S4: smallest Script Engine step that proves a login to the virtual PLC with the configured credentials.

Copies an existing CODESYS 3.5 project (single .project file) to scratch, opens it headless, points its
device at gateway/address, sets the specific credentials and connects the online DEVICE (no application
download, no application login). Credentials are passed to the child via environment variables and are
never printed. The project is closed without saving.
"""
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
exe = os.environ.get("MT4PLC_CODESYS35") or r"C:\Program Files\CODESYS 3.5.21.50\CODESYS\Common\CODESYS.exe"
assert os.environ.get("MT4PLC_CODESYS_USER") and os.environ.get("MT4PLC_CODESYS_PASSWORD"), "credentials missing in .env"
profile = next((Path(exe).resolve().parent.parent / "Profiles").glob("*.profile.xml")).stem.removesuffix(".profile")
SRC_PROJECT = Path(os.environ.get("S4_PROJECT") or Path.home() / "Egyetem" / "2026-27-1"
                   / "dipterv-meresek" / "codesys35-ws" / "LLM_CodeGen-TestGen" / "LLM_CodeGen-TestGen.project")
GATEWAY = os.environ.get("S4_GATEWAY", "Gateway-1")
ADDRESS = os.environ.get("S4_ADDRESS", "0001")
work = Path(tempfile.mkdtemp(prefix="s4_", dir="C:\\"))
proj = work / "p.project"
shutil.copyfile(SRC_PROJECT, proj)
report = work / "report.txt"
marker = work / "done.marker"

SCRIPT = r'''# -*- coding: utf-8 -*-
import os, traceback
report = open(%(report)r, "w")
def w(s):
    report.write(str(s) + "\n"); report.flush()
code = 0
try:
    project = projects.primary
    w("primary project via --project: %%s" %% (project is not None))
    if project is None:
        project = projects.open(%(proj)r, None, True)
    w("project opened: %%s" %% (project is not None))
    devices = project.find("Device", True)
    w("devices found by name 'Device': %%s" %% [d.get_name() for d in devices])
    if not devices:
        devices = [c for c in project.get_children(True) if getattr(c, "is_device", False)]
        w("devices by is_device (recursive): %%s" %% [d.get_name() for d in devices])
    gws = list(online.gateways)
    w("gateways: %%s" %% [g.name for g in gws])
    gw = [g for g in gws if g.name == %(gw)r]
    if not gw:
        raise RuntimeError("gateway not found: " + %(gw)r)
    gid = getattr(gw[0], "guid", None)
    w("gateway guid usable: %%s" %% bool(gid and str(gid) != "00000000-0000-0000-0000-000000000000"))
    devices[0].set_gateway_and_address(gid, %(addr)r)
    od = online.create_online_device(devices[0])
    online.set_specific_credentials(od.device, os.environ["MT4PLC_CODESYS_USER"], (os.environ["MT4PLC_CODESYS_PASSWORD"] if not os.environ.get("S4_WRONG_PASSWORD") else "definitely-wrong-pw"))
    od.connect()
    w("connected: %%s" %% od.connected)
    w("current_logged_on_username: %%s" %% od.current_logged_on_username)
    od.disconnect()
except Exception:
    code = 1
    w("EXCEPTION:\n" + traceback.format_exc())
finally:
    try:
        projects.primary.close()
    except Exception:
        pass
    report.close()
    with open(%(marker)r, "w") as m:
        m.write(str(code))
system.exit(code)
'''
script = work / "s4.py"
script.write_text(SCRIPT % dict(report=str(report), proj=str(proj), gw=GATEWAY, addr=ADDRESS, marker=str(marker)), encoding="utf-8")
cmd = [exe, "--profile", profile, f"--project={proj}", f"--runscript={script}", "--noUI"]
line = subprocess.list2cmdline(cmd).replace(subprocess.list2cmdline(["--profile", profile]), f'--profile="{profile}"')
print("COMMAND:", line.replace(str(work), "<work>"))
t0 = time.monotonic()
print("START:", datetime.datetime.now().isoformat(timespec="seconds"))
p = subprocess.Popen(line, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, shell=True)
killed = False
while p.poll() is None:
    if time.monotonic() - t0 > 600:
        p.kill()
        killed = True
        print("TIMEOUT after 600s: killed the process we started")
        break
    time.sleep(0.5)
so, se = p.communicate()
print(f"DURATION: {time.monotonic() - t0:.1f}s returncode={p.returncode} killed={killed} marker={marker.read_text() if marker.exists() else None}")
print("REPORT:\n" + (report.read_text(errors="replace") if report.exists() else "<none>"))
print("STDOUT:", so[-1500:])
print("STDERR:", se[-1500:])
print("WORKDIR:", work)
