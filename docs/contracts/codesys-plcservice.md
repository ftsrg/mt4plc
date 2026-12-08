# Contract: `mt4plc.platforms.codesys.plcservice` (copied, plan §3.3b, §9.0)

Restarts the virtual PLC (the CODESYS Control Win service) so that every PLC execution starts
from a clean runtime. Called before the baseline run of `check` and before the execution of `run`.

Source: the measurement campaign, `src/mutation/plcmutation_adapter.py`
(`get_codesys_service_status`, `restart_codesys_control_service`) at the pinned commit. Changes:
methods of `PlcService`; settings from `.env` (`MT4PLC_PLC_SERVICE`, `MT4PLC_PLC_SYSTRAY`), no
defaults; `print` -> `on_log`; the campaign's kill of every `CODESYS.exe` is not called. One
fix after the clean-room review: a stop/start command that cannot be started (`OSError`, e.g. the
binary is missing or not executable) is logged and treated as a failed command instead of
raising.

## Interface

- `PlcService(plc_service_name: str, plc_systray_bin: Path | None, on_log=<ignore>)` (dataclass).
- `.get_codesys_service_status() -> str`: runs `sc.exe query <name>`; returns the first of
  `RUNNING`, `STOPPED`, `STOP_PENDING`, `START_PENDING`, `PAUSED` found on the first output line
  containing `STATE`; `"UNKNOWN"` when there is none or the command cannot run (the exception is
  logged through `on_log`, not raised).
- `.restart_codesys_control_service(timeout=20.0, settle_delay=3.0) -> bool`:
  1. Unless the status is `STOPPED`: `sc.exe stop <name>`; if that cannot be started (`OSError`,
     logged), exits non-zero or its output contains `FAILED 5` (access denied), and the systray
     binary is set and exists, runs `<systray> stop` (an `OSError` there is logged and ignored);
     then polls the status every 0.5 s until `STOPPED` or until `timeout` seconds have passed.
  2. `sc.exe start <name>`; on failure as above, `<systray> start:` (the colon is part of the
     argument).
  3. Polls every 0.5 s until `RUNNING` or until `timeout` seconds have passed. Each of the two
     polling phases has its own `timeout`, so the whole call can take about `2 * timeout` (plus
     `settle_delay`).
  4. The result is decided **only by the final status** (one more status query after step 3):
     `RUNNING` -> sleep `settle_delay` seconds and return `True`; anything else (including
     `UNKNOWN`) -> return `False` at once, without the settle sleep. The exit codes and outcomes
     of the stop/start commands do not count. Quirk (kept, copy-first): when the commands fail or
     cannot run but the service is (still) `RUNNING`, the result is `True` although nothing was
     restarted; a stop that never reached `STOPPED` does not make the call fail either.
  Never raises for a failed restart, a command that cannot run, or a failing status query: the
  caller decides (the runner raises `ToolFailure` on `False`).
  Progress lines go to `on_log`.

Observed (phase 0, S3, non-elevated user): `sc.exe stop/start` exit 5 (`FAILED 5`, access
denied); the systray's `start:` exits 1 although the service starts, which is why success is
judged by polling only.

## Fixtures

No recorded output. Tests replace `subprocess.run` and `time` (status sequences such as
`STOPPED` -> `START_PENDING` -> `RUNNING`; `sc.exe` answering `FAILED 5`). A real restart is a
`pytest -m codesys` test under `tools/codesys_lock.py`.
