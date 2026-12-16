"""The virtual PLC (CODESYS Control Win) must be running before every PLC execution (plan §3.3b).

Copied (plan §9.0, copy-first) from the measurement campaign, ``src/mutation/plcmutation_adapter.py``
(``PlcmutationAdapter.get_codesys_service_status`` and ``restart_codesys_control_service``) at the
commit pinned in ``docs/reference-pins.md``. Changes:

* the two methods are methods of :class:`PlcService`, whose settings (service name and systray
  binary) come from ``.env`` (``MT4PLC_PLC_SERVICE``, ``MT4PLC_PLC_SYSTRAY``) through the config
  layer; the campaign's hardcoded defaults (including its credential defaults) are not copied;
* ``print`` goes to an ``on_log`` callback (mt4plc reports progress as events, plan §3.8);
* approved change (TODO.md, Decided 2026-12-07): the campaign's ``_cleanup_headless_codesys``
  (``taskkill /F /IM CODESYS.exe``, which kills every CODESYS 3.5 process on the machine) is not
  called. mt4plc kills only the CODESYS process it started (``scriptengine``).

Observed here (phase 0, S3): ``sc.exe stop/start`` is denied for a non-elevated user (rc 5), and
the systray's ``start:`` returns rc 1 although the service starts; success is judged by polling
the service state, as below.

Fix (phase 4 clean-room finding): a stop/start command that cannot be started at all (``OSError``,
e.g. ``sc.exe`` or the systray binary missing) counts as a failed command instead of raising, so
``restart_codesys_control_service`` falls back to the systray and returns ``False`` when the
service does not run.

Change (phase 4b, author decision 2026-12-10 on review L3): the service must go through
``STOPPED``. When the stop phase never sees ``STOPPED``, ``restart_codesys_control_service`` raises
:class:`~mt4plc.errors.ToolFailure` instead of starting (and returning ``True`` for a service that
was never stopped). When ``sc.exe stop`` failed and no systray binary is usable, the message says
that a user without administrator rights needs ``MT4PLC_PLC_SYSTRAY``. The two systray checks use
one helper (``_systray_usable``).

Fix (phase 4b code review): the status read once more after the polling ("Status after stop
attempt") counts too. A service that reached ``STOPPED`` just after the last poll was refused with
"did not stop (status STOPPED)".

Change (phase 4b round 3b, provisional, TODO.md): the wait for ``STOPPED`` has its own bound,
:data:`STOP_TIMEOUT_SECONDS`, instead of ``timeout``. On a loaded machine the service took about a
minute to stop, after the 20 s ``timeout`` had already given up; since the stop must now reach
``STOPPED``, that slow stop was fatal. The wait for ``RUNNING`` still uses ``timeout``. The
message names the seconds waited.
"""

from __future__ import annotations

import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from mt4plc.errors import ToolFailure
from mt4plc.platforms.codesys.tools import PLC_SYSTRAY as PLC_SYSTRAY_VARIABLE

# mt4plc (phase 4b round 3b, provisional): how long the stop phase waits for STOPPED, in seconds.
# The start phase keeps ``timeout``. 120 s is 1.5 times the slowest stop seen (about 60-80 s on a
# machine short of memory); a normal stop ends the wait as soon as STOPPED is seen.
STOP_TIMEOUT_SECONDS = 120


def _ignore(message: str) -> None:
    del message


