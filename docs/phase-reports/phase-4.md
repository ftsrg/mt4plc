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

Bug fixes in copied code after the phase 4 code review (section "Review fixes" below; tests for
them are the clean-room testers'):

17. **harness, helpers in METHODs and PROPERTYs** (0e1995f, review M1): the helper redirection
    (calls `H(` of a FUNCTION helper, declarations of an FB helper) was applied to the target's
    main text only; its METHOD/PROPERTY files in the mutant copy kept calling the original, so a
    helper mutant reached only through a METHOD was wrongly live. It now runs on every child.
    `_replace_pou_calls` became `_redirect_helper` (also returns the number of changes).
18. **harness, FB helper declaration forms** (b525a84, review M2): `h : H := (...);` and
    `arr : ARRAY [..] OF H;` were not redirected (their mutants silently live). They are now; and
    an FB helper with no redirected declaration in the target and its children (only
    `POINTER TO H` / `REFERENCE TO H`, or none) is a `Codesys4MutationError`, which the runner
    turns into a `ToolFailure`. This removes the "Quirk (kept)" clause of the harness contract.

Bug fix in copied code after the mutation triage (finding of the clean-room tester's S-T6 test):

19. **scriptengine, `_Drain` with a grandchild holding a pipe** (2f7dbb3; test bf86229): a
    reader waited for a full 8192 characters (`stream.read(8192)`), and `collect` closed both
    pipes after joining the readers. When a grandchild process kept a pipe open, `close()` waited
    for the still-blocked reader (it holds the stream's lock), so `collect` returned only when the
    grandchild exited, and the output read so far was lost. Now each reader takes what the pipe
    holds (`buffer.read1(8192)`) through an incremental decoder that keeps the text stream's
    encoding, strict errors and universal newlines, and `collect` closes only the pipes whose
    reader has ended (a blocked one is left to its daemon thread). The module docstring lists the
    fix. The same commit also reformatted `scriptengine.py` with `ruff format` (line wrapping
    only, no other code change).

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
- Code review: `runner.tell_waiting` (the default lock's `on_wait`); `backend.run_logged` and
  `backend.installation_versions` (module functions, unit tested); `lock.codesys_lock` checks the
  holder record before it trusts `MT4PLC_CODESYS_LOCK_HELD`.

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
| 19 | R6 scratch copy (`C:\m4w`, PLC_PRG rewritten) | code review H2 probe: `c4-cli library restore` + compile of conversions and an unknown name | 48.9 s | restore exit 0, compile exit 1: 5 errors, 0 warnings (`c4cli_r6_conversion_errors.log`) |
| 20 | none | code review L6: `codesys_lock` inside `tools/codesys_lock.py run` (no CODESYS) | 0.5 s | exit 0: passed through |
| 21 | R6 | code review rerun at f777c73: `mt4plc check` (after H1, H2, M1, M2, L6) | 936.6 s (FB_Valve 638.4 s, FB_Pump 296.4 s) | exit 0: baseline passed, 26 objects |
| 22 | R6 | code review rerun: `mt4plc run`, all 29 mutants | 483.8 s (prepare 329.1 s, execute 152.8 s) | exit 0: 22 dead, 6 live, 1 compile_error, equal to `expected.toml` |

**Code review rerun** (rows 21-22, 2026-12-08/09, 23:46-00:10, `build/review_rerun.sh`: `init`,
`check` and `run` under the lock, then `mutants generate` and `report`; one project, no batch).
Both locked commands ran inside `tools/codesys_lock.py`, so mt4plc's own lock passed through by
the new holder check (L6). The gate's first c4-cli compile mapped B9 (`m_ed131edd`) to
`compile_error` with the new location reader and error count (H1, H2), the second was clean. All
29 mutants equal `expected.toml` in status, evaluating suites and killing tests (scratch script
`build/compare_r6.py`). Stage times: copy 12.8 s, gate 63.0 s, build 251.7 s, restart 10.3 s,
execute 142.4 s. R6 has no helper call in a METHOD and no FB helper, so M1 and M2 change no
verdict here (M1 was checked with the reviewer's probe). The session was moved to
`build/review-rerun-session/`.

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

## Merge of `main` (phases 3 and 5)

`git merge main` (f279479, no rebase) into `phase-4-runner` at 2c28620: merge commit 258230a.
Before the merge commit: `pytest` 3018 passed, 2 skipped, 1 deselected; ruff, mypy and
import-linter clean.

| File | Conflict | Resolution |
|---|---|---|
| `src/mt4plc/config/env.py` | both phases added a `.env` reader | One module. Phase 5's line parser (`export`, quoted values with a comment after them, BOM, CRLF, last key wins, empty means unset, `repo_root`, `PLCVERIF` / `NUSMV`) under phase 4's `Env` mapping (`require`), `load_env` (an unreadable file is a `ConfigError`), the linked-worktree lookup and `redact`. `lookup(name, project_dir)` is `load_env(...).get(name)`, so an unreadable `.env` is now a `ConfigError` on phase 5's path too. |
| `tests/unit/config/test_env.py` | both test sets | both kept in one file (phase 5's, then phase 4's); 54 pass |
| `src/mt4plc/platforms/codesys/__init__.py` | phase 3's renderer, phase 4's runner | both real classes imported; the stubs removed |
| `tests/unit/platforms/test_base.py` | `test_codesys_parts_arrive_in_later_phases` | removed (all parts are there); the runner's refusal test kept |
| `tests/contract/test_platform_contract.py` | renderer / runner `xfail` | `RENDERER_NOT_YET` and `RUNNER_NOT_YET` removed: the codesys cases are real passes now (the runner cases keep the `codesys` marker) |
| `docs/mutation-exclusions.md` | row 12 removed here, row 13 added by phase 5 | row 13 kept with its number (it is the author's proposal); the note on row 12 kept |
| `.env.example`, `cli/main.py`, `app/__init__.py`, `pyproject.toml`, `TODO.md` | none (merged automatically) | checked by hand |

## Review fixes (phase 4 code review)

The reviewer's probes are scratch scripts (`probe_*.py`) outside the repository. Each fix to new
code has a test written here; fixes to copied code are listed under "Changes beyond §9.0" (17,
18) and wait for clean-room tests.

| Finding | Fix | Test | Commit |
|---|---|---|---|
| **H1** `outcomes._logical_lines` assumed c4-cli cuts at exactly 80 columns; c4-cli word-wraps (76-column lines continue), so a location whose `(l, c, length: n)` moved to a shorter line was dropped. The R6 gate log, re-wrapped for a Windows user name of 14-34 characters, gave `gate_errors() == ({}, ())`, so `prepare` raised `ToolFailure` (exit 4) every time; a location of exactly 80·k characters swallowed the next line. | No line-length rule: a location starts on a line that begins with a drive or UNC path (or `Related position`) and takes the following lines until `\(\d+,\s*\d+,\s*length:\s*\d+\)\s*$` matches (at most 12 lines; a new path or `Related` line first means no location). The message is the line(s) before the first location. | `test_rewrapped_r6_gate_maps_the_time_mutant_for_any_user_name` (the recorded R6 gate log unwrapped, the user name set to 5-40 characters, re-wrapped with `textwrap.wrap(width=80)`), `test_a_location_of_exactly_80_k_characters_ends_there` (80, 160, 240), `test_a_location_whose_position_is_wrapped_inside_is_one_location`, `test_a_wrapped_message_is_joined_and_progress_lines_stay_out`. 29 of the new cases fail on the old code (the 14-34 lengths among them). | 4a93bab |
| **H2** every message with a location counted, warnings included: a warning in the target's own code would mark every mutant `compile_error`. | c4-cli's lines have no severity word. A single probe (run 19) found that implicit narrowing conversions are *errors* in c4-cli, so no warning output exists to learn from. The gate now drops "will be reported in future versions" messages (as the copied classifier does) and compares the number of located messages with `Build complete -- N errors`; a mismatch is a `ToolFailure` ("warnings cannot be told from errors") instead of wrong verdicts. Provisional (TODO "Warnings in the c4-cli gate"). | `test_recorded_conversion_errors_are_five_errors_in_no_mutant` (new fixture `c4cli_r6_conversion_errors.log`, ec17c23), `test_a_message_reported_in_future_versions_is_not_an_error`, `test_an_error_count_that_does_not_match_is_a_tool_failure` | 4a93bab |
| **M1** helper redirection reached only the FB's main text, not its METHOD/PROPERTY files. | Copied code, fix 17. Reviewer's probe (`Fn_Clamp` called in R6's `Open.meth.st`): the mutant copy's `Open.meth.st` now calls `Fn_Clamp_HMut_m_0a43bd53(Pct, 0, 100)`. | clean-room tester (contract clause below) | 0e1995f |
| **M2** FB helpers declared with `:= (...)` or `ARRAY [..] OF H` were not redirected; their mutants silently live. | Copied code, fix 18; the runner turns the new `Codesys4MutationError` into `ToolFailure("the mutation harness for <FB> cannot be generated: ...")`. | runner: `test_prepare_fails_when_a_function_block_helper_is_not_declared_in_the_target`; harness: clean-room tester | b525a84, 99ed92e |
| **L1** `execute` dropped `evaluation.missing`: exit 0 with mutants missing from the xUnit report. | `ToolFailure` naming up to ten ids ("the run cannot be completed"); the logs are still kept. | `test_execute_fails_the_run_when_a_mutant_has_no_result` | 99ed92e |
| **L4** `backend.versions`: `parents[2]` gave `IndexError` for a shallow path; `backend.restore`: `TimeoutExpired` / `OSError` escaped. | `installation_versions(path)` reads what the path has (`{}` for `C:\CODESYS.exe`); `run_logged(...)` turns a timeout, a start failure and a non-zero exit into `ToolFailure`. Both are module functions outside the `no cover` class. | `test_backend.py` (9 tests) | 93c6544 |
| **L5** `_keep_logs` added to `.mt4plc/work/<run id>`, so an earlier failed attempt's logs mixed in. | The folder is emptied first. | `test_execute_replaces_the_logs_of_an_earlier_attempt` | 99ed92e |
| **L6** `MT4PLC_CODESYS_LOCK_HELD` skipped the lock without any check. | The lock is tried once; it is skipped only if it is held **and** the holder record names the pid in the variable (`tools/codesys_lock.py` writes both). Otherwise it is taken or waited for as usual. The OS frees the lock when its holder dies, so this also checks that the holder is alive; ancestry is not checked (no process API without a new dependency). | `test_lock_held_by_the_developer_tool_is_not_taken_again` (rewritten: it now needs the record), `test_a_stale_held_variable_with_a_free_lock_takes_the_lock`, `test_a_held_variable_naming_another_pid_waits_for_the_real_holder`, `test_a_held_variable_without_a_matching_record_is_not_trusted` (3 records), `test_real_os_lock_held_for_this_pid_is_not_taken_again`. By hand: under `tools/codesys_lock.py` the inner lock passes through (run 20); with `MT4PLC_CODESYS_LOCK_HELD=999` and a free lock, mt4plc takes it. | f777c73 |
| **L7** no message while waiting for the lock. | The default lock passes `on_wait=tell_waiting`: one line `mt4plc: waiting for the CODESYS lock (held by pid N: label)` on stderr. | `test_waiting_for_the_lock_is_told_on_stderr` (the once-only rule is in `test_lock_waits_polling_and_tells_once_who_holds_it`) | 99ed92e |
| **L3**, baseline runtime fault in `check`, a mutant that passes c4-cli but fails the 3.5 build, `--timeout` (plan gap), gate scope | not decided here | `TODO.md`, "Phase 4 code review" and the `run --timeout` item | 7ab68d0 |

**Copied-code fixes that need clean-room tests** (contract `docs/contracts/codesys-harness.md`,
"Helper mutants"):
- M1: "`H` is replaced by `H_HMut_<id>` in `T`'s own text **and in each of `T`'s METHOD/PROPERTY
  files copied into `T_Mut_<id>.fb.st^/`**", for both a FUNCTION `H` (calls `H(`) and an FB `H`
  (declarations, also in a METHOD's local VAR section).
- M2: the FB declaration forms `name : H;`, `name : H := <init>;`, `name : ARRAY [..] OF H;` and
  `... OF H := <init>;` are replaced; `POINTER TO H` / `REFERENCE TO H` are not; an FB helper with
  no declaration replaced in `T` and its children together is
  `Codesys4MutationError("The function block helper H is not declared in T or its
  METHODs/PROPERTYs in a form the harness can redirect (...)")`; a FUNCTION helper `T` never
  calls gives no error.
- The 4 clean-room cases `TestFbHelperDeclarations::test_the_declaration_forms_that_keep_the_original`
  encode the removed quirk. They are not edited (the tester's file). A narrowly scoped
  `tests/unit/platforms/codesys/conftest.py` marks exactly these 4 node ids `xfail(strict=True)`,
  because the pre-commit unit hook would otherwise block every commit. Provisional (TODO); delete
  the entries when the tester realigns the cases.

**Gate changes for the author** (none of these loosens a threshold; listed for review):
- New: `tests/unit/platforms/codesys/conftest.py`, strict `xfail` on the 4 superseded clean-room
  cases above (provisional).
- Questions (TODO "Gate scope questions"): `platforms/codesys/plcservice.py` is in
  `[tool.mutmut] do_not_mutate`, although §6.3 exempts only the subprocess wrapper (`backend.py`);
  the 8 copied CODESYS modules are excluded from `ruff format` and carry lint exemptions; the
  `ToolBackend` / `_tool_backend` class and function and the OS lock primitives (`_try_lock`,
  `_unlock`) are `# pragma: no cover`.
- `backend.py` stays in `do_not_mutate`, so the new `run_logged` and `installation_versions` are
  unit tested but not mutated.

**Process note.** One commit attempt of 99ed92e failed in the unit hook on phase 5's Hypothesis
test `tests/unit/plcverif/test_harness.py::test_harness_structure_invariant`: its first example
took 342 ms against the 200 ms deadline, then 7 ms on replay (`FlakyFailure`), while the machine was
busy. Not changed here (phase 5's test); the retry passed. A second attempt failed because the
builder edited other files while the hook ran ("files were modified by this hook"); nothing was
lost, and the commit was repeated without edits in progress.

## Tests written (§6.0)

Only for the new code: `test_runner.py` (19, fake backend), `test_outcomes.py` (18, of which 5 on
recorded tool output), `test_recorded_r6_run.py` (2, the recorded R6 report against
`expected.toml`), `test_tools.py`, `test_lock.py`, `tests/unit/config/test_env.py`,
after the code review also `test_backend.py` (7 functions, 9 cases) and more in `test_runner.py`
(now 23), `test_outcomes.py` (now 24 functions) and `test_lock.py` (now 12),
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

**After the merge and the code review fixes** (code at f777c73, 2026-12-09): `uv run nox -s
tests` exit 0. The pragma check passes; import-linter: 3 contracts kept, 0 broken; total coverage
99.02 % (gate 90 %); the per-package branch gate (95 %) passes for config, model, analysis,
mutation, plans, app, report and plcverif; 9 snapshots pass. The 4 xfails are the clean-room cases
pending realignment (review M2, above).

```text
==== 3078 passed, 2 skipped, 1 deselected, 4 xfailed in 429.09s (0:07:09) =====
nox > python tools/gates.py coverage '<worktree>\build\coverage.json' --min 95 config model analysis mutation plans app report plcverif
branch coverage per package (gate 95 %)
ok    config      99.52 %
ok    model      100.00 %
ok    analysis   100.00 %
ok    mutation   100.00 %
ok    plans      100.00 %
ok    app         99.92 %
ok    report     100.00 %
ok    plcverif   100.00 %
gate passed
nox > Session tests was successful in 7 minutes.
```

The run before it (same code, right after the CODESYS rerun) failed only on phase 5's
`tests/unit/plcverif/test_harness.py::test_harness_structure_invariant`: the Hypothesis deadline
(200 ms) was exceeded by the first example (308 ms, 12 ms on replay; `1 failed, 3077 passed`). Run
alone with coverage, it passed 3 times out of 3. It is the same flake as in the commit hook (process
note above); left to phase 5's owner (a `deadline=None` setting would be a test change, not
made here).

`nox -s gates` and `nox -s mutate` were not run (brief: the triager runs them).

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

## Mutation gate (triager)

Run by the triager in WSL (`MT4PLC_MUTATE_JOBS=2`, one mutation job at a time). No gate was
changed: no threshold, pragma, exclusion row, snapshot or `do_not_mutate` entry. Everything of
that kind below is a **proposal for the author**.

### Runs

1. **`nox -s gates` at 6350d14** stopped inside mutmut: its clean test run failed with
   Hypothesis' `differing_executors` health check. `@given` tests written as class methods fail
   when mutmut's in-process pytest runs the same test from a second instance. Fixed by moving the
   seven such tests in `tests/unit/platforms/codesys/` to module level (758041d; tests unchanged
   otherwise).
2. **`nox -s gates` at 758041d**: `nox -s tests` part passed (coverage step below); the mutation
   gate **failed on `platforms`** only:

   ```text
   mutation score per package (gate 85 %)
   ok    config      98.02 % (killed 495, survived 10)
   ok    model      100.00 % (killed 1225)
   ok    analysis   100.00 % (killed 68, timeout 1)
   ok    mutation   100.00 % (killed 135)
   ok    plans      100.00 % (killed 497, timeout 5)
   ok    app        100.00 % (killed 1960)
   ok    report     100.00 % (killed 185)
   ok    plcverif    98.14 % (killed 1365, survived 26, timeout 6)
   FAIL  platforms   80.84 % < 85 % (killed 4866, no tests 426, survived 734, timeout 27)
   gate FAILED
   ```

   Branch coverage per package (gate 95 %), same run: config 99.52 %, model 100 %, analysis
   100 %, mutation 100 %, plans 100 %, app 99.92 %, report 100 %, plcverif 100 %; total 99.02 %
   (gate 90 %).

   Undetected `platforms` mutants by module: scriptengine 426 no tests + 92 survived, harness 283,
   runner 124, layout 75, lock 38, outcomes 35, results 27, c4cli 19, conversion 14,
   materializer 13, counit 12, tools 2. plcverif's 26 are phase 5's P1-P14 (results 7, cli 2,
   outcomes 8, harness 9) and counit's 12 are phase 3's P1-P6: **unchanged**, same mutants.
3. **`nox -s mutate -- platforms config` after the triage** (0cddaa6; 6 suspicious mutants
   rerun once):

   ```text
   FAIL  platforms   83.59 % < 85 % (killed 5013, no tests 426, survived 563, timeout 25)
   ok    config     100.00 % (killed 492)
   gate FAILED
   ```

   Undetected by module: scriptengine 518 (426 no tests), harness 283, layout 75, results 27,
   lock 22, c4cli 19, conversion 14, materializer 13, counit 12 (P1-P6, unchanged), runner 4,
   outcomes 2. The copied modules' counts are unchanged (no copied code or its tests changed).
   The 6 new-code survivors: runner `_original` 42 (equivalent, below), `_original` 71 (`()` ->
   `None` for the messages of a check without a baseline: killed in c5028f1), `_runtime_fault`
   17 (`lstrip("XX:XX")`: my earlier test had a space after the colon; fixed in c5028f1),
   `_tool_backend` 2 (proposal below), outcomes `_location_end` 5 (dropping `range`'s start was
   equivalent after my simplification; rewritten with `enumerate` over a window in c5028f1) and
   `diagnostics` 7 (equivalent, below).
4. **`nox -s mutate -- platforms` after c5028f1**: interrupted by a machine restart. The WSL
   clone's `mutants/mutmut-stats.json` was then moved aside
   (`mutmut-stats.json.before-run4`, kept), so the final run below collected its stats from
   scratch.
5. **Final `nox -s gates`** (911fc8f, fresh mutmut stats; 6 suspicious mutants rerun once):
   exit 1, on the `platforms` mutation gate only.

   ```text
   ========== 3148 passed, 2 skipped, 1 deselected in 346.91s (0:05:46) ==========
   Required test coverage of 90% reached. Total coverage: 99.13%
   9 snapshots passed.
   Contracts: 3 kept, 0 broken.
   branch coverage per package (gate 95 %)
   ok    config      99.52 %
   ok    model      100.00 %
   ok    analysis   100.00 %
   ok    mutation   100.00 %
   ok    plans      100.00 %
   ok    app         99.92 %
   ok    report     100.00 %
   ok    plcverif   100.00 %
   gate passed
   ANTLR sync check OK (8 files, ANTLR 4.13.2)
   mutation score per package (gate 85 %)
   ok    config     100.00 % (killed 492)
   ok    model      100.00 % (killed 1225)
   ok    analysis   100.00 % (killed 68, timeout 1)
   ok    mutation   100.00 % (killed 135)
   ok    plans      100.00 % (killed 497, timeout 5)
   ok    app        100.00 % (killed 1960)
   ok    report     100.00 % (killed 185)
   ok    plcverif    98.14 % (killed 1365, survived 26, timeout 6)
   FAIL  platforms   83.66 % < 85 % (killed 5011, no tests 426, survived 558, timeout 27)
   gate FAILED
   ```

   Undetected `platforms` mutants: scriptengine 518 (426 no tests), harness 281, layout 75,
   results 27, lock 22 (the `msvcrt` branches), c4cli 19, conversion 14, materializer 13,
   counit 12 (phase 3's P1-P6), runner 2, outcomes 1. The three new-code survivors left are the
   equivalence / move proposals below (runner `_original` 42, `_tool_backend` 2; outcomes
   `diagnostics` 7). plcverif's 26 are phase 5's P1-P14, the same mutants. The phase 5
   Hypothesis deadline flake did not occur in this run.
6. **`nox -s gates` after the clean-room tests of the clauses** (bf86229; mutmut stats moved
   aside first, kept as `mutmut-stats.json.before-run6`): **incomplete**. The tests part passed;
   the mutation run was then stopped by the session's memory guard (the machine was low on
   memory; not a failure of the run), so there is no mutation score for this HEAD yet. No mutmut
   or pytest process was left in WSL. To be rerun when the coordinator asks.

   ```text
   ========== 3408 passed, 4 skipped, 1 deselected in 212.73s (0:03:32) ==========
   Required test coverage of 90% reached. Total coverage: 99.22%
   9 snapshots passed.
   branch coverage per package (gate 95 %)
   ok    config      99.52 %
   ok    model      100.00 %
   ok    analysis   100.00 %
   ok    mutation   100.00 %
   ok    plans      100.00 %
   ok    app         99.92 %
   ok    report     100.00 %
   ok    plcverif   100.00 %
   gate passed
   ANTLR sync check OK (8 files, ANTLR 4.13.2)
   mutate: bf86229 ... (stopped)
   ```

   mutmut 3 re-runs incrementally: the mutants of changed functions and those covered by changed
   test files. The stats file of run 2 was not moved aside first; mutmut forgets the tests of
   changed test files itself (`_forget_tests_in_changed_files`), so the result is the same as a
   clean run's for the changed code, but it is not a from-scratch run.
7. **`nox -s mutate -- platforms`** (7391f1c, `MT4PLC_MUTATE_JOBS=1`, 2026-12-09, 3 hours;
   the memory guard switched off): **passed**. Only `platforms` code and tests changed since
   run 5, whose other packages all passed, so only `platforms` was rerun.

   ```text
   mutation score per package (gate 85 %)
   ok    platforms   93.78 % (killed 5640, survived 376, timeout 31)
   gate passed
   nox > Session mutate was successful in 3 hours.
   ```

   The POSIX stand-in (1b5782b) gave the 426 `_run_script` / `_kill_tree` / `_Drain` mutants
   tests in WSL; with the clean-room tests of the clauses, the copied modules' undetected
   mutants fell from 949 to 334 (scriptengine, harness, layout, results, c4cli, conversion,
   materializer; counit's 12 unchanged). Survivors by module: scriptengine 135, harness 131, lock 22 (the
   `msvcrt` branches), results 22, c4cli 16, layout 15, counit 12 (phase 3's P1-P6), materializer
   10, runner 7, conversion 5, outcomes 1.

   - New code: runner `work_root` 1-4, 7 all drop the `LOCALAPPDATA` branch; the only test of
     that branch compared the runner's folder with `work_root` itself. Killed by
     `test_work_root_is_under_localappdata_when_it_is_set` (dc95565). The other three are the
     equivalence / move proposals below (runner `_original` 42, `_tool_backend` 2, outcomes
     `diagnostics` 7).
   - The `_Drain` fix (change 19): 17 survivors. `daemon=True` dropped (3), `translate=True`
     dropped (2), `final=True` dropped (3): clauses S-T8 to S-T10 (a8ef124) for the clean-room
     tester. The `cast(...)` type strings (8) and `read1(8193)` (1) are equivalent: `cast` does
     nothing at run time, the size only sets how much is read at once.
     The clean-room tester's tests of S-T8 to S-T10 (7 tests,
     `test_scriptengine_drain_text.py`, 6c41bb9) pass on Windows; S-T10's wording was made
     measurable (8 s after the main code returns, start-up not counted).

### Why `platforms` was below 85 % until run 7

Resolved: the clean-room tests of the clauses and the POSIX stand-in brought it to 93.78 %
(run 7). As it stood at run 5: about 950 of the undetected `platforms` mutants are in copied modules (scriptengine 518,
harness 283, layout 75, results 27, c4cli 19, conversion 14, materializer 13), whose tests only
the clean-room tester may write. Even with every new-code survivor killed, `platforms` stays
near 84 %. 426 of them have **no test at all** in WSL: `_run_script` (378), `_kill_tree` (21)
and `_Drain` (27) are tested only with a Windows `.cmd` stand-in (`windows_only`), so the
mutation run cannot see those tests. The gate stays at 85 %; it is not loosened.

### Survivors in new code, and what was done

| Module | Run 2 | Done | Commit |
| --- | --- | --- | --- |
| `runner.py` | 124 | 20 tests (folders and logs of each tool step, lock labels, the default lock, message caps, timings, rendered files as UTF-8, gate attempts, the suite's mutants per evaluator); simplifications without behaviour change: named caps `MAX_COMPILE_MESSAGES`, `SHOWN_UNMAPPED`, `SHOWN_MISSING`, `TIMING_DECIMALS`; `encoding=ENCODING`; unused `_Original.timings_s` and `_baseline`'s `project` parameter removed; a dead `rmtree` in `_harness` removed (the attempt folder is always fresh) | 457cc92 |
| `outcomes.py` | 35 | 15 tests (namespaced reports, skipped testcases, unnamed tests, a test FB used twice, missing suites, locations: none, cut short, after `Related position`, the 80-column boundary, wrapped messages, the error-count message, unmapped errors, a wrapped code-generator line, the inventory as UTF-8); simplifications: `rpartition`/`partition` instead of `rsplit`/`split` with `maxsplit` (their `maxsplit` mutants were equivalent), an explicit skip for a testcase without `classname`, `UNNAMED`, `_location_end` without the running string | 0cddaa6 |
| `config/env.py` | 10 | 4 tests (submodule `gitdir`, missing key, linked worktree read as UTF-8, OS reason only, `redact` longest first); simpler worktree lookup and `Env.__getitem__` | e967136 |
| `lock.py` | 38 | 4 tests (fallback folder without `LOCALAPPDATA`, holder without a label, record read as UTF-8, record without a pid). 22 remain: the `msvcrt` branches of `_try_lock`/`_unlock` run only on Windows (proposal below) | 5a00502 |
| `tools.py` | 2 | the message test now checks the full prefix | 5a00502 |

Equivalent in new code (proposal: `# pragma: no mutate` with this reason plus an exclusion
row; not applied):

- `runner.py`, the `_Original(None, False, ...)` folder argument on the failed-compile path: the
  folder is read only by `_baseline`, and only when the original compiled (`ok`).
- `outcomes.py` `diagnostics`, `while index <= len(lines)` for `<`: at `index == len(lines)` the
  loop body finds no location and ends the loop without output.
- `runner._tool_backend`, `ToolBackend(project, None)`: the factory's second argument is only
  passed through to the real backend (`backend.py`, `do_not_mutate`, `no cover`). Proposal: move
  `_tool_backend` into `backend.py`.

### Survivors in copied modules

No copied code was changed. For each group, either a contract clause for the clean-room tester
(checked against the code; `docs/contracts/codesys-*.md`, section "Mutation triage clauses
(phase 4)", e051c6b) or an equivalence proposal.

Clauses (the clean-room tester writes the tests):

- harness H-T1 to H-T15: encoding under Windows defaults (74 mutants), the exact `MUT_RUNNER`
  text (verified by generating it), `FB_Init`/`Call` texts, wrapper METHOD/PROPERTY files, `Call`
  and `FB_Init` in any case, `VAR_IN_OUT`, the copy's header, types cut at the first `:=`,
  case-insensitive renaming, VAR sections of copied METHODs, helper redirection, the shadow
  header, mutant placement (line ends, files without a final newline, `_` neighbours, column 1),
  exact error texts, the robocopy call;
- c4cli C-T1, C-T2 (empty streams, joining stdout and stderr);
- results R-T1, R-T2 (namespaced reports, with a quirk; other testcases before a baseline
  failure);
- conversion V-T1 to V-T4 (error texts, `result.source`, type after the first colon,
  terminators before the header);
- materializer M-T1, M-T2 (exact message, `default=list`);
- layout L-T1 to L-T4 (`to_normal_path` on every OS, the `nt` branch with a patched `os.name`,
  exact error texts, validation edge cases, `interval_ms` is an `int`);
- scriptengine S-T1 to S-T7 (error texts, the credentials block, the default report path, the
  payload keys, the recovered-build text with its CRLF quirk, `_Drain`, the POSIX stand-in).

Equivalent (proposal: exclusion rows; the code is copied, so no pragma):

| Module | Mutants | Why equivalent |
| --- | --- | --- |
| all copied modules | `"utf-8"` -> `"UTF-8"`, `"utf-8-sig"` -> `"UTF-8-SIG"` (harness 23, materializer 2, others) | Python's codec lookup ignores case. |
| harness, conversion, layout, c4cli | upper/lower-case regex text under `re.IGNORECASE` / `(?i)` (harness `generate_native_artifacts` 229, 230, `_rename_in_bodies` 8, `_interface_variables` 7, `_implementation_body` 8, 22, `_last_end_var` 8, `_is_function_source` 7; conversion 38, 63, `_declaration_end` 8, `_strip_property_terminator` 8; layout `_describe_source_file` 23; c4cli `compile` 103, 104) | The pattern ignores case. |
| harness `_rename_in_bodies` 23, `schedule_runner` 18, `_mutated_source` 34; c4cli `classify_mutant_build_errors` 3, 36, `compile` 105 | `False`/`[]` -> `None` | Only ever tested for truth before being set. |
| harness `_rename_in_bodies` 43, 44 | `startswith("END_VAR")` text on the `VAR` line | The line matched `VAR\w*`, so it never starts with `END_VAR`: always `True`. (Redundant code; simplification proposed, not made.) |
| harness `_interface_variables` 13, 16 | `split(":=")[0]`, `split(":=", 2)[0]` | Element 0 is the same for any `maxsplit`. |
| harness `_implementation_body` 11 | `return "XXXX"` | Dead: `re.split` always returns at least one part (uncovered line 590). |
| harness `_with_terminator` 4-8, 16-20, 27-33 | the `itf`, `prg`, `prop` kinds and the error | Dead: called only with `fb` and `meth` (uncovered lines 697-707). |
| harness `_mutated_source` 26, 27 | wider `range` | The extra start positions give slices shorter than the token, which never equal it. |
| c4cli `compile` 36, 43, 49 | `text=None`, `text` dropped, `text=False` | `encoding="utf-8"` is given, which opens the pipes in text mode anyway. |
| c4cli `compile` 40, 47 | `check=None`, `check` dropped | Same as `check=False`. |
| c4cli `compile` 66, 68 | `\n` also when one stream is empty | Adds a line break at an end of the text only; no line changes. |
| results `parse_xunit_statuses` 11, 12, 14, 45, 46, 48, 60, 61, 63; `baseline_targets` 7, 8, 10; `_baseline_failures` 5, 6, 8 | `rsplit("}", 1)[-1]` -> `rsplit("}")`, `split("}", 1)`, `rsplit("}", 2)` | An ElementTree tag holds at most one `}` (a namespace URI with `}` is a parse error). |
| results `parse_xunit_statuses` 28, `baseline_targets` 25, `_baseline_failures` 22 | `classname` default `""` -> `"XXXX"` | Neither suite pattern matches `XXXX`. |
| results `_baseline_failures` 64, 66, 68, 73 | `detail` / `message` defaults | `detail` is never `None` there (the test case has a failure or an error); a `None` message is as falsy as `""`. |
| conversion `_declaration_end` 12 | `return 1` | The body starts with the header line's line break; that one character is whitespace that `strip()` removes. |
| layout `discover_codesys4_project` 6 | `rglob(None)` | On Python 3.12 it also yields the root itself, which ends with `.fbsdev`, never `.iecapp`. |
| layout `_infer_object_metadata` 10 | `lstrip("XX.")` | No object suffix has an `X` after its dot. |
| layout `_infer_parent_object_name` 9 | `==` -> `!=` | The `continue` is the loop's last statement. (Redundant code; simplification proposed.) |
| layout `_task_groups` 141, 143 | `watchdogEnable` default `None` / none | `bool(None) == bool(False)`. |
| scriptengine `_render_template` 9, 10, 12, 13, 14 | the sort of the markers | No marker is a prefix of another, so the order of the alternatives never decides a match. |
| scriptengine `run_campaign_in_project` 73 | `check_baseline=None` | Same as `False`. |
| scriptengine `_Drain._read` 6, 7 | `read(None)`, `read(8193)` | The same text is collected. |

Windows-only branches that the WSL run cannot test (proposal: exclusion rows, or a small
`do_not_mutate` module for the OS calls, or tests with a patched `os.name` where safe):
harness `_copy_library_cache` robocopy branch (13-58, clause H-T15 for Windows tests); layout
`to_extended_path` (2-15, clause L-T2 makes it testable); scriptengine `_kill_tree`'s `taskkill`;
`lock._try_lock`/`_unlock` (`msvcrt`, 22).

### Uncovered lines of the copied modules (brief item 5)

| Line | Kind | Note / clause |
| --- | --- | --- |
| harness 150 | non-Windows branch | `shutil.copytree` of the library cache; runs in WSL; a POSIX test with a `.library-cache` covers it. |
| harness 590 | dead | `re.split` never returns an empty list. |
| harness 697, 701, 704-707 | dead | `_with_terminator` is called only with `fb` and `meth`. |
| scriptengine 265->264 | dead in practice | `Popen` with `PIPE` always has both streams; only a fake process without them reaches it. |
| scriptengine 272->278 | non-Windows branch | `_kill_tree` without `taskkill`; reached by the POSIX stand-in (S-T7). |
| scriptengine 386->388 | effectively unreachable | The coding line is skipped only when line 1 or 2 already declares a coding; line 2 is the error-hook path, which would need a temp folder whose path contains `coding` and `utf-8`. Against the contract's "always added": a quirk to note in the contract. |
| scriptengine 421->424 | dead | `_run_script` appends `--noUI` itself when missing, so the extra arguments are never empty. |
| scriptengine 469 | reachable | Timeout with an error file present: patch `SCRIPT_TIMEOUT_SECONDS`, the stand-in writes the error file and waits. Clause for the tester. |
| scriptengine 492, 496 | reachable | Non-zero exit with an error file with / without content. |
| scriptengine 516-517 | reachable | The stand-in deletes its own script file before exiting. |
| layout 65->71 | non-Windows branch | Clause L-T2. |
| layout 253 | dead | Every source is under the `.iecapp` root, so the loop returns before. |

### Clean-room tests of the triage clauses

The two clean-room testers wrote tests for every clause (995b8dd: L-T1 to L-T4, C-T1, C-T2,
R-T1, R-T2, V-T1 to V-T4; 1b5782b: S-T1 to S-T7, M-T1, M-T2 and the POSIX `#!/bin/sh` stand-in
for `_run_script`; 8709422: H-T1 to H-T15). One finding, S-T6, fixed in 2f7dbb3 ("Changes beyond
§9.0" item 19) with its test in bf86229. Their open questions on the clauses (also in `TODO.md`,
Phase 4 mutation triage; the contracts are unchanged, the tests leave these points unpinned or
take the behaviour as found):

- **L-T3, "same parent" message:** the previous file is printed as an absolute `\\?\` path, the
  second as a relative path. Pin it as is, or make both the same form?
- **L-T3, non-`int` interval or priority:** which reason it gets. In practice it is `invalid
  task fields: <task>` (the type check comes first); the clause does not say so.
- **L-T2, patching `os.name`:** the clause's example patches the global `os.name`, which also
  affects pathlib. The tester replaced the module's `os` with a `SimpleNamespace` instead. The
  clause's wording should say so.
- **H-T3, `<body>`:** undefined for a non-empty implementation. What is copied is the raw text
  between the last `END_VAR` and the terminator, blank lines included.
- **H-T14:** the path form in `schedule_runner`'s `FileNotFoundError` (with the `\\?\` prefix
  on Windows, as `to_extended_path` gives it) is not stated.
- **H-T7, H-T11, H-T12:** discovery rejects a header repeated in a comment (two declarations in
  one file), so the "later header line in a comment" cases are reachable only with sources
  changed after discovery (or a hand-built layout).
- **H-T7:** the variable renaming also touches a comment line before the header (`// a comment`
  becomes `// _mut_a comment` when `a` is an interface variable). A quirk, not in the clause.

### Other findings

- `runner._write_rendered` writes the rendered CoUnit tests without `newline="\n"` (CRLF on
  Windows), against phase 1's "mt4plc writes no CR". Not changed: `TODO.md` (Phase 4 mutation
  triage).
- The Hypothesis deadline flake of phase 5's `test_harness_structure_invariant`: not changed;
  `TODO.md`.
- Commit 457cc92's message names only tests; it also holds the runner simplifications listed
  above (no behaviour change).

### Commits of the triage

- 758041d tests/platforms/codesys: Hypothesis tests at module level, not class methods
- 457cc92 tests/platforms/codesys/runner: kill the runner's surviving mutants
- e967136 config/env: simpler worktree and lookup code; tests for the surviving mutants
- 5a00502 tests/platforms/codesys: lock and tools tests for surviving mutants
- 0cddaa6 platforms/codesys/outcomes: simpler local names and wrapping checks; tests for survivors
- e051c6b docs/contracts/codesys: mutation triage clauses for the clean-room testers
- c5028f1 platforms/codesys: kill the last runner/outcomes survivors
- 911fc8f docs: phase 4 mutation gate section, triage TODO items, S-T7 wording
- (this commit) docs/phase-reports/phase-4: final gates output of the triage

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

Merge and code review:

- 258230a Merge main (phases 3 and 5) into phase-4-runner
- ec17c23 tests/fixtures/codesys_outputs: c4-cli log of the review's warning probe on R6
- 4a93bab platforms/codesys/outcomes: read c4-cli locations without a line-length rule; errors only
- 0e1995f platforms/codesys/harness: redirect helpers in the target's METHODs and PROPERTYs too
- b525a84 platforms/codesys/harness: redirect FB helpers declared with := or as arrays; never silently live
- 99ed92e platforms/codesys/runner: fail runs with missing results; fresh logs; say when waiting for the lock
- 93c6544 platforms/codesys/backend: restore failures and shallow CODESYS paths are ToolFailures, not crashes
- f777c73 platforms/codesys/lock: trust MT4PLC_CODESYS_LOCK_HELD only when its pid really holds the lock
- 7ab68d0 TODO: phase 4 code review items for the author (restart, baseline fault, 3.5 build, timeout, gates)
- (this report) phase 4 report: merge, review fixes, R6 rerun, gates

## After the merge into main (5a11831)

`nox -s tests` on main first failed (18 failed, 6 errors, all R6 copy tests): the main checkout's
R6 fixture held git-ignored c4-cli build folders (`.library-cache/`, `.compileContexts/`) from a
build on the fixture itself. With them moved aside (TODO item):

```text
========== 3416 passed, 4 skipped, 1 deselected in 210.53s (0:03:30) ==========
Required test coverage of 90% reached. Total coverage: 99.22%
9 snapshots passed.
Contracts: 3 kept, 0 broken.
branch coverage per package (gate 95 %): config 99.52 %, app 99.92 %, the others 100 %
gate passed
```

The mutation gate was not rerun on main: only phase 4's `platforms` changed since run 7, by tests
alone (`work_root`, S-T8 to S-T10), which can only raise its score.
