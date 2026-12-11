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

## Phase 4b changes

Author decisions of 2026-12-10 (`TODO.md`, Decided): review L3, and the gate scope (the module's
decisions are mutated, with the commands faked as in the tests above). They replace the parts of
steps 1 and 4 above that they contradict, including the quirk "a stop that never reached
`STOPPED` does not make the call fail either".

- **P-4b1 (the service must go through `STOPPED`).** When the status at the start is not
  `STOPPED`, the stop phase (step 1: `sc.exe stop`, the systray fallback, polling) must see the
  status `STOPPED` in one of its polls within `timeout`. If it does not,
  `restart_codesys_control_service` raises `mt4plc.errors.ToolFailure` (exit code 4) right after
  the stop phase: no start command runs and nothing is returned. This also holds when the status
  query fails (`UNKNOWN` every time) and when the service stays `START_PENDING` or `RUNNING`.
  Only the polls count: when no poll saw `STOPPED` but the one extra status query after the
  polling (the "Status after stop attempt" value) returns `STOPPED`, the call still raises, and
  the message then reads `(status STOPPED)`.
  The "Status after stop attempt" progress line is still logged before the raise. When the status
  at the start is already `STOPPED`, there is no stop phase and nothing changes (steps 2-4 as
  above, `True`/`False` from the final status).
- **P-4b2 (the message).** The `ToolFailure` text is exactly
  `the virtual PLC service '<name>' did not stop (status <S>), so it cannot be restarted`, where
  `<S>` is the status from one more query after the polling (the value logged as "Status after
  stop attempt"). When `sc.exe stop` failed (could not be started, exited non-zero, or its output
  contains `FAILED 5`) **and** no systray binary is usable (`plc_systray_bin` is `None` or the
  file does not exist), the text continues with
  `; sc.exe could not stop it, and a user without administrator rights needs MT4PLC_PLC_SYSTRAY
  (the path of CODESYSControlSysTray.exe) to restart it` (one line, one space where this
  description breaks it). In every other case there is no such suffix: sc succeeded but the
  service did not stop in time, or the systray binary was usable. "Usable" is only "set and the
  file exists" (P-4b3): when the binary exists but running it fails (`OSError`, logged as the
  warning `could not run <path>: <error>`), it still counts as usable and there is no suffix.
- **P-4b3 (unchanged parts, stated for the mutation tests).** The systray binary counts as
  usable exactly when it is set and `exists()`; the same test decides the stop fallback, the
  start fallback and P-4b2. The result of a restart that passed the stop phase is still decided
  by the final status only (step 4), and a failed start still returns `False` (the backend turns
  it into `ToolFailure("the virtual PLC service <name> did not start")`).

Mutation scope (phase 4b): `plcservice.py` is no longer in `[tool.mutmut] do_not_mutate`. The
tests fake `subprocess.run` and `time` (as above), so they run in WSL; no real `sc.exe` is needed.

Clean-room cases superseded by P-4b1 (realigned by the clean-room tester in phase 4b, commit
75894a2; the strict `xfail` list in `tests/unit/platforms/codesys/conftest.py` is gone with that
file):
`TestRestart::test_a_service_in_another_state_gets_a_stop_first[START_PENDING]`,
`TestFailedRestart::test_a_stop_that_never_completes_gives_false_after_the_timeouts`,
`TestFailedRestart::test_the_final_status_alone_decides_even_if_the_stop_was_denied`,
`TestCommandsThatCannotRun::test_quirk_the_result_is_true_when_the_service_is_still_running`,
`TestFinalStatus::test_a_failing_status_query_gives_false_without_raising`,
`TestFinalStatus::test_the_commands_still_run_when_the_status_is_unknown`,
`TestFinalStatus::test_each_polling_phase_has_its_own_timeout`.