@dataclass
class PlcService:
    plc_service_name: str
    plc_systray_bin: Path | None
    on_log: Callable[[str], None] = field(default=_ignore)

    def get_codesys_service_status(self) -> str:
        """
        Returns the current state of the CODESYS Control Win V3 service ('RUNNING', 'STOPPED', etc.).
        """
        try:
            res = subprocess.run(
                ["sc.exe", "query", self.plc_service_name],
                capture_output=True,
                text=True,
                errors="replace",
            )
            for line in res.stdout.splitlines():
                if "STATE" in line:
                    for state in ["RUNNING", "STOPPED", "STOP_PENDING", "START_PENDING", "PAUSED"]:
                        if state in line:
                            return state
        except Exception as ex:
            self.on_log(f"   [Virtual PLC] Warning querying service state: {ex}")
        return "UNKNOWN"

    def _command(self, args: list[str]) -> subprocess.CompletedProcess[str] | None:
        """Run one stop/start command; ``None`` when it cannot be started."""
        try:
            return subprocess.run(
                args, capture_output=True, text=True, errors="replace", check=False
            )
        except OSError as ex:
            self.on_log(f"   [Virtual PLC] Warning: could not run {args[0]}: {ex}")
            return None

    def _systray_usable(self) -> bool:
        """Whether the systray binary is configured and exists (the non-admin path)."""
        return bool(self.plc_systray_bin and self.plc_systray_bin.exists())

    def _not_stopped_message(self, status: str, sc_failed: bool) -> str:
        """Why the restart stopped: the service never reached STOPPED (phase 4b)."""
        message = (
            f"the virtual PLC service '{self.plc_service_name}' did not stop within "
            f"{STOP_TIMEOUT_SECONDS} s (status {status}), so it cannot be restarted"
        )
        if sc_failed and not self._systray_usable():
            message += (
                f"; sc.exe could not stop it, and a user without administrator rights needs "
                f"{PLC_SYSTRAY_VARIABLE} (the path of CODESYSControlSysTray.exe) to restart it"
            )
        return message

    def restart_codesys_control_service(
        self, timeout: float = 20.0, settle_delay: float = 3.0
    ) -> bool:
        """
        Restarts the CODESYS Control Win V3 - x64 virtual PLC service before test execution.
        Supports both elevated admin commands (sc.exe stop/start) and standard user sessions
        via CODESYSControlSysTray.exe fallback.
        """
        self.on_log(
            f"[Virtual PLC] Restarting service '{self.plc_service_name}' before execution..."
        )
        st = self.get_codesys_service_status()
        self.on_log(f"   [Virtual PLC] Initial service status: {st}")

        # If not stopped, initiate stop
        if st != "STOPPED":
            self.on_log("   [Virtual PLC] Stopping service...")
            res = self._command(["sc.exe", "stop", self.plc_service_name])
            # If access denied (error 5) or failed, fall back to CODESYSControlSysTray.exe
            sc_failed = (
                res is None or res.returncode != 0 or "FAILED 5" in (res.stdout + res.stderr)
            )
            if sc_failed:
                if self._systray_usable():
                    self._command([str(self.plc_systray_bin), "stop"])

            # Wait for STOPPED status
            # mt4plc (phase 4b round 3b): the stop has its own, longer wait (STOP_TIMEOUT_SECONDS).
            stopped = False
            start_t = time.time()
            while time.time() - start_t < STOP_TIMEOUT_SECONDS:
                if self.get_codesys_service_status() == "STOPPED":
                    stopped = True
                    break
                time.sleep(0.5)

            st = self.get_codesys_service_status()
            self.on_log(f"   [Virtual PLC] Status after stop attempt: {st}")
            # mt4plc (phase 4b code review): STOPPED in this last query counts as a stop too.
            stopped = stopped or st == "STOPPED"
            # mt4plc (phase 4b, review L3): a service that never went through STOPPED was not
            # restarted; going on would run against the old runtime as if it had been.
            if not stopped:
                raise ToolFailure(self._not_stopped_message(st, sc_failed))

        # Start service
        self.on_log("   [Virtual PLC] Starting service...")
        res = self._command(["sc.exe", "start", self.plc_service_name])
        if res is None or res.returncode != 0 or "FAILED 5" in (res.stdout + res.stderr):
            if self._systray_usable():
                self._command([str(self.plc_systray_bin), "start:"])

        # Wait for RUNNING status
        start_t = time.time()
        while time.time() - start_t < timeout:
            if self.get_codesys_service_status() == "RUNNING":
                break
            time.sleep(0.5)

        final_st = self.get_codesys_service_status()
        self.on_log(f"   [Virtual PLC] Status after start attempt: {final_st}")

        if final_st == "RUNNING":
            self.on_log(
                f"   [Virtual PLC] Service '{self.plc_service_name}' is running. Settling for {settle_delay}s..."
            )
            time.sleep(settle_delay)
            return True
        else:
            self.on_log(
                f"   [!] [Virtual PLC] Warning: Service '{self.plc_service_name}' status is {final_st} (expected RUNNING)."
            )
            return False
