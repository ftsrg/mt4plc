"""S3: restart the virtual PLC service the way the campaign does (sc.exe query, systray start:/stop).

Does not run taskkill (the campaign's _cleanup_headless_codesys would kill other sessions' CODESYS.exe).
"""
import os
import subprocess
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
SERVICE = os.environ.get("MT4PLC_PLC_SERVICE") or "CODESYS Control Win V3 - x64"
SYSTRAY = os.environ.get("MT4PLC_PLC_SYSTRAY") or r"C:\Program Files\CODESYS 3.5.21.50\GatewayPLC\CODESYSControlSysTray.exe"
T0 = time.monotonic()


def log(msg):
    print(f"[{time.monotonic() - T0:7.2f}s] {msg}", flush=True)


def status():
    r = subprocess.run(["sc.exe", "query", SERVICE], capture_output=True, text=True, errors="replace")
    for line in r.stdout.splitlines():
        if "STATE" in line:
            for s in ("RUNNING", "STOPPED", "STOP_PENDING", "START_PENDING", "PAUSED"):
                if s in line:
                    return s
    return f"UNKNOWN(rc={r.returncode}: {r.stdout.strip()[:200]})"


def wait_for(target, timeout=60):
    t = time.monotonic()
    while time.monotonic() - t < timeout:
        if status() == target:
            return True
        time.sleep(0.5)
    return False


log(f"service={SERVICE!r} systray exists={Path(SYSTRAY).exists()} initial status={status()}")

# Record that plain sc.exe stop is denied from this session (it is a no-op if denied).
r = subprocess.run(["sc.exe", "stop", SERVICE], capture_output=True, text=True, errors="replace")
log(f"sc.exe stop rc={r.returncode} out={(r.stdout + r.stderr).strip()[:160]!r}")
if r.returncode == 0:
    wait_for("STOPPED")
if status() != "STOPPED":
    log("systray stop")
    r = subprocess.run([SYSTRAY, "stop"], capture_output=True, text=True, timeout=120)
    log(f"systray stop rc={r.returncode} out={(r.stdout + r.stderr).strip()[:160]!r}")
    log(f"STOPPED reached={wait_for('STOPPED')}; status={status()}")

r = subprocess.run(["sc.exe", "start", SERVICE], capture_output=True, text=True, errors="replace")
log(f"sc.exe start rc={r.returncode} out={(r.stdout + r.stderr).strip()[:160]!r}")
if status() != "RUNNING" and status() != "START_PENDING":
    log("systray start:")
    r = subprocess.run([SYSTRAY, "start:"], capture_output=True, text=True, timeout=120)
    log(f"systray start: rc={r.returncode} out={(r.stdout + r.stderr).strip()[:160]!r}")
ok = wait_for("RUNNING")
log(f"RUNNING reached={ok}; status={status()}")
time.sleep(3)
log(f"final status after 3s settle={status()}")
