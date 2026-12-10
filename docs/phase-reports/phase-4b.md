# Phase 4b: object kinds, one-harness `check`, run time, runtime faults, PLC restart

Branch `phase-4b-codesys` (from `main` bdec3aa). Work package A of the checkpoint 3-5 answers
(`TODO.md`, Decided 2026-12-10, "Phase 4"), with plan §3.1, §3.3, §3.3a, §3.3b, §4, §5 row 4, §6
and §9.0. New code has its own tests (§6.0); the copied modules changed here (`plcservice.py`,
`scriptengine.py` and its run template) have new contract clauses for the clean-room tester and no
tests of mine.

Only single CODESYS runs were made (two c4-cli builds of the new fixture). The approved acceptance
batch is handed to the codesys-runner (commands under "Acceptance batch").

## What was built

1. **Object kinds** (`platforms/codesys/project.py`). The application's files are checked against
   an allow-list:
   - POUs `*.fb.st`, `*.fn.st`, `*.prg.st`, with their METHODs `*.meth.st` and PROPERTYs
     `*.prop.st` in the POU's `^` folder;
   - interfaces `*.itf`, with `*.meth` and `*.prop` in the interface's `^` folder;
   - DUTs `*.alias`, `*.struct`, `*.enum`, `*.union`; GVLs `*.gvl`;
   - `Libraries.json`, `Libraries.lock.json`, `TaskConfiguration.json` in the application folder.

   Every listed file is in the source hash and in the build copies. DUTs and GVLs are what
   `Project.declarations()` returns (path order; interfaces are not declarations). None of them
   is mutated: only POUs (and their children) are mutation sources, as before. Caches and build
   output (dot folders, `*.compileinfo`, ...) are skipped as before. A project holding any other
   file in the application (an ACTION, a `^` folder under a DUT, a `^` folder whose owner is
   missing, nested `^` folders, any other suffix) is refused with `PlatformNotSupported`
   (exit 5, the matiec path), naming every such object in path order and listing the supported
   kinds:
   `<path> holds objects of a kind mt4plc does not support: Application.iecapp^/... (supported:
   POUs *.fb.st, ...)`. `init`, `check` and every command that opens the project refuse it.
2. **SampleObjects fixture** (`tests/fixtures/reference/SampleObjects/`, `SOURCE.md`). The
   author's `SampleProject.fbsdev` from c4-ws, sources only, renamed folder; the near-empty
   sources filled with a GVL (3 variables, in its `NAMESPACE`), an enum (3 members), a structure
   (3 fields), a union (2 fields), the saved alias, and `sampleFB` / `PLC_PRG` using all of them
   with ROR, LCR and AOR candidates. Built with c4-cli on a copy outside `tests/fixtures`
   (`tools/smoke/build_sample_objects.py`): 0 errors, 0 warnings (CODESYS runs, row 2).
3. **`check` runs one harness for all targets** (`Runner.check` protocol change).
   `Runner.check(suites, project, *, baseline=True)` takes the `Suite` of every target.
   `app.check` renders or resolves each target's tests, then makes one runner call (one stage
   `check`) and stamps the record with the sources, the config, the plans and the time;
   `merge_checks` is gone. The CODESYS runner builds one harness with every suite and no mutants
   (one `MUT_RUNNER`, suites `T1`, `T2`, ... in target order, as in a run), compiles, materializes
   and builds it once, restarts the PLC once and runs the baseline once (60 s). The record has
   `baseline_ok = True` when every suite passed, else `False`, with one message
   `<TestFB>: <failed tests>` per failing suite, in target order. The lock label names every
   target (`mt4plc check FB_Valve FB_Pump`). The fake runner checks every suite in one call.
   `run --target` (§3.3a recheck) is unchanged: it never used `check`.
4. **A faulting baseline in `check`** is `baseline_ok = False` with the fault as the message
   (`the PLC application went into the exception state (OperatingState 4129): Value cannot be
   null.; see <messages log>`); `app.check` records it and exits 3 (`BaselineFailed`).
