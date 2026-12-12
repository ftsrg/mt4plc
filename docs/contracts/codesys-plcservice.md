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
     then polls the status every 0.5 s until `STOPPED` or until `timeout` seconds have passed
     (how a polling phase sleeps: "Polling" below).
     (Superseded by P-4b5: the stop phase waits `STOP_TIMEOUT_SECONDS` (120) seconds, not
     `timeout`.)
  2. `sc.exe start <name>`; on failure as above, `<systray> start:` (the colon is part of the
     argument).
  3. Polls every 0.5 s until `RUNNING` or until `timeout` seconds have passed ("Polling" below).
     Each of the two
     polling phases has its own `timeout`, so the whole call can take about `2 * timeout` (plus
     `settle_delay`).
     (Superseded by P-4b5: only the start phase uses `timeout`; the stop phase uses
     `STOP_TIMEOUT_SECONDS`, so the whole call can take about `STOP_TIMEOUT_SECONDS + timeout`.)
  4. The result is decided **only by the final status** (one more status query after step 3):
     `RUNNING` -> sleep `settle_delay` seconds and return `True`; anything else (including
     `UNKNOWN`) -> return `False` at once, without the settle sleep. The exit codes and outcomes
     of the stop/start commands do not count. Quirk (kept, copy-first): when the commands fail or
     cannot run but the service is (still) `RUNNING`, the result is `True` although nothing was
     restarted; a stop that never reached `STOPPED` does not make the call fail either.
  Never raises for a failed restart, a command that cannot run, or a failing status query: the
  caller decides (the runner raises `ToolFailure` on `False`).
  Progress lines go to `on_log`.

