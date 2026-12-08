# Phase 4: the CODESYS runner (`check` first)

Branch `phase-4-runner` (from `main` b962654). Plan §5 row 4, with §3.1, §3.3, §3.3a, §3.3b, §4,
§6.0 and §9.0. The tool-facing code is copied from the pinned old tool and campaign (§9.0); the
new glue (`runner`, `outcomes`, `tools`, `lock`, `backend`, `config/env`) has its own tests (§6.0).
The copied modules have contracts in `docs/contracts/` for the clean-room tester and no tests of
mine.

The acceptance batch (several projects) was **not** run: it is handed back to the orchestrator
(commands under "Acceptance batch"). Only single runs were made: R6 (`check`, one full `run`) and
R5 (`check`, one `run --mutant`).

## What was built

1. **`CodesysRunner`** (`platforms/codesys/runner.py`) replaces the phase 1 stub.
   - `check(project, target, *, baseline=True)`: per source state (memoized by the source hash),
     copy the project to a short work folder, `c4-cli library restore`, `c4-cli bootapp compile`,
     materialize and build the 3.5 project (object inventory). Then, with `baseline`, per target:
     the target's harness with no mutants, gate, materialize, restart the virtual PLC, run,
     evaluate. A failed baseline is `BaselineFailed` with the failing tests (exit 3). The check
     record carries the code generator version and the inventory.
   - `prepare(run)`: one harness for every target of the selection (one `MUT_RUNNER`, §3.3a),
     rendered tests written into the harness copy, then the **gate loop**: compile with c4-cli,
     map each diagnostic to its mutant (`outcomes.gate_errors`), drop those mutants as
     `compile_error`, regenerate, at most `GATE_ATTEMPTS = 5` times. A diagnostic that maps to no
     mutant is a `ToolFailure` (exit 4). Then materialize.
   - `execute(prepared)`: restart the virtual PLC (§3.3b), run the job, fail on a runtime fault
     (`RUNTIME ERROR` in the messages), evaluate the xUnit report per target and mutant, copy the
     logs and the report into the run's work folder.
   - The real tool steps are in `backend.py` (`ToolBackend`, a subprocess wrapper, not mutated:
     §6.3); the runner's decisions are tested with a fake backend.
   - Every CODESYS stage holds the machine lock (`lock.py`, the same lock file as
     `tools/codesys_lock.py`); a command started by `tools/codesys_lock.py run` sees
     `MT4PLC_CODESYS_LOCK_HELD` and does not take it again.
2. **`outcomes.py`** (new): xUnit verdicts per target and mutant (kill = a failing test of any
   evaluating suite; killing tests named `<TestFB>.<testcase>`), c4-cli diagnostics with the
   80-column wrapping undone, `gate_errors`, the code generator line, the inventory.
3. **`tools.py`** and **`config/env.py`** (new): tool paths and the PLC login from the environment
   and dotenv files (§3.1); secrets are redacted from logs, messages and session files, and reach
   the Script Engine job only through the CODESYS child process's environment.