5. **`run --timeout`** bounds the PLC run: the runner passes `ceil(--timeout)` seconds (60 without
   it) to the backend, which passes them to the copied run job (`run_seconds`, below). `app.run`
   refuses a value that is not a positive finite number (`UsageError`, exit 2). The CLI help says
   what it bounds. Every CODESYS path passes it through, so there is no "not passed through"
   warning; the fake platform has no PLC run and ignores it. `check` keeps 60 s (TODO).
6. **Runtime faults during `run`**: the `ToolFailure` (exit 4) now names the state
   (`the PLC application went into the exception state (OperatingState N)` when bit 32 of the
   recorded state is set, `the PLC stopped on a runtime fault (OperatingState N)` otherwise, and
   without the number when none was recorded), the job's error text, then how to exclude the
   faulting mutant:
   - one mutant ran: `mutant <id> causes it; exclude it with ``mt4plc mutants exclude <id>
     --reason "PLC runtime fault"```;
   - several: `one of the <n> mutants in this run causes it; find it with runs of single mutants
     (``mt4plc run --mutant ID``), then exclude it with ...`;
   - none (all were compile errors): the unmutated tests fault, `mt4plc check`.
   Mutants that are compile errors are not counted. The logs are kept in the run's work folder as
   before, and the message names the messages log there. No bisection (decided).
7. **PLC restart** (`plcservice.py`, review L3): a restart must go through `STOPPED`; otherwise
   `ToolFailure` right after the stop phase, before any start, with the "needs
   MT4PLC_PLC_SYSTRAY" text when `sc.exe stop` failed and no systray binary is usable.
   `plcservice.py` left `[tool.mutmut] do_not_mutate`.
8. **New-code equivalents**: `# pragma: no mutate` with a reason on the runner's `_original`
   folder argument (failed-compile path) and on the outcomes `diagnostics` while condition, with
   rows 14 and 15 in `docs/mutation-exclusions.md`. `runner._tool_backend` moved to
   `backend.tool_backend` (no cover, with `ToolBackend`); `CodesysRunner`'s backend factory is
   now a required argument.

## Copied files (§9.0)

None copied in this phase. Changed copied modules: `plcservice.py`, `scriptengine.py`,
`templates/run_campaign_script.py.tmpl` (below).

## Changes beyond §9.0, with reasons

Numbered after phase 4's 19.

20. **`plcservice.py`: a restart must go through STOPPED** (author decision 2026-12-10, review
    L3). Before, a stop denied to a non-admin user left the service `RUNNING`, the start found it
    running, and the restart returned `True`: the run went on against a PLC that was never
    restarted. Now the stop phase must see `STOPPED`, else `ToolFailure` with the status and, for
    a failed `sc.exe stop` without a usable systray, the `MT4PLC_PLC_SYSTRAY` hint. Contract
    P-4b1 to P-4b3. The 7 clean-room cases that encode the old behaviour are strict `xfail` in
    `tests/unit/platforms/codesys/conftest.py` (provisional, until the tester realigns them).
21. **`scriptengine.py` and the run template: the run time** (author decision 2026-12-10,
    `run --timeout`). The template's test loop was a fixed `range(60)`; it is
    `range(__RUN_SECONDS__)`, from `build_run_campaign_script(run_seconds=60)` (a positive `int`,
    else `ValueError`). `run_campaign_in_project(run_seconds=60)` passes it on and, for a run
    longer than 60 s, gives `_run_script` (new keyword `timeout_seconds`) that much more than
    `SCRIPT_TIMEOUT_SECONDS`; with the default it calls `_run_script` exactly as before (so the
    clean-room cases that fake `_run_script` stay valid). New constant `DEFAULT_RUN_SECONDS = 60`.
    Contract S-4b1 to S-4b4.

## Interfaces changed

