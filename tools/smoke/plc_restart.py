"""Phase 4b: restart the virtual PLC with mt4plc's copied restart (contract P-4b1 to P-4b3).

Usage (always under the machine lock):
    python tools/codesys_lock.py run --label 'phase4b PLC restart' -- \
        uv run python tools/smoke/plc_restart.py

The service name and the systray path come from the environment and `.env`, through mt4plc's
config layer, as for `mt4plc check` on R6 (the `.env` lookup starts at the R6 fixture folder).
Prints every status line of the restart. Exit code 0 when the restart went through STOPPED and
the service runs again; 1 with the `ToolFailure` message (P-4b2) when it did not stop, or when it
did not start again.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from mt4plc.config.env import load_env  # noqa: E402
from mt4plc.errors import ToolFailure  # noqa: E402
from mt4plc.platforms.codesys.plcservice import PlcService  # noqa: E402
from mt4plc.platforms.codesys.tools import codesys_tools  # noqa: E402

R6 = ROOT / "tests" / "fixtures" / "reference" / "R6_handmade"


def main() -> int:
    tools = codesys_tools(load_env(R6, os.environ), os.environ)
    print(f"service: {tools.plc_service}; systray set: {tools.plc_systray is not None}", flush=True)
    service = PlcService(
        tools.plc_service, tools.plc_systray, on_log=lambda line: print(line, flush=True)
    )
    started = time.monotonic()
    try:
        ok = service.restart_codesys_control_service()
    except ToolFailure as failure:
        print(f"RESULT: FAILED (ToolFailure, {time.monotonic() - started:.1f} s): {failure}")
        return 1
    result = "OK" if ok else "FAILED (not running again)"
    print(f"RESULT: {result} ({time.monotonic() - started:.1f} s)")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