4. **Copied modules** (below), with the approved changes: METHODs and PROPERTYs carried and mutated
   in the harness, the multi-target `MUT_RUNNER`, kill only the process tree mt4plc started,
   `\\?\` long paths and short work roots.
5. **Recorded fixtures** `tests/fixtures/codesys_outputs/` (scrubbed by `tools/scrub_recorded.py`,
   which keeps the line lengths), with `SOURCE.md`.

## Copied files (§9.0)

Old tool: `89cd9615bd03d8f68a01dd395bf5f2516e4be6e4`; campaign:
`1549d9883f1b672dcda50ec08de90fb1a4de16c1` (`docs/reference-pins.md`). Each module's docstring lists
its changes.

| mt4plc file | Source at the pin | Changes beyond imports / names / typing | Contract |
|---|---|---|---|
| `platforms/codesys/layout.py` | old `adapters/codesys4_project.py` | none | `codesys-layout.md` |
| `platforms/codesys/c4cli.py` | old `adapters/codesys4_cli.py` | mutant ids are mt4plc's (`m_` + 8 hex) | `codesys-c4cli.md` |
| `platforms/codesys/conversion.py` | old `adapters/codesys4_conversion.py` | none | `codesys-conversion.md` |
| `platforms/codesys/results.py` | old `adapters/result_parser.py` | local outcome enum; suites per target `fbTestSuiteReal_T<k>` / `fbTestSuiteMutant_<id>_T<k>` (multi-target); baseline per target, `check_baseline=False` | `codesys-results.md` |
| `platforms/codesys/plcservice.py` | campaign `src/mutation/plcmutation_adapter.py` (`get_codesys_service_status`, `restart_codesys_control_service`) | settings from the config layer, **no hardcoded defaults copied (credentials included)**; `print` -> `on_log`; the kill-every-CODESYS cleanup is not called (approved) | `codesys-plcservice.md` |
| `platforms/codesys/scriptengine.py` | old `adapters/script_builder.py` (3 builders) and `adapters/codesys_adapter.py` (`_run_script`, `validate_project_build`, `run_campaign_in_project`) | login through the child environment, redaction; kill only the started process tree (approved); `on_log`; no gateway/device defaults; inventory path; no baseline check inside | `codesys-scriptengine.md` |
| `platforms/codesys/templates/{materialize_project,validate_build,run_campaign}_script.py.tmpl` | old `adapters/templates/` | device by recursive `get_children` + `is_device`, `projects.open(path, None, True)` (phase 0 smoke notes); credentials from the environment; inventory written by the build job | `codesys-scriptengine.md` |
| `platforms/codesys/materializer.py` | old `adapters/codesys4_materializer.py` | `inventory_path` passed to the build validation | `codesys-materializer.md` |
| `platforms/codesys/harness.py` | old `adapters/codesys4_mutation.py` (harness part) and `core/manager.py` (`_schedule_native_runner`) | multi-target `MUT_RUNNER` (`write_runner`); METHODs/PROPERTYs carried and mutated (approved); helper copies `<helper>_HMut_<id>` | `codesys-harness.md` |

`harness.py` was committed once, as the copy with its approved changes (1eb7791; the helper
rename followed in 924cd3b); the other copies were committed as copied plus imports/typing, with
their listed changes in the same commit. A diff against the pin shows each change.

Not copied: the old XML / legacy `.project` flow (import/export, per-object update scripts and
their templates), `create_mutant_project` and the other dead parts of `codesys4_mutation`.

## Changes beyond §9.0, with reasons

1. **Multi-target `MUT_RUNNER`** (approved, §3.3a): one PLC run evaluates every target of a
   selection. Suites are numbered per target; a shared mutant has one copy per target.
2. **METHODs and PROPERTYs** (approved 2026-12-07): carried on the interface (`.meth` / `.prop`
   declarations), the wrapper (forwarding to `fbReal`) and the mutant copies; a mutant in a METHOD
   or PROPERTY file mutates that file of its copy. Checked by c4-cli on R6 (both targets, a METHOD
   and a PROPERTY mutant) and by the real `check` and `run` on R6 (`Test_OpenMethod` passes).
3. **Kill only the CODESYS process tree mt4plc started** (approved): `taskkill /T /PID` of the
   started process; the campaign's `taskkill /F /IM CODESYS.exe` is not used.
4. **Helper copies `<helper>_HMut_<id>`** (provisional, TODO): avoids two objects
   `<FB>_Mut_<id>` when a target FB is also another target's helper.
5. **Credentials** (plan §3.1): the Script Engine job reads the PLC login from its own
   environment; nothing is written to the script text or a file, and every message is redacted.
6. **The gate uses the new `outcomes.gate_errors`**, not the copied
   `c4cli.classify_mutant_build_errors`: the copied classifier starts a diagnostic only at a line
   containing `error`, `expected`, `not defined`, ...; type errors such as
   `Cannot convert type 'UDINT' to type 'TIME'` contain none, so on R4's recorded gate it mapped
   nothing (that is why the old tool gave up on R4's sibling pairs). The copied function is kept
   unchanged and unused (TODO).
7. **Long paths**: every CODESYS work folder is under `%LOCALAPPDATA%\mt4plc\w\<11 characters>`,
   and file operations on the project copies use the copied `to_extended_path` (`\\?\`).

Bug fixes in copied code after the clean-room review (section "Clean-room findings" below); each
is a fix beyond §9.0, listed in the module's docstring and contract:

8. **harness, FB helper declaration** (6bd5ffa): the copied pattern `(\b:\s*)H(\s*;)` needed a
   word character right before the colon, so `buff : delay;` (a space before `:`) kept the
   original FB and the helper's mutants were never exercised (always live). Now `(:\s*)H(\s*;)`.
   The old tool has the same bug (R3 verdicts change, below).
9. **LF line endings** (7656070, 69e8041): the harness files, the c4-cli log, the materializer
   manifest and the Script Engine job script were written in text mode, so CRLF on Windows
   (mt4plc writes no CR, phase 1 rule). Now `newline="\n"`.
10. **scriptengine, one-pass template substitution** (44536b1): placeholders were replaced one
    after the other, so a value containing a later placeholder name (a library id `__OBJECTS__`)
    was substituted again. Found by a Hypothesis test of the unit hook.
11. **scriptengine, output drained while waiting** (65a2b14): the copied loop waited for the
    marker file and read stdout/stderr only at the end (`communicate()`); a job writing more than
    the pipe buffer blocked until the 900 s timeout. Reader threads now drain both pipes. Also:
    `build_run_campaign_script` refuses an empty project path like the other two builders.
12. **layout** (72d6a91): a `TaskConfiguration.json` whose top level is `[]` or `null` raised
    `AttributeError`; now a `Codesys4ProjectError` like the two other JSON files.
13. **conversion** (faccde9): `VAR_IN_OUT` (two `_` parts) was not recognised as a VAR section,
    so a trailing `VAR_IN_OUT` section went into the implementation. No reference project is
    affected (R2/R4's `INTEGRATE` has a VAR section after it).
14. **plcservice** (1f5d1ac): a stop/start command that cannot be started (`OSError`) raised; it is
    now logged and treated as a failed command (the systray fallback still runs).
15. **materializer** (3f0ac7d): a manifest that is valid JSON but not an object raised
    `AttributeError`; it now means rebuild, like other damaged manifests.
16. **materializer, manifest not UTF-8** (1365a48, second clean-room review): bytes such as
    `ff fe 00 01` raised `UnicodeDecodeError` (a `ValueError` the copied `except (OSError,
    JSONDecodeError)` did not catch); now `except (OSError, ValueError)`, so it means rebuild.

## Interfaces changed

- `mt4plc.platforms.codesys.CodesysRunner` is now `runner.CodesysRunner(backend=None, *,
  environ=None, lock=None, clock=time.monotonic)`; the `Runner` protocol is unchanged.
- New: `mt4plc.config.env` (`load_env(start, environ) -> Env`, `redact`), used by the codesys
  platform only.
- `mt4plc check` on a CODESYS project without the tools configured now exits 2 (`ConfigError`
  naming the missing variable, e.g. `MT4PLC_C4CLI`) instead of 4 (not implemented).
- `tools/codesys_lock.py run` sets `MT4PLC_CODESYS_LOCK_HELD` for its command.
- New fixtures folder `tests/fixtures/codesys_outputs/` and `tools/scrub_recorded.py`.
- `pyproject.toml`: `[tool.mutmut] do_not_mutate` gains `platforms/codesys/backend.py` and
  `plcservice.py` (subprocess wrappers, plan §6.3 "not mutated"); copied modules are linted but not
  reformatted (so they diff against the pin).
- `docs/mutation-exclusions.md`: row 12 removed (its stub is gone; the mutant is killed now).

## CODESYS runs

All single runs, one at a time, under `tools/codesys_lock.py`. Dates are 2026-12-07/08.

| # | Project | What | Duration | Result |
|---|---|---|---|---|
| 1 | R6 copy (`C:\m4\exp1`) | `c4-cli library restore` | 21.6 s | exit 0 |
| 2 | R6 copy (`exp1`) | c4-cli compile, probe of GVL/ACTION/interface suffixes | 23.0 s | exit 1 (expected: probe objects rejected) |
| 3 | R6 copy (`exp2`) | c4-cli compile, second suffix probe | 20.9 s | exit 1 (expected) |
| 4 | R6 copy (`exp3`) | c4-cli compile, third probe | 20.8 s | exit 1, probe script bug (invalid) |
| 5 | R6 copy (`exp3`) | same, rerun | 20.9 s | exit 1, same bug (invalid) |
| 6 | R6 copy (`exp3`) | same, fixed | 22.3 s | exit 1 (valid probe result, recorded as `c4cli_r6_probe_errors.log`) |
| 7 | R6 copy (`exp3`) | same, output head captured | about 22 s | exit 1 |
| 8 | R6 harness copy (`C:\m4\h1`) | c4-cli compile of the generated two-target harness (METHOD + PROPERTY mutants) | 26.5 s | exit 0 (`c4cli_r6_harness_ok.log`) |
| 9 | R6 | `mt4plc check` (restore, compile, materialize, build, baseline per target) | 810.6 s (FB_Valve 530.3 s, FB_Pump 279.5 s) | exit 0: baseline passed, 26 objects |
| 10 | none | `mt4plc run --help` under the lock (the guard counts any `run`) | 0.6 s | exit 0 |
| 11 | R6 | `mt4plc run`, all 29 mutants | 454.2 s (prepare 305.9 s, execute 147.6 s) | exit 0: 22 dead, 6 live, 1 compile_error, equal to `expected.toml` |
| 12 | R5 | `mt4plc check` | 479.8 s | exit 0: baseline passed, 28 objects |
| 13 | R5 | `mt4plc run --mutant m_f8e678e9` (an excluded "hang" mutant) | 294.1 s (prepare 176.8 s, execute 116.6 s) | exit 4: runtime fault (PLC exception state) |
| 14 | R3 | `mt4plc check` after the FB-helper fix (8.) | 531.2 s | exit 0: baseline passed, 28 objects |
| 15 | R3 | `mt4plc run`, all 23 mutants | 398.1 s (prepare 239.8 s, execute 157.5 s) | exit 4: runtime fault |
| 16 | R3 | `mt4plc run`, 21 mutants (without `m_ed43670a`, `m_d37809b2`) | 491.8 s (prepare 327.3 s, execute 158.1 s) | exit 0: 14 dead, 7 live |
| 17 | R3 | `mt4plc run --mutant m_ed43670a` | 363.5 s (prepare 206.3 s, execute 154.0 s) | exit 4: runtime fault |
| 18 | R3 | `mt4plc run --mutant m_d37809b2` (first run with the drained output, 11.) | 413.8 s (prepare 222.2 s, execute 185.5 s) | exit 4: runtime fault |

**R6 baseline** (TODO item): `TS_Valve` 4/4 and `TS_Pump` 3/3 pass on the virtual PLC.

**R6 run** (row 11): the gate's first c4-cli compile found B9 (`m_ed131edd`, `Ramp + T#50MS` ->
`*`: three TIME/UDINT conversion errors in its copy's `Call.meth.st`), dropped it as
`compile_error`, and the second compile was clean. One PLC run evaluated both targets (38 suites,
139 test cases, 49 failures). Every mutant's status, evaluating suites and killing tests equal
R6's hand-worked `expected.toml` (the 8 shared `Fn_Clamp` mutants are evaluated by both suites).
Stage times: copy 10.1 s, gate 59.3 s (two c4-cli compiles), build 236.5 s (conversion,
materialize, 3.5 build), restart 8.8 s, PLC run and upload 138.7 s. The report, the gate log and
both baseline reports are recorded fixtures with tests (`test_recorded_r6_run.py`,
`test_outcomes.py`).