- **`Runner.check(suites: Sequence[Suite], project: Project, *, baseline: bool = True) ->
  CheckRecord`** (was `check(target, tests, project, *, baseline=True)`): one call for every
  target. `baseline_ok` is `True` when every suite passed, `False` when one failed, `None` when no
  baseline ran. Implemented by the CODESYS runner and the fake platform; the contract test
  `test_one_check_covers_every_target` covers both (the CODESYS case is `pytest -m codesys`).
- `app.check`: one stage `check` (was one stage `check <FB>` per target); `merge_checks` removed;
  the record is the runner's, with `source_hash`, `started_at`, `config_hash` and `plan_ids` set
  by the app.
- `runner.Backend.execute(project35, result, messages, run_s: int)` (new `run_s`);
  `runner.run_seconds(timeout_s) -> int`; `runner.DEFAULT_RUN_S`.
- `CodesysRunner(backend, *, environ=None, lock=None, clock=...)`: `backend` is required;
  `backend.tool_backend` is the real factory (`platforms/codesys/__init__.py`).
- `scriptengine`: `build_run_campaign_script(..., run_seconds=60)`,
  `run_campaign_in_project(..., run_seconds=60)`, `_run_script(..., timeout_seconds=None)`,
  `DEFAULT_RUN_SECONDS`.
- `project.py`: `DECLARATION_SUFFIXES`, `INTERFACE_SUFFIX`, `INTERFACE_CHILD_SUFFIXES`,
  `SUPPORTED` (the old `SOURCE_SUFFIXES` is gone); `open_project` raises `PlatformNotSupported`
  for an object of unknown kind.
- CLI: `run --timeout` has a help text; `run --timeout 0` (or negative, `nan`, `inf`) exits 2.
- `pyproject.toml`: `[tool.mutmut] do_not_mutate` no longer lists `plcservice.py`.
- `docs/mutation-exclusions.md`: rows 14 and 15.
- New smoke scripts (run only under the lock): `tools/smoke/build_sample_objects.py`,
  `tools/smoke/plc_restart.py`.

## Contract clauses for the clean-room tester

- `docs/contracts/codesys-plcservice.md`, "Phase 4b changes": **P-4b1** (a restart must go
  through STOPPED), **P-4b2** (the exact message and when its suffix appears), **P-4b3** (the
  unchanged parts: systray usable = set and exists; final status decides; a failed start is
  `False`), the mutation scope, and the 7 superseded cases (xfail in the conftest).