**Polling** (checkpoint 6: the behaviour as the code has it). There is **no sleep before the
first poll**: a polling phase notes the time and queries the status at once, right after the
stop (or start) command and its systray fallback. While the phase's bound has not passed, it
queries the status; a query that gives the wanted status (`STOPPED`, `RUNNING`) ends the phase
at once, without a sleep; any other answer is followed by one `time.sleep(0.5)`, then the bound
is checked again. The bound is checked before each poll, so the first poll always happens (for
any bound above 0). The one extra status query after the stop polling ("Status after stop
attempt") and the final status query after the start polling follow the phase with no sleep in
between. The only other sleep is the settle sleep of step 4. So with a clock that advances only
when the code sleeps, a phase whose first poll already sees the wanted status takes 0 s and no
sleep, and a phase that never sees it makes `2 * bound` polls and `2 * bound` sleeps (bound a
multiple of 0.5).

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
  status `STOPPED` in one of its polls within `timeout` (superseded by P-4b5: within
  `STOP_TIMEOUT_SECONDS` seconds). If it does not,
  `restart_codesys_control_service` raises `mt4plc.errors.ToolFailure` (exit code 4) right after
  the stop phase: no start command runs and nothing is returned. This also holds when the status
  query fails (`UNKNOWN` every time) and when the service stays `START_PENDING` or `RUNNING`.
  (Superseded by P-4b4: a `STOPPED` from the one extra status query after the polling counts
  too.)
  The "Status after stop attempt" progress line is still logged before the raise. When the status
  at the start is already `STOPPED`, there is no stop phase and nothing changes (steps 2-4 as
  above, `True`/`False` from the final status).
- **P-4b2 (the message).** The `ToolFailure` text is exactly
  `the virtual PLC service '<name>' did not stop (status <S>), so it cannot be restarted`, where
  `<S>` is the status from one more query after the polling (the value logged as "Status after
  stop attempt"). (Superseded by P-4b5: the text now also names the seconds waited,
  `did not stop within <n> s (status <S>)`; the rest of this clause, the suffix included, is
  unchanged.) When `sc.exe stop` failed (could not be started, exited non-zero, or its output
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

## Code review fix (phase 4b, round 3)

A bug fix beyond plan §9.0 (phase 4b report, change 22).

- **P-4b4 (the status after the polling counts too).** The stop phase passes when one of its
  polls saw `STOPPED` **or** the one extra status query after the polling (the value logged as
  `Status after stop attempt: <S>`) returns `STOPPED`. In the second case no `ToolFailure` is
  raised: the call goes on to the start, exactly as after a poll that saw `STOPPED` (steps 2-4,
  `True`/`False` from the final status). This replaces the earlier wording of P-4b1, under which
  that case raised with `(status STOPPED)`. The `ToolFailure` of P-4b1 and P-4b2 is raised only
  when neither the polls nor that query saw `STOPPED`, so its `<S>` is never `STOPPED`. Example:
  the service is `STOP_PENDING` at every poll within `timeout` and `STOPPED` at the next query:
  the start command runs. (P-4b5: read `STOP_TIMEOUT_SECONDS` for `timeout` here.)

## Stop wait (phase 4b, round 3b, provisional)

A change beyond plan §9.0 (phase 4b report, change 23). Provisional: the value awaits the
author (`TODO.md`, Phase 4b).

- **P-4b5 (the stop phase has its own wait).** The module `mt4plc.platforms.codesys.plcservice`
  has a constant `STOP_TIMEOUT_SECONDS = 120` (an `int`, seconds). The stop phase (step 1, only
  when the status at the start is not `STOPPED`) polls while **less than**
  `STOP_TIMEOUT_SECONDS` seconds have passed since it began, instead of `timeout`. The constant
  is read when the call runs, so a test may patch the module attribute. The `timeout` argument
  (default `20.0`, P-V4) now bounds **only** the start phase's wait for `RUNNING`; it has no
  effect on the stop phase, neither shorter nor longer. Everything else is unchanged: the 0.5 s
  poll step, the one extra status query after the polling and P-4b4 (`STOPPED` there counts),
  the `ToolFailure` of P-4b1, the progress lines (P-V2), the start phase and the result.
  The `ToolFailure` text is exactly
  `the virtual PLC service '<name>' did not stop within <n> s (status <S>), so it cannot be restarted`,
  where `<n>` is `STOP_TIMEOUT_SECONDS` as Python prints it (`120`), followed by the P-4b2 suffix
  under the P-4b2 conditions. With a clock that advances only when the code sleeps (0.5 s steps):
  - a service that never stops raises after exactly 120.0 s of the stop phase, 240 sleeps of
    0.5 s, whatever `timeout` is (also with `timeout=1.0` and with `timeout=500.0`); no start
    command runs and `settle_delay` is never slept;
  - a stop that completes 60 s or 119.5 s after the stop command passes the stop phase, and so
    does one at exactly 120.0 s (seen by the extra query, P-4b4); one at 120.5 s raises with
    `(status STOP_PENDING)`;
  - with the default arguments, a service that takes 60 s to stop and then starts at once gives
    `True` (the case seen on the machine, phase 4b round 3 re-check).

## Mutation triage clauses (phase 4b)

Written by the triager from the phase 4b mutation run (the first run with `plcservice.py`
mutated); each was checked against the copied code. The tests fake `subprocess.run` and `time`
as above; no real `sc.exe` is needed.

- **P-V1 (how the commands are run).** Every command (the status query `sc.exe query <name>`,
  `sc.exe stop|start <name>`, `<systray> stop|start:`) is run with `subprocess.run` as an
  argument list, with stdout and stderr **captured** (`capture_output=True`) and read **as text**
  (`text=True`) with **undecodable bytes replaced** (`errors="replace"`). The stop/start commands
  run with `check` **falsy**: the code passes `check=False`, but `subprocess.run`'s default is
  also false and it tests `check` only for truth, so dropping the argument or passing
  `check=None` changes nothing (equivalent mutants, below). Only "falsy" is pinned: a fake may
  require that `check` is absent or false (a non-zero exit never raises `CalledProcessError`),
  not that `check=False` is passed. The status query passes no `check`. Observable with a fake
  `subprocess.run` that behaves as the real one: it returns `stdout=None` and `stderr=None`
  unless the output is captured, and decodes the output bytes with the `errors` handler it is
  given (an unknown handler name raises `LookupError` once a byte cannot be decoded; no handler
  means `strict`, which raises `UnicodeDecodeError`). Then:
  - a status query whose output holds a byte that cannot be decoded (for example `b"\xff"` in
    the `SERVICE_NAME` line) still gives the state on its `STATE` line (`RUNNING`, ...), not
    `UNKNOWN`. The module names no encoding (the real `subprocess.run` with `text=True` uses the
    locale's preferred encoding); the test stand-in for `subprocess.run` decodes as UTF-8, in
    which `\xff` is never valid, so it exercises the `errors` handler on any machine;
  - a stop or start command whose output holds such a byte does not raise: the restart goes
    on as for any other output of that command (for example `sc.exe stop` exiting 0 with such a
    byte in its output, and the service stopping, gives `True`);
  - with output that is not captured, the status would be `UNKNOWN`, and a stop/start command
    that exits 0 would raise `TypeError` (its output is searched for `FAILED 5`); neither
    happens.
- **P-V2 (the progress lines).** `on_log` receives exactly these lines (three leading spaces
  where shown), in this order, with `<name>` the service name, `<S>` a status as returned by
  `get_codesys_service_status`:
  1. `[Virtual PLC] Restarting service '<name>' before execution...`
  2. `   [Virtual PLC] Initial service status: <S>`
  3. only when that status is not `STOPPED`: `   [Virtual PLC] Stopping service...`, then,
     after the stop phase's polling, `   [Virtual PLC] Status after stop attempt: <S>`
  4. `   [Virtual PLC] Starting service...`
  5. `   [Virtual PLC] Status after start attempt: <S>`
  6. on `RUNNING`: `   [Virtual PLC] Service '<name>' is running. Settling for <d>s...`
     (`<d>` is `settle_delay` as Python prints it, `3.0` by default); otherwise
     `   [!] [Virtual PLC] Warning: Service '<name>' status is <S> (expected RUNNING).`

  A command that cannot be started (`OSError`) adds, where it runs,
  `   [Virtual PLC] Warning: could not run <program>: <error>`, where `<program>` is the
  command's first argument: `sc.exe` for the service commands, the systray path as given
  (`str(plc_systray_bin)`) for the systray, never the verb (`stop`, `start:`); `<error>` is
  `str()` of the exception. A status query that raises adds
  `   [Virtual PLC] Warning querying service state: <error>`, **once per failing query** (as the
  code has it, checkpoint 6): the initial query, every poll of both polling phases, the extra
  query after the stop polling and the final query each log their own warning when they fail,
  right before the line that reports that query's status, if any (the warnings of the polls come
  between line 3's `Stopping service...` or line 4 and the next listed line). So a status query
  that always fails makes the number of lines depend on the bounds: with a clock that advances
  only when the code sleeps and `STOP_TIMEOUT_SECONDS` 120, the initial query and 240 stop polls
  and the extra query log 242 warnings, and then the P-4b1 `ToolFailure` is raised (status
  `UNKNOWN`).
- **P-V3 (the polling boundary).** (Superseded in part by P-4b4 and P-4b5: the stop phase's bound
  is `STOP_TIMEOUT_SECONDS`, not `timeout`, and a stop seen by the extra query passes, so the first
  example below no longer raises; the start-phase example stands.)
  Each polling phase polls only while **less than** `timeout`
  seconds have passed since the phase began (`time.time() - start < timeout`; the stop phase
  begins after the stop command and its systray fallback, the start phase after the start
  command and its fallback). With a clock that advances only when the code sleeps:
  - a service whose stop completes exactly `timeout` seconds after the stop command (e.g.
    `timeout=5.0`, stop after 5.0 s) is **not** seen by a poll: the call raises the P-4b2
    `ToolFailure`, with `(status STOPPED)` from the extra query; a stop that completes 0.5 s
    earlier passes the stop phase;
  - a start that never reaches `RUNNING`, with `timeout` a multiple of 0.5, sleeps exactly
    `2 * timeout` times 0.5 s in the start phase (10 times for `timeout=5.0`), and the final
    status query comes exactly `timeout` seconds after the start phase began: a service that
    reaches `RUNNING` 0.25 s after that gives `False`. (For a service that is `STOPPED` at the
    start there is no stop phase, so every sleep before the result is the start phase's.)
- **P-V4 (the default timeout).** (Superseded in part by P-4b5: `timeout`, default `20.0`, now
  bounds only the start phase; a service that never stops raises after `STOP_TIMEOUT_SECONDS`
  (120) s, 240 sleeps; see P-4b5 for the stop boundary. The default values stand.)
  Without arguments, `timeout` is `20.0` seconds per phase
  (and `settle_delay` 3.0 s, already pinned): a service that never stops raises the P-4b2
  `ToolFailure` after exactly 20.0 s of (fake) time, 40 sleeps of 0.5 s; one that stops after
  19.5 s passes the stop phase, one that stops after exactly 20.0 s does not (P-V3).

Equivalent mutants of the phase 4b run (no pragma: the module is copied; survivors left on
purpose, listed in the phase 4b report): `stopped = None` for `stopped = False` (only tested
with `not`, set to `True` before it is read otherwise); `check=None` and the dropped `check=False`
of `_command` (`subprocess.run`'s default is `check=False`, and it tests `check` only for truth);
`"SC.EXE"` for `"sc.exe"` in the three service commands (Windows looks up a program name without
regard to case, and `sc.exe` exists only on Windows).

## Mutation triage clauses (phase 4b, round 2)

Written by the triager from the round 2 mutation run (after P-4b4 and P-4b5); checked against the
copied code at 1094d96.

- **P-V5 (a poll that saw `STOPPED` counts, whatever the extra query says).** P-4b4 lets the
  extra query after the polling pass the stop phase; the reverse also holds: once one of the
  stop phase's polls has returned `STOPPED`, the stop phase has passed, even when the one extra
  status query right after it returns something else (`RUNNING` or `START_PENDING`, because
  the service came back up at once, or `UNKNOWN`, because that query failed). No `ToolFailure`
  is raised; the progress line is `Status after stop attempt: <that status>`, then the start
  command runs and the result comes from the final status (steps 2-4). Needs a fake whose
  status answers follow the queries rather than the clock (the poll that sees `STOPPED` ends the
  polling without a sleep, so a clock-driven service cannot change before the extra query).
  Example: the answers `RUNNING` (initial), `STOPPED` (first poll), `RUNNING` (extra query),
  then `RUNNING` for every later query: `sc.exe stop`, then `sc.exe start`, and the call returns
  `True`.
- **P-V6 (the default `timeout`, start phase).** Restates P-V4 for the start phase, the only
  phase that `timeout` bounds since P-4b5: called without arguments, the wait for `RUNNING`
  lasts 20.0 s. For a service that is `STOPPED` at the start (no stop phase) and never reaches
  `RUNNING`, with a clock that advances only when the code sleeps: exactly 40 sleeps of 0.5 s,
  the final status query at 20.0 s, the result `False`, no settle sleep. A service that reaches
  `RUNNING` 20.25 s after the start command gives `False` as well (P-V3: the final query comes
  at 20.0 s); one that reaches it at 19.75 s gives `True`.