**R5 runtime fault** (row 13): the mutant did not hang; the application went into the exception
state (`OperatingState` 4129) within the job's 60 s and wrote no report. The run failed with
"the PLC stopped on a runtime fault (Value cannot be null.)": the message is the report upload's
error, because the job's per-second exception check did not fire (TODO). Recorded as
`codesys_messages_r5_runtime_fault.log`, with a runner test.

## Acceptance batch (run by the orchestrator)

Approved by the author in their own checkpoint 2 answers (`TODO.md` on `main`, Decided 2026-12-07).
The builder stopped before it and handed the commands back; the orchestrator ran them from this
worktree at ee0d396 on 2026-12-08, 02:52-04:06, one at a time under the lock (labels
`phase4 acceptance check|run <fixture>`, `phase4 acceptance R6 single target|mutant`). Before the
batch, the git-ignored sessions of the builder's single runs (R5, R6) were moved out of the fixture
folders (to `build/single-run-sessions/`), so every project started from `init`. Every step exited 0.

| Project | `check` (baseline) | `run` (all mutants) | Result | Against `expected.toml` |
|---|---|---|---|---|
| R1 Example4 | 466 s, ok, baseline passed | 546 s | 26 dead, 55 live | equal for all 81 mutants |
| R3 FT_AVG | 448 s, ok, baseline passed | 338 s | 10 dead, 13 live | equal for all 23 (incl. the 13 helper mutants in DELAY/INC1) |
| R4 GEN_SIN | 442 s, ok, baseline passed | 378 s | 16 dead, 9 live, 4 compile_error | equal for the 25 compared; the campaign's 4 `excluded` come out `compile_error` (below) |
| R6 handmade (2 targets) | 714 s, ok, both baselines passed | 426 s | 22 dead, 6 live, 1 compile_error | equal for all 29 (status; as in row 11) |
| R6 `--target FB_Valve` | | 397 s | 25 mutants: 17 dead, 7 live, 1 compile_error | as §3.3a says (below) |
| R6 `--mutant m_1eaae463` | | 287 s | dead, killed by `TS_Valve.Test_OpenMethod` | as expected (METHOD `Open`) |