- `docs/contracts/codesys-scriptengine.md`, "Phase 4b changes": **S-4b1** (`run_seconds` in the
  script, its validation), **S-4b2** (`DEFAULT_RUN_SECONDS`), **S-4b3** (`run_campaign_in_project`
  passes it on; `_run_script` call unchanged at the default, `timeout_seconds` added above it),
  **S-4b4** (`_run_script`'s `timeout_seconds` and its message).

## CODESYS runs

Single runs, one at a time, under `tools/codesys_lock.py` (2026-12-10). The scratch copies were
in `C:\p4b_*` and removed by the script; the fixture was never built in place.

| # | Project | What | Duration | Result |
|---|---|---|---|---|
| 1 | SampleObjects copy (`C:\p4b_xmtmez3m`) | `tools/smoke/build_sample_objects.py`: c4-cli library restore + compile | 65.2 s | exit 1: 10 errors (the enum written `TYPE x : INT (...)`; the GVL variable `limit`, read as `LIMIT`) |
| 2 | SampleObjects copy (`C:\p4b_bne4xbdu`) | same, after the two source fixes | 32.0 s | exit 0: `Build complete -- 0 errors, 0 warnings` |

## Acceptance batch (for the codesys-runner)

Approved by the author (`TODO.md`, Decided 2026-12-10, "CODESYS batch approved for phase 4b").
Not run by the builder. One at a time, from this worktree, each under the lock; `init` and
`mutants generate` need no lock. Sessions go to the fixture folders' `.mt4plc/` (git-ignored);
move them out afterwards (as in phase 4), so the fixtures hold no `.mt4plc/` and no build
leftovers.

`R6`, `R1`, `R3` below stand for `tests/fixtures/reference/R6_handmade/mt4plc.toml`,
`tests/fixtures/reference/R1_g4ltl_ex4/mt4plc.toml` and
`tests/fixtures/reference/R3_ft_avg/mt4plc.toml` (write the paths out in the commands).

1. **`check` on R6 with one harness.**

   ```
   uv run mt4plc init --config R6
   python tools/codesys_lock.py run --label 'phase4b acceptance check R6' -- uv run mt4plc check --json --config R6
   ```

   Expected: exit 0, `baseline_ok: true`, `timings_s` with `compile`, `build`, `harness`,
   `restart`, `baseline` (one value each); stderr shows one stage `check` (not one per target);
   one harness folder (`t<10 hex>`) under the check's work folder, whose `MUT_RUNNER.prg.st` has
   `fbTestSuiteReal_T1 : TS_Valve_Shadow;` and `fbTestSuiteReal_T2 : TS_Pump_Shadow;`.
   Phase 4 took 714-937 s with two baseline runs; one PLC run fewer should save about 5 min.
2. **`run` on R6 with `--timeout`.**

   ```
   uv run mt4plc mutants generate --config R6
   python tools/codesys_lock.py run --label 'phase4b acceptance run R6 timeout 90' -- uv run mt4plc run --timeout 90 --config R6
   ```

   Expected: exit 0, 22 dead, 6 live, 1 compile_error, equal to `expected.toml`; the `execute`
   stage about 30 s longer than in phase 4 (138-153 s), because the PLC runs 90 s instead of 60.
3. **`check` and `run` on R1** (regression).

   ```
   uv run mt4plc init --config R1
   python tools/codesys_lock.py run --label 'phase4b acceptance check R1' -- uv run mt4plc check --config R1
   uv run mt4plc mutants generate --config R1
   python tools/codesys_lock.py run --label 'phase4b acceptance run R1' -- uv run mt4plc run --config R1
   ```

   Expected: both exit 0; 26 dead, 55 live, equal to `expected.toml` (phase 4 acceptance).
4. **`check` and `run` on R3** (regression, and the new fault message).

   ```
   uv run mt4plc init --config R3
   python tools/codesys_lock.py run --label 'phase4b acceptance check R3' -- uv run mt4plc check --config R3
   uv run mt4plc mutants generate --config R3
   python tools/codesys_lock.py run --label 'phase4b acceptance run R3' -- uv run mt4plc run --config R3
   ```

   Expected: `check` exit 0. `run` exit 4 (DELAY line 22's two mutants fault, phase 4 rows
   15-18), now with the message `the PLC application went into the exception state
   (OperatingState <n>): <error>; one of the 23 mutants in this run causes it; find it with runs
   of single mutants (`mt4plc run --mutant ID`), then exclude it with `mt4plc mutants exclude ID
   --reason "PLC runtime fault"`; see <workdir>\codesys_messages.log` (or "the PLC stopped on a
   runtime fault" if bit 32 is not set; record which). Then, to get the regression numbers:

   ```
   uv run mt4plc mutants exclude m_ed43670a --reason "PLC runtime fault" --config R3
   uv run mt4plc mutants exclude m_d37809b2 --reason "PLC runtime fault" --config R3
   python tools/codesys_lock.py run --label 'phase4b acceptance run R3 without faults' -- uv run mt4plc run --config R3
   ```

   Expected: exit 0, 14 dead, 7 live (phase 4 row 16).
5. **A baseline fault in `check`.** A scratch copy of R3 inside the git-ignored `build/` (so the
   `.env` lookup still finds the repository root) with DELAY line 22 changed as in mutant
   `m_ed43670a` (`- 1` -> `+ 1`, indexing `buf` out of range):

   ```
   python -c "import shutil; shutil.copytree('tests/fixtures/reference/R3_ft_avg', 'build/p4b_fault', ignore=shutil.ignore_patterns('.mt4plc', 'plcverif'))"
   sed -i 's/stop := LIMIT(0,N,32) - 1;/stop := LIMIT(0,N,32) + 1;/' "build/p4b_fault/human_plcbead_FT_AVG_enhanced.fbsdev/Application.iecapp^/DELAY.fb.st"
   grep -n "LIMIT(0,N,32) + 1" "build/p4b_fault/human_plcbead_FT_AVG_enhanced.fbsdev/Application.iecapp^/DELAY.fb.st"
   uv run mt4plc init --config build/p4b_fault/mt4plc.toml
   python tools/codesys_lock.py run --label 'phase4b acceptance baseline fault R3 copy' -- uv run mt4plc check --config build/p4b_fault/mt4plc.toml
   ```

   Expected: `grep` prints line 22; `check` exits 3 with `the unmutated tests failed: the PLC
   application went into the exception state (OperatingState <n>): <error>; see <log>`; the
   session (`build/p4b_fault/.mt4plc/session.json`) holds the check with `"baseline_ok": false`
   and that message. If the PLC does not fault here, record what happened (it faulted as a
   mutant in phase 4).
6. **The PLC restart** (contract P-4b1, with the machine's settings):

   ```
   python tools/codesys_lock.py run --label 'phase4b PLC restart' -- uv run python tools/smoke/plc_restart.py
   ```

   Expected: exit 0, a line `Status after stop attempt: STOPPED`, `RESULT: OK`. Record whether
   `MT4PLC_PLC_SYSTRAY` is set (the script prints `systray set: True|False`). Exit 1 with the
   P-4b2 message is the new behaviour when the service cannot be stopped; record it as found.
7. **c4-cli build of the SampleObjects fixture** (done once by the builder, row 2; repeat it to
   confirm on the merged tree):

   ```
   python tools/codesys_lock.py run --label 'phase4b acceptance SampleObjects c4-cli build' -- uv run python tools/smoke/build_sample_objects.py
   ```

   Expected: exit 0, `Build complete -- 0 errors, 0 warnings`, `RESULT: OK`.

Optional (a second R6 check; only if wanted): the contract case `pytest -m codesys
tests/contract/test_platform_contract.py -k one_check_covers_every_target`, under the lock.

Afterwards: move the sessions out of the fixtures (`tests/fixtures/reference/R1_g4ltl_ex4/.mt4plc`,
`R3_ft_avg/.mt4plc`, `R6_handmade/.mt4plc`) to `build/phase4b-acceptance-sessions/`, and check
that `git status --ignored tests/fixtures` shows no build leftovers (`.library-cache`,
`.compileContexts`, ...; TODO "Build leftovers in a fixture").

## Tests written (§6.0)

New code only. Expected values from the decisions, the recorded R5 fault log, R6's sources and
hand counts.

- `tests/unit/platforms/codesys/test_project.py`: the refusal per unknown kind (13 cases) and its
  exact message, several unknown objects in path order, interfaces / DUTs / GVLs read but not
  POUs, the hash over an interface's children, `declarations()` in path order, and the
  SampleObjects fixture (POUs, declarations read off the files, hash per declaration, `sampleFB`'s
  interface over the declared types, candidates counted by hand).
- `tests/unit/platforms/codesys/test_runner.py`: one harness for both R6 targets (steps,
  `MUT_RUNNER` text, timings, run time 60), failing baselines named per target in target order,
  the lock label, separate harness folders per target set, a faulting baseline as
  `baseline_ok=False` (recorded R5 log), the fault message per recorded state (8 cases), with no
  mutant left, counting only mutants that ran, an `OperatingState` without `RUNTIME ERROR`, a run
  without a messages log, `run_seconds` and its pass-through (6 cases); the existing cases moved
  to the new protocol. `runner.py` is at 100 % branch coverage.
- `tests/unit/app/test_usecases.py`: one runner call with both suites, the record stamped by the
  app, both baselines failing, `--timeout` validation (4 cases); `merge_checks` tests removed.
- `tests/unit/cli/test_cli.py`: exit 5 for an object of unknown kind, `run --timeout 0` exits 2.
- `tests/contract/test_platform_contract.py`: `test_one_check_covers_every_target`.
- `tests/platforms/fake.py`: the fake runner's check takes the suites.

No test of a copied module was written. The clean-room tests of `plcservice.py` that encode the
old restart are strict `xfail` (above). Not covered until the tester writes S-4b1 and S-4b3:
`scriptengine.py` line 138 (the `run_seconds` refusal) and line 650 (the longer limit); the
`plcservice.py` change is covered by the existing clean-room cases (no line missing).

## Open questions (added to `TODO.md`, Phase 4b)

- GVLs and DUTs other than aliases are not materialized in the CODESYS 3.5 project (copied
  layout), so `check` on a project whose POUs use them will fail at the 3.5 build (provisional:
  as copied; recommendation: extend the materializer).
- `check` has no `--timeout` (its baseline runs 60 s).
- SampleObjects source forms: the enum and struct headers the author saved vs. what c4-cli takes.
- The GVL text in `declarations()` keeps `NAMESPACE` and attributes (for work package C).
- Flaky clean-room process tests under load (`TestKillingTheTree`,
  `test_a_timeout_kills_only_the_started_process_tree`).

Checked off: object suffixes (two items), ACTIONs, R5 runtime faults, runtime faults, `run
--timeout`, one baseline per target, the denied PLC restart, `check` with a baseline fault; gate
scope (1) and (3) noted as done.

## Commits

In order, on `phase-4b-codesys` from `main` bdec3aa (each passed the pre-commit hooks, the
unit tests included):

- 5e66d36 platforms/codesys: tool_backend moves to backend.py; equivalents 14-15 get pragmas and
  rows (item 8)
- c2b6c30 platforms/codesys/plcservice: a restart must go through STOPPED; plcservice is mutated
  (item 7; change 20; P-4b1 to P-4b3)
- 3dd167a tests/fixtures/reference/SampleObjects: the author's sample project, sources only,
  filled in (item 2)
- ed6e2ff platforms/codesys/project: an allow-list of object kinds; GVLs and DUTs are read,
  unknown kinds exit 5 (items 1 and 2)
- 83e44bd platforms/codesys/scriptengine: the run job takes its run time (run --timeout)
  (item 5; change 21; S-4b1 to S-4b4)
- f0e8965 platforms: check runs one harness for all targets; baseline faults, run time and fault
  advice (items 3 to 6)
- 5a4e09e tests/unit/platforms/codesys/test_runner: a run without a messages log has no fault
- 7d41049 TODO: phase 4b items checked off; new questions on GVL/DUT builds, check's run time,
  fixtures (item 9)
- this report, with `tools/smoke/plc_restart.py` for the acceptance batch

Hook runs: three commit attempts failed on one flaky clean-room process test each
(`TestKillingTheTree::test_a_taskkill_that_cannot_start_leaves_run_script_as_an_os_error`,
`test_a_timeout_kills_only_the_started_process_tree`, and one `test_scriptengine.py` case not
noted; each passes alone; TODO) and were retried unchanged; one failed because an untracked
`conftest.py` (item 7) applied while the hook had stashed `plcservice.py`, and was redone with
consistent staging. No hook was skipped.

## `nox -s tests`

At 7d41049 (everything but this report and `tools/smoke/plc_restart.py`, which no test
imports), 2026-12-10. The 2 deselected cases are the `codesys`-marked contract cases (real tools).

```
nox > Running session tests
nox > Reusing existing virtual environment at .nox\tests.
nox > uv sync --frozen --group dev
Checked 26 packages in 6ms
nox > python tools/check_pragmas.py
nox > lint-imports 
=============
Import Linter
=============


---------
Contracts
---------

Analyzed 75 files, 208 dependencies.
------------------------------------

Nothing outside platforms/codesys/ imports from it KEPT
app/ does not import cli/ KEPT
model/ is the pure bottom layer KEPT

Contracts: 3 kept, 0 broken.
nox > pytest --cov=mt4plc --cov-branch --cov-report=term-missing:skip-covered '--cov-report=json:<worktree>\build\coverage.json' --cov-fail-under=90
[... test progress lines ...]
______________ coverage: platform win32, python 3.12.14-final-0 _______________

Name                                           Stmts   Miss Branch BrPart  Cover   Missing
------------------------------------------------------------------------------------------
src\mt4plc\__main__.py                             2      2      0      0     0%   3-5
src\mt4plc\app\reporting.py                       27      0     10      1    97%   37->35
src\mt4plc\cli\main.py                           235      3     36      1    99%   391->393, 400-401, 413
src\mt4plc\config\env.py                          98      2     30      0    98%   77-78
src\mt4plc\platforms\codesys\harness.py          345      7    124      5    97%   150, 590, 697, 701, 704-707
src\mt4plc\platforms\codesys\layout.py           216      1     82      1    99%   253
src\mt4plc\platforms\codesys\outcomes.py         157      1     54      1    99%   168
src\mt4plc\platforms\codesys\scriptengine.py     250      4     92      7    97%   138, 305->311, 416->418, 453->456, 516, 520, 650
src\mt4plc\sysinfo.py                             61     14     18      5    76%   18, 51, 55-61, 83-86, 106
------------------------------------------------------------------------------------------
TOTAL                                           5551     34   1596     21    99%

61 files skipped due to complete coverage.
Coverage JSON written to file <worktree>\build\coverage.json
Required test coverage of 90% reached. Total coverage: 99.20%
--------------------------- snapshot report summary ---------------------------
9 snapshots passed.
=========================== short test summary info ===========================
SKIPPED [1] tests\unit\app\test_runlock.py:289: an open file cannot be removed on Windows
SKIPPED [1] tests\unit\platforms\codesys\test_layout.py:879: elsewhere the path is returned as it is
SKIPPED [1] tests\unit\platforms\codesys\test_scriptengine_triage.py:549: the POSIX stand-in
SKIPPED [1] tests\unit\platforms\codesys\test_scriptengine_triage.py:554: the POSIX stand-in
XFAIL tests/unit/platforms/codesys/test_plcservice.py::TestRestart::test_a_service_in_another_state_gets_a_stop_first[START_PENDING] - superseded by contract clause P-4b1 (phase 4b); the tester realigns it
XFAIL tests/unit/platforms/codesys/test_plcservice.py::TestFailedRestart::test_a_stop_that_never_completes_gives_false_after_the_timeouts - superseded by contract clause P-4b1 (phase 4b); the tester realigns it
XFAIL tests/unit/platforms/codesys/test_plcservice.py::TestFailedRestart::test_the_final_status_alone_decides_even_if_the_stop_was_denied - superseded by contract clause P-4b1 (phase 4b); the tester realigns it
XFAIL tests/unit/platforms/codesys/test_plcservice.py::TestCommandsThatCannotRun::test_quirk_the_result_is_true_when_the_service_is_still_running - superseded by contract clause P-4b1 (phase 4b); the tester realigns it
XFAIL tests/unit/platforms/codesys/test_plcservice.py::TestFinalStatus::test_a_failing_status_query_gives_false_without_raising - superseded by contract clause P-4b1 (phase 4b); the tester realigns it
XFAIL tests/unit/platforms/codesys/test_plcservice.py::TestFinalStatus::test_the_commands_still_run_when_the_status_is_unknown - superseded by contract clause P-4b1 (phase 4b); the tester realigns it
XFAIL tests/unit/platforms/codesys/test_plcservice.py::TestFinalStatus::test_each_polling_phase_has_its_own_timeout - superseded by contract clause P-4b1 (phase 4b); the tester realigns it
==== 3470 passed, 4 skipped, 2 deselected, 7 xfailed in 345.89s (0:05:45) =====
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
nox > Session tests was successful in 6 minutes.
```