`mutants generate` and `report` took about 1 s each. The comparison was made per mutant on
(POU, line, column, operator, original, replacement) against each fixture's `expected.toml`, with a
scratch script (`build/compare_acceptance.py`, not committed).

- **R4 compile errors are classified automatically** (done criterion). The campaign had the 4 AOR
  `*` mutants of GEN_SIN (lines 19, 33, 34, 38) as `excluded` after the old tool gave up on them; the
  new gate (`outcomes.gate_errors`) maps c4-cli's type errors to them, marks them `compile_error` and
  retries the build without them. The other 25 mutants match the campaign.
- **R6 single-target recheck** evaluates the 25 mutants that `FB_Valve` owns (its body, METHOD,
  PROPERTY and the shared helper `Fn_Clamp`); the 4 `FB_Pump` mutants are outside the selection and
  keep their run 1 verdict. Only `TS_Valve` runs. The one change against run 1 is `m_0a43bd53`
  (`Fn_Clamp` line 8, `OR` -> `AND`): `TS_Pump.Test_LowDemand` killed it in run 1, `TS_Valve` alone
  does not, so it is `live` in run 2. **Its derived status is now `live`**, because §3.3a takes the
  verdict of the latest run that included a mutant. This follows the plan, but a shared-helper mutant
  rechecked through one target loses a kill by another target's suite; listed for the author
  (checkpoint 4).
- **R6 single-mutant recheck** runs one mutant with only its evaluating suite (`TS_Valve`).
- The sessions of the batch were moved to `build/acceptance-sessions/` afterwards, so the fixture
  folders hold no `.mt4plc/` again.

## Clean-room findings (resolved after the review)

The clean-room testers left 21 failing tests in `tests/pending_findings/` (coverage 98.35 %).
Decisions: (a) the contract was wrong and is corrected, (b) a real bug in copied code, fixed
(items 8-15 above; tests for copied code stay with the testers), (c) copied behaviour kept and
described in the contract as `quirk (kept, copy-first)`.

| Finding | Decision | Evidence |
|---|---|---|
| harness: an FB helper's mutants are never exercised | (b) 8. | R3 `FT_AVG` declares `buff :	delay;`; the pattern needed `\w` before `:`. The campaign's R3 verdicts: all 7 DELAY mutants live. Re-run below. |
| harness: generated files CRLF | (b) 9. | `write_text` without `newline` on Windows. |
| c4cli: log written with `\r\n` | (b) 9. | Same; the manifest and the job script had it too. |
| layout: device values coerced (`deviceName` int/null, `type` from str/float, `id`/`version` from int) | (c) | Copied `int()` / `str()` conversion; CODESYS 4 writes the right types, and a `None` name is refused by the materializer. |
| layout: `watchdogEnable: "yes"` accepted | (c) | `bool(value)` in the copied code; harmless for files CODESYS writes. |
| layout: a group without `tasks` accepted | (c) | `group.get("tasks", {})`; the group then has no tasks. |
| layout: `[]` / `null` raises `AttributeError` | (b) 12. | The two other JSON readers already caught it. |
| conversion: `VAR_IN_OUT` not recognised | (b) 13. | `VAR(_X)?\b` stops at `VAR_IN`. Helpers and suites: the harness ends a declaration at the last `END_VAR` line and reads `VAR_IN_OUT` sections itself, so it was not affected; only the 3.5 declaration/implementation split (materialization) was wrong, and no reference project has a trailing `VAR_IN_OUT`. |
| plcservice: an `OSError` raises | (b) 14. + (a)/(c) | The fix stops the raise. The tester's test still fails: its world keeps the service `RUNNING`, and the result is the final status only, so `True`. The contract now says so (quirk kept). |
| scriptengine: `build_run_campaign_script("")` does not raise | (b) 11. | The other two builders check their project path. |
| scriptengine: `_run_script` pipe deadlock | (b) 11. | `communicate()` only after the marker; a job writing more than the pipe buffer blocks. |
| (extra) scriptengine: placeholder substituted twice | (b) 10. | Hypothesis test `test_any_text_survives_the_quoting` in the unit hook. |
| (extra) materializer: manifest `[]` raises | (b) 15. | Found answering the damaged-manifest gap. |
| (observation) `MUT_RUNNER` state 12 `FIND(name, '..._T1') > 0` also matches `_T10`-`_T19` | (c) | The flags are diagnostics only; verdicts come from the xUnit report with exact suite names (`outcomes.evaluate`). Documented in the harness contract. |

**R3 re-run** (rows 14-18). With the helper fix, DELAY's mutants reach the PLC. Against the
campaign (all 23 R3 mutants): FT_AVG 10 dead (unchanged); INC1 6 live (unchanged: INC1 is called
inside DELAY, and helper mutants reach only direct calls, Decided 2026-12-07); DELAY changes from
7 live to 4 dead (`m_3e93ff81` OR->AND, `m_2c6eb00c` NOT removed, `m_b9121a00` `<`->`>=`,
`m_d2090034` `<`->`<=`), 1 live (`m_4cc3814b` OR->XOR) and 2 runtime faults (`m_ed43670a`
`-`->`+` and `m_d37809b2` `-`->`*` on DELAY line 22, which index `buf : ARRAY [0..31] OF REAL`
out of range). Consequence: `run` on all of R3 now ends with a runtime fault (exit 4) unless the
user leaves those two out (TODO "Runtime faults"); before the fix the run passed only because
DELAY's copies never ran.

**Contract gaps answered** (`docs/contracts/codesys-*.md`, commit 846dd3e): c4cli (whole-word
rule, plurals, exit code always counts, the "future versions" line is a diagnostic but no error,
`log_path` keeps `\\?\`, ids followed by a hex digit, `Build complete` ends a block and starts
none); layout (BOM is an error, unknown `$type` ignored, missing files and `taskGroups`, first
`TYPE` line wins, duplicates of any kind clash, `Globals.gvl.st`); conversion (the three property
layouts, text between accessors, `TYPE T : ;`, keyword and name on separate lines, an
`IndexError` quirk); plcservice (final status only, a `timeout` per polling phase, no settle
sleep on failure); scriptengine (marker form and writer, `profile_name` / `script_args` /
`extra_args`, the `Profiles` folder, required paths); harness (terminators, empty SET accessor of
an output, unknown target/suite/helper, robocopy failing to start, non-Windows copy, accepted
helper declaration forms); materializer (`source_hash` scope, damaged manifest, `object_count`).

**Second review** (after the testers realigned, dc73a19): four pending findings.

| Finding | Decision | Evidence |
|---|---|---|
| conversion: blank lines around `END_PROPERTY` are collapsed (contract said the line break stays) | (a), the copied behaviour kept as a quirk | `re.sub(r"(?im)^\s*END_PROPERTY\s*$", "", body)`: `^\s*` and `\s*$` also take the whitespace-only lines before and after, so the texts around are joined by exactly `\n\n`. Harmless for the 3.5 accessor text; the contract was mine and wrong. |
| scriptengine: the coding line is added although the script declares it (2 cases) | (a) | The copied check looks at the first two lines **after** `import traceback` and the error hook were prepended, so it never sees the script's own declaration; the line is always added. Changing it would leave the script's declaration on line 7 or later, where it has no effect (PEP 263). |
| materializer: a non-UTF-8 manifest raises | (b) 16. | `UnicodeDecodeError` was not caught. |

Gaps answered in the contracts: conversion (object declaration/implementation of the
`PROPERTY P : T` + `GET`/`SET` layout; the header line is not part of the implementation of a
`PROPERTY_GET P` accessor; branch `179->178` is reachable: an `END_<other kind>` line before the
matching terminator stays in the body); layout (`taskGroups: null` is an error; line 253 is dead
through the public interface); scriptengine (`_kill_tree` with `taskkill` failing or the process
gone; the `extra_args` of `run_campaign_in_project`); harness (text from a CRLF source is written
as LF; "found <n>" is 0 after discovery); materializer (the exact `source_hash` input).
No CODESYS run was needed: no fix changes what the harness or the Script Engine job does.

**Process notes.**
- One tester printed rendered Script Engine scripts through the public API (`ScriptBuilder`),
  which shows template body text: a partial exposure of copied code to the clean room. The
  scripts are the module's output, so the exposure is of output, not of the implementation.
- The testers put their intentionally failing tests in `tests/pending_findings/` so that they
  would not block each other's commits through the pre-commit unit hook. That hook runs
  `pytest tests/unit` only, so it never collects `pending_findings`; `nox -s tests` does
  (`testpaths = ["tests"]`). Two of the files are tracked (committed by the testers in 8a58494
  and e4dbdbb: `test_harness_findings.py`, `test_scriptengine_findings.py`), four are untracked.
  The builder did not edit or move them; the testers align them with the contracts.

## Tests written (§6.0)

Only for the new code: `test_runner.py` (19, fake backend), `test_outcomes.py` (18, of which 5 on
recorded tool output), `test_recorded_r6_run.py` (2, the recorded R6 report against
`expected.toml`), `test_tools.py`, `test_lock.py`, `tests/unit/config/test_env.py`,
`tests/tools/test_scrub_recorded.py`, and the changed `test_base.py`, `test_cli.py` and contract
test. Expected values come from the contracts, the recorded outputs (`SOURCE.md`) and R6's hand-worked
`expected.toml`. No test of a copied module was written (clean-room tester).

## Open questions (added to `TODO.md`, Phase 4)

- ACTIONs: no file format c4-cli accepts was found (provisional: still skipped).
- Source-hash suffixes: `*.itf`, `*.meth`, `*.prop`, `*.struct` found; GVL not found (proposal).
- The copied c4-cli classifier misses type errors (delete or keep).
- Helper copies `<helper>_HMut_<id>` (provisional).
- CoUnit `<error>` counts as a failing test (provisional).
- A runtime fault fails the run (`ToolFailure`) (provisional).
- `run --timeout` is not passed to the PLC job yet (fixed 60 s wait).
- Work folders under `%LOCALAPPDATA%\mt4plc\w` are never deleted (provisional).
- Rendered test file paths are relative to the `.fbsdev` folder (provisional, with phase 3).
- Machine settings lookup in a linked worktree (provisional).
- `check` runs one baseline PLC run per target (about 5 min each on R6).
- R5's "hang" mutant gave a PLC exception, not an endless loop; one faulting mutant loses the
  verdicts of its whole run; the fault message names the upload error.
- After the FB-helper fix, R3 has two runtime-fault mutants (DELAY line 22), so a full R3 `run`
  fails like R5's (added to the "Runtime faults" item).

## Gates

**After the second clean-room review** (e585ad5): `uv run nox -s tests` exit 1; coverage
98.75 %, import-linter and the pragma check pass; `1881 passed, 2 skipped, 1 deselected,
1 xfailed, 3 failed`. The 3 failures are the second-review findings decided (a), whose contracts
now describe the kept behaviour (the testers align them); the materializer finding passes:

```text
FAILED tests/pending_findings/test_conversion_findings.py::test_end_property_lines_are_emptied_but_their_line_breaks_stay
FAILED tests/pending_findings/test_scriptengine_findings.py::test_no_coding_line_is_added_when_one_of_the_first_two_lines_declares_it[# -*- coding: utf-8 -*-\nx = 1\n]
FAILED tests/pending_findings/test_scriptengine_findings.py::test_no_coding_line_is_added_when_one_of_the_first_two_lines_declares_it[#!/usr/bin/env python\n# coding: utf-8\nx = 1\n]
= 3 failed, 1881 passed, 2 skipped, 1 deselected, 1 xfailed in 175.59s (0:02:55) =
Required test coverage of 90% reached. Total coverage: 98.75%
```

**After the clean-room findings** (HEAD after the report commit, 2026-12-08): `uv run nox -s
tests` exit 1; coverage 98.31 % (gate 90 % reached), import-linter and the pragma check pass,
4 snapshots pass; `1599 passed, 2 skipped, 1 deselected, 1 xfailed, 10 failed`. The 10 failures
are all in `tests/pending_findings/` and are the findings decided (c) / (a), whose contracts now
describe the kept behaviour; the testers align and move them:

```text
FAILED tests/pending_findings/test_layout_findings.py::test_device_value_of_the_wrong_type_is_an_error[name-int]
FAILED tests/pending_findings/test_layout_findings.py::test_device_value_of_the_wrong_type_is_an_error[name-null]
FAILED tests/pending_findings/test_layout_findings.py::test_device_value_of_the_wrong_type_is_an_error[type-str]
FAILED tests/pending_findings/test_layout_findings.py::test_device_value_of_the_wrong_type_is_an_error[type-float]
FAILED tests/pending_findings/test_layout_findings.py::test_device_value_of_the_wrong_type_is_an_error[id-int]
FAILED tests/pending_findings/test_layout_findings.py::test_device_value_of_the_wrong_type_is_an_error[version-int]
FAILED tests/pending_findings/test_layout_findings.py::test_watchdog_enable_of_the_wrong_type_is_an_error
FAILED tests/pending_findings/test_layout_findings.py::test_task_group_without_a_tasks_object_is_an_error
FAILED tests/pending_findings/test_plcservice_findings.py::test_stop_and_start_commands_that_cannot_run_do_not_raise[exc0]
FAILED tests/pending_findings/test_plcservice_findings.py::test_stop_and_start_commands_that_cannot_run_do_not_raise[exc1]
= 10 failed, 1599 passed, 2 skipped, 1 deselected, 1 xfailed in 197.23s (0:03:17) =
Required test coverage of 90% reached. Total coverage: 98.31%
```

The other 11 findings tests pass after the fixes. The pre-commit unit hook (`pytest tests/unit`)
passed on every fix commit.

**Before the clean-room suites** — `uv run nox -s tests` (final run, exit 1): **fails on coverage only** (84.91 % < 90 %); 884
passed, 1 skipped, 1 xfailed; import-linter and the pragma check pass. The missing coverage is in
the copied modules (`scriptengine` 11 %, `results` 16 %, `plcservice` 16 %, `c4cli` 24 %,
`conversion` 25 %, `materializer` 31 %, `layout` 75 %, `harness` 84 %), whose tests the clean-room
tester writes from `docs/contracts/`. The gate was not loosened. Because pytest fails, the
per-package step (`tools/gates.py coverage`) did not run; the pure packages are not touched by
phase 4 except `config` (`env.py` 98 %). The new glue: `runner.py` 97 %, `outcomes.py`, `tools.py`,
`lock.py` 100 % (`backend.py` is `no cover`: real tools only).

`uv run pre-commit run --all-files`: every hook passes on the phase 4 files. ruff check / format
fail on `.claude/hooks/guard.py` only (3 lint errors and one reformat, the same on `main`); the
format hook rewrote that file and I restored it, since the guard hook is not mine to change.

```text
nox > Running session tests
nox > Reusing existing virtual environment at .nox\tests.
nox > <path> sync --frozen --group dev
Checked 26 packages in 5ms
nox > python tools/check_pragmas.py
nox > lint-imports 
=============
Import Linter
=============
---------
Contracts
---------
Analyzed 64 files, 162 dependencies.
------------------------------------
Nothing outside platforms/codesys/ imports from it KEPT
app/ does not import cli/ KEPT
model/ is the pure bottom layer KEPT
Contracts: 3 kept, 0 broken.
nox > pytest --cov=mt4plc --cov-branch --cov-report=term-missing:skip-covered '--cov-report=json:<worktree>\build\coverage.json' --cov-fail-under=90
============================= test session starts =============================
platform win32 -- Python 3.12.14, pytest-9.2.0, pluggy-1.7.0
rootdir: <worktree>
configfile: pyproject.toml
testpaths: tests
plugins: hypothesis-6.170.32, cov-7.1.0, syrupy-7.0.4
collected 887 items / 1 deselected / 886 selected
ERROR: Coverage failure: total of 85 is less than fail-under=90
                                                                         [100%]
=============================== tests coverage ================================
______________ coverage: platform win32, python 3.12.14-final-0 _______________
Name                                           Stmts   Miss Branch BrPart  Cover   Missing
------------------------------------------------------------------------------------------
src\mt4plc\__main__.py                             2      2      0      0     0%   3-5
src\mt4plc\app\reporting.py                       27      0     10      1    97%   37->35
src\mt4plc\cli\main.py                           222      3     32      1    98%   337->339, 346-347, 359
src\mt4plc\config\env.py                          94      2     30      0    98%   60-61
src\mt4plc\platforms\codesys\c4cli.py             74     51     20      0    24%   53-85, 92-93, 108-172
src\mt4plc\platforms\codesys\conversion.py        88     59     28      0    25%   57-59, 68-166, 175-178, 182-190, 194-198, 206
src\mt4plc\platforms\codesys\harness.py          335     39    118     22    84%   92, 128-129, 131, 136, 208-209, 215->221, 230, 300, 367, 461, 555, 569, 649, 658, 676, 680, 683-686, 709, 760, 771, 783-806, 815, 822
src\mt4plc\platforms\codesys\layout.py           216     43     82     25    75%   63->69, 116, 134, 168-181, 191, 205-209, 218-219, 239, 249-251, 265, 280, 297-298, 305, 314, 317-318, 325, 334, 337-338, 344-345, 352, 357, 361, 365, 367, 371, 384, 386, 395, 397, 412-413
src\mt4plc\platforms\codesys\materializer.py      75     47     14      0    31%   43, 52-86, 91, 99-117, 126-138, 143-154, 166-201
src\mt4plc\platforms\codesys\plcservice.py        59     45     28      0    16%   30, 43-57, 65-111
src\mt4plc\platforms\codesys\results.py           78     60     32      0    16%   38-40, 70-71, 85-127, 131-139, 143, 148-168
src\mt4plc\platforms\codesys\runner.py           247      4     50      5    97%   151, 216->218, 333, 353, 401
src\mt4plc\platforms\codesys\scriptengine.py     211    178     80      0    11%   50, 70-71, 75-78, 101-125, 147-153, 176-202, 224-231, 258-263, 275-476, 485-518, 552-591
src\mt4plc\sysinfo.py                             61     14     18      5    76%   18, 51, 55-61, 83-86, 106
------------------------------------------------------------------------------------------
TOTAL                                           4297    547   1162     59    85%
45 files skipped due to complete coverage.
Coverage JSON written to file <worktree>\build\coverage.json
FAIL Required test coverage of 90% not reached. Total coverage: 84.91%
--------------------------- snapshot report summary ---------------------------
4 snapshots passed.
=========================== short test summary info ===========================
SKIPPED [1] tests\unit\app\test_runlock.py:289: an open file cannot be removed on Windows
XFAIL tests/contract/test_platform_contract.py::test_every_plan_case_maps_to_a_rendered_test[codesys] - phase 3: the CoUnit renderer
========== 884 passed, 1 skipped, 1 deselected, 1 xfailed in 50.85s ===========
nox > Command pytest --cov=mt4plc --cov-branch --cov-report=term-missing:skip-covered '--cov-report=json:<worktree>\build\coverage.json' --cov-fail-under=90 failed with exit code 1
nox > Session tests failed.
(nox exit code 1)
```

`nox -s gates` and `nox -s mutate` were not run (brief).

## Commits

- ea42b3a tools/codesys_lock: tell the command that the lock is held for it
- cf4f85c config/env: machine settings from the environment and dotenv files
- 99d5d61 platforms/codesys/layout: copy codesys4_project (copy-first, plan 9.0)
- 6076caa platforms/codesys/c4cli: copy codesys4_cli (copy-first, plan 9.0)
- 6164e1a platforms/codesys/conversion: copy codesys4_conversion (copy-first, plan 9.0)
- 1005713 platforms/codesys/results: copy result_parser (copy-first, plan 9.0)
- 83b76ea platforms/codesys/plcservice: copy the campaign's virtual PLC restart (plan 3.3b)
- 0c1567f platforms/codesys/scriptengine: copy the 3 Script Engine templates and their filling code
- afe9625 platforms/codesys/materializer: copy codesys4_materializer (copy-first, plan 9.0)
- 1eb7791 platforms/codesys/harness: copy the codesys4_mutation harness (copy-first, plan 9.0)
- 3517007 platforms/codesys/lock: the machine-wide CODESYS lock, shared with tools/codesys_lock.py
- 924cd3b platforms/codesys/harness: name helper mutant copies <helper>_HMut_<id>
- 990c600 tests/fixtures/codesys_outputs: recorded c4-cli outputs, scrubbed by tools/scrub_recorded.py
- 5173a3c platforms/codesys/tools: tool paths and PLC login from the environment and the dotenv file
- 55cfacb platforms/codesys/outcomes: xUnit verdicts per test, c4-cli diagnostics per mutant
- 1162b79 platforms/codesys/runner: CodesysRunner check / prepare / execute (plan 3.3, 3.3a, 3.3b)
- 8a038cf docs/contracts: contracts of the copied CODESYS modules
- 451aff0 docs/mutation-exclusions: remove row 12, the stub CodesysRunner is gone
- 2fa042c tests/cli: copy R6 without its local .mt4plc session folder
- ecc7da2 platforms/codesys/backend: move the real tool steps out of runner.py, not mutated (plan 6.3)
- f7272c2 docs/contracts/codesys-scriptengine: name the right source files
- 5a70fe2 tests/fixtures/codesys_outputs: R6 baseline xUnit reports of the first real check
- 6812008 tests/platforms/codesys/outcomes: the recorded R6 baseline reports pass
- 8c5b407 tests/platforms/codesys/outcomes: the recorded R6 gate maps B9 to its mutant
- 0ab67d7 tests/platforms/codesys: the recorded R6 run report gives R6's hand-worked verdicts
- a2834fb tests/platforms/codesys: R5's recorded runtime fault fails the run with its message
- 62d0388 TODO: phase 4 findings and provisional choices
