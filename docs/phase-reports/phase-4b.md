# Phase 4b: object kinds, one-harness `check`, run time, runtime faults, PLC restart

Branch `phase-4b-codesys` (from `main` bdec3aa). Work package A of the checkpoint 3-5 answers
(`TODO.md`, Decided 2026-12-10, "Phase 4"), with plan §3.1, §3.3, §3.3a, §3.3b, §4, §5 row 4, §6
and §9.0. New code has its own tests (§6.0); the copied modules changed here (`plcservice.py`,
`scriptengine.py` and its run template) have new contract clauses for the clean-room tester and no
tests of mine.

Only single CODESYS runs were made (c4-cli builds: two of the new fixture in round 1; in round 2
one of the author's unchanged project and three of fixture variants). The approved acceptance batch
is handed to the codesys-runner (commands under "Acceptance batch"); it runs after work package B
is merged.

Round 2 (the author's answers of 2026-12-10/11) is in its own section below; the sections after it
are updated to the state after round 2.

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
   warning; the fake platform has no PLC run and ignores it. Round 2 adds `check --timeout`
   (below).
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
8. **New-code equivalents**: round 1 put `# pragma: no mutate` with a reason on the runner's
   `_original` folder argument (failed-compile path) and on the outcomes `diagnostics` while
   condition, with rows 14 and 15 in `docs/mutation-exclusions.md`; round 2 removed both (the
   author's pragma rule; below). `runner._tool_backend` moved to `backend.tool_backend` (no
   cover, with `ToolBackend`); `CodesysRunner`'s backend factory is now a required argument.

## Round 2: the author's answers (2026-12-10/11)

On top of the clean-room tester's commits 04417b3 (S-4b1 to S-4b4) and 75894a2 (P-4b1 to P-4b3;
the 7 superseded cases realigned, the xfail `conftest.py` deleted).

1. **GVLs and non-alias DUTs: refused at `check` and `run`.** `runner.refuse_unbuilt(project)`
   raises `PlatformNotSupported` (exit 5) when the project holds a `*.gvl`, `*.enum`, `*.struct`
   or `*.union` object (case-insensitive; `NOT_BUILT`). `CodesysRunner.check` calls it first,
   before the lock and before any tool (the backend factory is not even called, so the refusal
   needs no `MT4PLC_*` tool settings); `prepare` calls it after `require_check`. The message:
   `<root> holds objects that the CODESYS 3.5 build does not carry yet: <paths, in path order>
   (GVLs *.gvl and DUTs *.enum, *.struct, *.union); check and run refuse such a project for now,
   reading it and `mutants generate` do not`. An alias is carried and not refused. Reading, the
   source hash, `declarations()` and `init` are unchanged. Found while testing it: `mutants
   generate` needs a passed check, so it cannot run on such a project either (TODO, provisional:
   as is). The later fix (layout, conversion, materialize template) is a TODO item.
2. **`check --timeout SECONDS`**, same meaning and default (60 s) as `run --timeout`: it bounds
   the baseline PLC run. `Runner.check(..., timeout_s=None)`; the CODESYS runner gives
   `run_seconds(timeout_s)` (`ceil`, 60 without) to the baseline's `Backend.execute`; the fake
   ignores it. `app.check` and `app.run` share `app.check.require_timeout` (a value that is not a
   positive finite number is a `UsageError`, exit 2), checked before the project is opened. A
   reused (cached) check is not run again, whatever the timeout.
3. **Pragma audit (rows 14-15) under the author's rule.** mutmut 3.10's visitor (read in the WSL
   mutation venv, `mutmut/mutation/file_mutation.py`) skips every node that starts on a pragma
   line and also drops a mutant of an enclosing node that removes a child starting there
   (`_removes_ignored_code`). So:
   - row 14's pragma (the `folder,` line inside `original = _Original(...)`) also hid
     `original = None` (the whole call is removed) and the dropped `folder` argument. Both are
     killed (`None.ok`, a missing argument) by `test_check_reports_c4cli_errors_without_building`
     and the other failed-compile cases. The pragma and the row are gone.
   - row 15's pragma (`while index < len(lines):`) also hid `len(lines)` -> `len(None)` and
     `len()`, both `TypeError`s in every `diagnostics` call. The pragma and the row are gone.

   **Survivors left on purpose** (expected to survive the next `nox -s mutate`; not excluded):
   - `platforms/codesys/runner.py` `CodesysRunner._original`, `_Original(folder, False, ...)` ->
     `_Original(None, False, ...)` on the path where the original does not compile:
     `_Original.folder` is read only by `_baseline`, and `check` calls `_baseline` only when
     `original.ok`; a cached failed original is never read either. No input tells them apart.
   - `platforms/codesys/outcomes.py` `diagnostics`, `while index < len(lines)` -> `<=`: at
     `index == len(lines)` the extra pass finds no location (`_locations` does not start its
     loop), appends nothing and only increments `index`. Every output is the same.
4. **The c4-cli enum finding** (CODESYS runs 3-6). The author's unchanged project (sources only)
   builds with 0 errors. It does so only because nothing there refers to the enumeration or the
   structure: with them used, c4-cli rejects the IDE's forms, both the filled ones and the
   author's own one-member enum file (`TYPE sampleEnumeration : INT ( enum_member := 0 );` is read
   as a subrange of `INT`: "Border 'enum_member := 0' of array is no constant value"; `TYPE
   sampleStructure : INT STRUCT ...`: "':= or ;' expected instead of 'STRUCT'"). So c4-cli and the
   IDE disagree; the fixture keeps the usual forms (round 1), which c4-cli builds. The 10 errors of
   round 1's first build were: 5 in the enum file (its form), 3 follow-on errors where `PLC_PRG`
   uses the enum, and 2 from the GVL variable `limit`. `SOURCE.md` and `TODO.md` say so.
5. **Contract wording** (from the tester): P-4b1 now says that only the polls count (a `STOPPED`
   seen only by the extra query after the polling still raises, with `(status STOPPED)`); P-4b2
   says that a systray binary that exists but cannot be run (`OSError`) still counts as usable,
   so there is no suffix; S-4b3 says that `SCRIPT_TIMEOUT_SECONDS` is looked up on the instance
   at call time (an instance attribute wins, else the class attribute as it is then). The
   superseded-cases note points to the tester's commit 75894a2.
6. **`TODO.md`**: the four decisions under "Decided" (2026-12-10/11, with rows 53-55 kept under
   the earlier decision on Windows-only branches); the phase 4b items rewritten (refusal done,
   the later 3.5 fix, `generate` on a refused project, `check --timeout` done, the source forms
   answered).

## Code review (round 3)

Five findings, fixed on f0def67 (after the main merge, the triager's commits and the acceptance
batch), one commit per finding. No CODESYS run was made in this round; the coordinator re-checks
after the fixes. Tests of new code were written with hand-worked expected values; the copied
`plcservice.py` change has a contract clause for the clean-room tester and no test of mine.

1. **`verify` on a project with GVLs or non-alias DUTs** (provisional). `declarations()` returns
   the GVL/enum/struct/union texts as stored and PLCverif's source set would take them as they
   are. `verify` now asks the platform first, through a new provisional hook
   `Platform.refuse_unsupported(project)` (default `base.refuses_nothing`; codesys:
   `runner.refuse_unbuilt`, which now takes any `Project` and raises `TypeError` for a
   non-CODESYS one): exit 5 with the same message as `check` and `run`, which now reads "check,
   run and verify refuse such a project for now". `declarations()` is unchanged. TODO item.
   Tests: the codesys hook (refusal with the exact message, an alias passes, `TypeError` for a
   fake project), `verify` with a refusing fake platform (exit 5, PLCverif never called, no
   analysis recorded), the default hook, and the CLI (`verify plcverif` on R6 plus a `.struct`
   exits 5 without the PLCverif settings).
2. **`plcservice.py`: the status after the polling counts** (copied code, change 22 below;
   contract clause **P-4b4**). `stopped = stopped or st == "STOPPED"` after the "Status after
   stop attempt" query. P-4b1's sentence "only the polls count" is marked superseded. The
   existing clean-room tests pass unchanged (none exercised that case).
3. **A suite without a result names `--timeout`**. The 60 s default and the one harness stay.
   `evaluate()` lists the test FBs whose baseline suite has no result
   (`Evaluation.no_baseline`, `outcomes.NO_BASELINE_RESULT`). In `check`, such a suite's message
   is `<TS>: no result for the unmutated tests within <n> s; if the tests need longer, raise it
   with `mt4plc check --timeout SECONDS``. In `run`, a report that lacks a mutant suite or a
   baseline suite fails as incomplete (`ToolFailure`, exit 4) with `... the run cannot be
   completed within <n> s; if the tests need longer, raise it with `mt4plc run --timeout
   SECONDS`; see <report>`. Behaviour change: a missing baseline suite in a run used to give
   `baseline=False` and so "the unmutated tests failed" (exit 3); a missing result is not a
   failure, so it is now the incomplete-run failure. Tests: the check message with the rounded
   timeout, a failing suite next to an unfinished one, a run with a missing baseline suite, a run
   missing both, and `no_baseline` in target order, once per test FB.
4. **OS and version-control files** (provisional). Files and folders whose name starts with
   `.` and `Thumbs.db` / `desktop.ini` (case-insensitive) are skipped again: not refused, not
   read, not hashed. The allow-list cases `.fb.st` and `.gvl` moved from "refused" to "skipped".
   TODO item for the author. Tests: 11 skipped names (hash, files and declarations unchanged) and
   two near misses (`Thumbs.db.txt`, `xdesktop.ini`) still refused.
5. **Only the exception state is a runtime fault.** The run job writes `RUNTIME ERROR` also for an
   online call that timed out in any nonzero state. The state is in the same messages file, on
   the job's own `OperatingState: <n>` line, as a number (recorded: 4129), so the run template is
   unchanged. `_runtime_fault` now returns a fault only when bit 32 (0x20) of that state is set;
   any other state raises `ToolFailure("the PLC did not answer in time (OperatingState <n>):
   <detail>; this is not caused by the tests or a mutant; run again; see <log>")`, in `check`
   (no baseline result is recorded) and in `run` (no exclude advice). A missing or non-numeric
   state raises a `ToolFailure` that blames no one either (provisional; TODO item). Tests:
   five states without bit 32 (4097, 1, 64, 4063, 0) in a run, three without a readable state,
   both cases in `check`; the earlier cases for states without bit 32 were changed from
   "the PLC stopped on a runtime fault" to these failures.

Commits (each passed the pre-commit hooks, unit tests included):

- 6bbbcf6 platforms/codesys/project: skip dot-files, Thumbs.db and desktop.ini (finding 4)
- 1af60a1 verify refuses GVLs and non-alias DUTs like check and run (finding 1)
- 4b78dad platforms/codesys/plcservice: STOPPED in the status after the polling counts
  (finding 2; change 22; P-4b4)
- ffb95d1 platforms/codesys: a suite without a result names --timeout (finding 3)
- 5834013 platforms/codesys/runner: only the exception state is a runtime fault (finding 5)
- this section

`nox -s tests` at 5834013 (2026-12-11): 3828 passed, 4 skipped, 2 deselected (the `codesys`-marked
contract cases) in 296 s; total coverage 99.28 %; package gate passed (config 99.52 %, app
99.92 %, every other package 100 %). `runner.py` and `project.py` are at 100 % branch coverage.
The full `nox -s tests` output further below is the one of round 2.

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
    P-4b1 to P-4b3. The 7 clean-room cases that encoded the old behaviour were strict `xfail`
    in a `conftest.py` until the tester realigned them (75894a2; the conftest is deleted).
21. **`scriptengine.py` and the run template: the run time** (author decision 2026-12-10,
    `run --timeout`). The template's test loop was a fixed `range(60)`; it is
    `range(__RUN_SECONDS__)`, from `build_run_campaign_script(run_seconds=60)` (a positive `int`,
    else `ValueError`). `run_campaign_in_project(run_seconds=60)` passes it on and, for a run
    longer than 60 s, gives `_run_script` (new keyword `timeout_seconds`) that much more than
    `SCRIPT_TIMEOUT_SECONDS`; with the default it calls `_run_script` exactly as before (so the
    clean-room cases that fake `_run_script` stay valid). New constant `DEFAULT_RUN_SECONDS = 60`.
    Contract S-4b1 to S-4b4.
22. **`plcservice.py`: the status after the polling counts** (code review round 3, finding 2).
    `stopped` was set only inside the polling loop, so a service that reached `STOPPED` just
    after the last poll was refused with "did not stop (status STOPPED)". Now the extra query
    after the polling counts too. Contract P-4b4 (supersedes the last sentence of P-4b1).
23. **`plcservice.py`: the stop phase has its own, longer wait** (round 3b, provisional; TODO
    item). The round 3 re-check failed: the stop phase gave up after the 20 s `timeout` with the
    service `STOP_PENDING`, and it was `STOPPED` about a minute later. Since P-4b1 a slow stop is
    fatal, where the campaign code went on regardless. New module constant
    `STOP_TIMEOUT_SECONDS = 120`, used only for the wait for `STOPPED`; the start wait and the
    `timeout` default (20 s, P-V4) are unchanged. The `ToolFailure` text names the seconds
    waited ("did not stop within 120 s (status <S>)"). Contract P-4b5 (supersedes parts of
    steps 1 and 3, P-4b1, P-4b2, P-V3 and P-V4; marked there).

## Interfaces changed

- **`Runner.check(suites: Sequence[Suite], project: Project, *, baseline: bool = True,
  timeout_s: float | None = None) -> CheckRecord`** (was `check(target, tests, project, *,
  baseline=True)`; `timeout_s` added in round 2): one call for every target. `baseline_ok` is `True` when every suite passed, `False` when one failed, `None` when no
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
  Round 2: `check --timeout SECONDS` (same rule); `app.check(..., timeout_s=None)`;
  `app.check.require_timeout(timeout_s)` (used by `app.run` too).
- Round 2: `runner.refuse_unbuilt(project)` and `runner.NOT_BUILT`; `check` and `prepare` of the
  CODESYS runner raise `PlatformNotSupported` for GVLs and non-alias DUTs.
- `pyproject.toml`: `[tool.mutmut] do_not_mutate` no longer lists `plcservice.py`.
- `docs/mutation-exclusions.md`: rows 14 and 15 added in round 1, removed in round 2 (a note
  says why).
- New smoke scripts (run only under the lock): `tools/smoke/build_sample_objects.py`,
  `tools/smoke/plc_restart.py`; round 2: `tools/smoke/sample_objects_config.py` (no tool; makes
  the scratch SampleObjects config for the acceptance batch).

## Contract clauses for the clean-room tester

- `docs/contracts/codesys-plcservice.md`, "Phase 4b changes": **P-4b1** (a restart must go
  through STOPPED), **P-4b2** (the exact message and when its suffix appears), **P-4b3** (the
  unchanged parts: systray usable = set and exists; final status decides; a failed start is
  `False`), the mutation scope, and the 7 superseded cases (realigned by the tester). Round 2:
  wording of P-4b1 (only the polls count) and P-4b2 (an existing systray that cannot run counts
  as usable).
- `docs/contracts/codesys-scriptengine.md`, "Phase 4b changes": **S-4b1** (`run_seconds` in the
  script, its validation), **S-4b2** (`DEFAULT_RUN_SECONDS`), **S-4b3** (`run_campaign_in_project`
  passes it on; `_run_script` call unchanged at the default, `timeout_seconds` added above it),
  **S-4b4** (`_run_script`'s `timeout_seconds` and its message). Round 2: wording of S-4b3 (the
  instance lookup of `SCRIPT_TIMEOUT_SECONDS`) and of the runner context (`check --timeout`).

## CODESYS runs

Single runs, one at a time, under `tools/codesys_lock.py` (2026-12-10). The scratch copies were
in `C:\p4b_*` and removed by the script; the fixture was never built in place.

| # | Project | What | Duration | Result |
|---|---|---|---|---|
| 1 | SampleObjects copy (`C:\p4b_xmtmez3m`) | `tools/smoke/build_sample_objects.py`: c4-cli library restore + compile | 65.2 s | exit 1: 10 errors (the enum written `TYPE x : INT (...)`; the GVL variable `limit`, read as `LIMIT`) |
| 2 | SampleObjects copy (`C:\p4b_bne4xbdu`) | same, after the two source fixes | 32.0 s | exit 0: `Build complete -- 0 errors, 0 warnings` |
| 3 | The author's `SampleProject.fbsdev`, unchanged, sources only (`C:\p4b_orig_na3qi78e`; no `.library-cache`, build output, `.devDesc-cache` or `Communication.settings.json`) | round 2, scratch script: c4-cli library restore + bootapp compile | 42.5 s | exit 0: `Build complete -- 0 errors, 0 warnings` (nothing uses the enum or the structure) |
| 4 | SampleObjects copy, enum and structure in the IDE's forms with the fixture's members (variant A) | round 2, scratch script: same steps | 26.2 s | exit 1: 28 errors (enum read as a subrange, `':= or ;' expected instead of 'STRUCT'`, follow-on errors) |
| 5 | Same variant A again, to keep the full log | same | 26.3 s | exit 1: the same 28 errors |
| 6 | SampleObjects copy with the author's own enum and structure files unchanged, used by `PLC_PRG` (variant B) | same | 25.8 s | exit 1: 21 errors (the one-member enum is read as a subrange too) |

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

   Round 2, with it: **`check` on SampleObjects is refused.** The fixture has no test FB and no
   `mt4plc.toml`; the script makes a scratch copy with both in `build/p4b_objects/`:

   ```
   uv run python tools/smoke/sample_objects_config.py
   uv run mt4plc init --config build/p4b_objects/mt4plc.toml
   python tools/codesys_lock.py run --label 'phase4b acceptance check SampleObjects (refused)' -- uv run mt4plc check --config build/p4b_objects/mt4plc.toml
   ```

   Expected: `init` exit 0 (checked by the builder); `check` exit 5 with `... holds objects that
   the CODESYS 3.5 build does not carry yet: Application.iecapp^/sampleEnumeration.enum,
   Application.iecapp^/sampleGVL.gvl, Application.iecapp^/sampleStructure.struct,
   Application.iecapp^/sampleUnion.union (GVLs *.gvl and DUTs *.enum, *.struct, *.union); ...`.
   The refusal comes before any tool, so no CODESYS step runs (the lock is taken only because
   every `check` goes through it).

Optional (a second R6 check; only if wanted): the contract case `pytest -m codesys
tests/contract/test_platform_contract.py -k one_check_covers_every_target`, under the lock.

Afterwards: move the sessions out of the fixtures (`tests/fixtures/reference/R1_g4ltl_ex4/.mt4plc`,
`R3_ft_avg/.mt4plc`, `R6_handmade/.mt4plc`) to `build/phase4b-acceptance-sessions/`, and check
that `git status --ignored tests/fixtures` shows no build leftovers (`.library-cache`,
`.compileContexts`, ...; TODO "Build leftovers in a fixture").

### Acceptance batch results (codesys-runner, 2026-12-11)

Run from the worktree `phase-4b-codesys` at 6098e72 (merged with main, with the H-U1 `RIGHT(...)`
fix), one run at a time under the lock. Free memory at the starts was 2.4 to 3.7 GB (the first
start waited 30 minutes below 3 GB, then went ahead; the coordinator then lowered the threshold to
2 GB). Logs: `build/p4b-logs/` (`s<step>.out`, `s<step>.err`); work folders under
`%LOCALAPPDATA%\mt4plc\w`; sessions moved to `build/phase4b-acceptance-sessions/`.

| # | Label | Project | Command | Duration | Exit | Result | As expected |
|---|---|---|---|---|---|---|---|
| 1 | `phase4b acceptance check R6` | R6 | `mt4plc check --json` | 535.3 s | 0 | `baseline_ok` true; one stage `check` (529.5 s); timings compile 43.1, build 191.5, harness 174.9, restart 5.9, baseline 113.8 s; one harness `te3eb0fc356` in work folder `cdfc57a37ab`; `MUT_RUNNER` has `fbTestSuiteReal_T1 : TS_Valve_Shadow;`, `..._T2 : TS_Pump_Shadow;`, and state-12 conditions `RIGHT(stResults.TestSuiteResults[i].Name, 18) = 'fbTestSuiteReal_T1'` / `_T2` (first compile of H-U1: compiled, baseline passed) | yes |
| 2 | `phase4b acceptance run R6 timeout 90` | R6 | `mt4plc run --timeout 90` | 578.5 s (prepare 394.3, execute 182.5) | 0 | 29 mutants: 22 dead, 6 live, 1 compile_error | yes (equal to `expected.toml`; execute about 30 s over phase 4's 138-153 s, as predicted) |
| 3a | `phase4b acceptance check R1` | R1 | `mt4plc check` | 546.6 s | 0 | baseline passed, 19 objects | yes |
| 3b | `phase4b acceptance run R1` | R1 | `mt4plc run` | 540.1 s (prepare 363.0, execute 176.0) | 0 | 81 mutants: 26 dead, 55 live | yes |
| 4a | `phase4b acceptance check R3` | R3 | `mt4plc check` | 488.8 s | 0 | baseline passed, 28 objects | yes |
| 4b | `phase4b acceptance run R3` | R3 | `mt4plc run` | 382.7 s (prepare 227.0, execute 154.8) | 4 | `the PLC application went into the exception state (OperatingState 4129): Value cannot be null.; one of the 23 mutants in this run causes it; find it with runs of single mutants (...), then exclude it with ...; see ...\.mt4plc\work\r0001\codesys_messages.log`. Bit 32 is set (4129 = 0x1021), so "exception state" | yes |
| 4c | `phase4b acceptance run R3 without faults` | R3 | after `mutants exclude m_ed43670a` and `m_d37809b2` | 380.5 s (prepare 215.8, execute 163.8) | 0 | 21 mutants: 14 dead, 7 live | yes |
| 5 | `phase4b acceptance baseline fault R3 copy` | `build/p4b_fault` (R3 with DELAY line 22 `+ 1`) | `mt4plc check` | 481.8 s | 3 | `the unmutated tests failed: the PLC application went into the exception state (OperatingState 4129): Value cannot be null.; see ...\t2969a5e117\codesys_messages.log`; `session.json` has `"baseline_ok": false`; grep printed line 22 | yes |
| 6 | `phase4b PLC restart` | - | `tools/smoke/plc_restart.py` | 19.7 s | 0 | `Status after stop attempt: STOPPED`, `RESULT: OK (18.9 s)`; `systray set: True` | yes |
| 7a | `phase4b acceptance SampleObjects c4-cli build` | SampleObjects (scratch copy) | `tools/smoke/build_sample_objects.py` | 30.7 s | 0 | `Build complete -- 0 errors, 0 warnings`, `RESULT: OK` | yes |
| 7b | `phase4b acceptance check SampleObjects (refused)` | `build/p4b_objects` | `mt4plc check` | 0.8 s | 5 | refusal naming `sampleEnumeration.enum`, `sampleGVL.gvl`, `sampleStructure.struct`, `sampleUnion.union`; `init` exit 0 before it; no CODESYS step ran | yes |

Nothing unexpected. The fixtures hold no `.mt4plc/` and no build leftovers
(`git status --short --ignored tests/fixtures` is empty); the three sessions were moved out.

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
- Round 2, `test_runner.py`: the check's baseline run time from `timeout_s` (4 cases), no PLC run
  without a baseline; the refusal per kind (`.gvl`, `.enum`, `.struct`, `.union`, `.GVL`) with
  its exact message and no backend made, several objects in path order (an alias among them not
  named), a project with an alias checked, `prepare` refusing with a valid check, and
  `CheckRequired` before the refusal. `test_usecases.py`: `check --timeout` validation (4 cases,
  before validation), the timeout given to the runner and ignored by a reused check.
  `test_cli.py`: `check` on R6 plus a GVL exits 5 without the tool settings (and `mutants
  generate` there asks for a check), `check --timeout -5` exits 2, `check --timeout 90.5` works.
- `tests/contract/test_platform_contract.py`: `test_one_check_covers_every_target`.
- `tests/platforms/fake.py`: the fake runner's check takes the suites.

No test of a copied module was written (round 1 or 2). The tester's commits 04417b3 and
75894a2 cover S-4b1 to S-4b4 and P-4b1 to P-4b3.

## Open questions (added to `TODO.md`, Phase 4b)

- GVLs and DUTs other than aliases are not materialized in the CODESYS 3.5 project (copied
  layout). Round 2: refused at `check`/`run` (decided); the fix for later is an open item.
- Round 2: `mutants generate` cannot run on a refused project (it needs a check; provisional).
- `check` has no `--timeout`: done in round 2 (decided).
- SampleObjects source forms: answered in round 2 (c4-cli and the IDE disagree).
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

Round 2, after the tester's 04417b3 and 75894a2:

- 20ef9d8 mutation exclusions: drop rows 14 and 15 and their pragmas (author's pragma rule)
- 0a6dc72 check --timeout bounds the baseline PLC run (author decision 2026-12-11)
- 6da288f platforms/codesys/runner: check and run refuse GVLs and non-alias DUTs for now (exit 5)
- 541496f docs/contracts: P-4b1, P-4b2 and S-4b3 worded as the code behaves (tester's points)
- dcb116c TODO: the author's phase 4b answers under Decided; SampleObjects forms answered by
  c4-cli builds
- this report's round 2, with `tools/smoke/sample_objects_config.py`

Round 2 hook runs: every commit passed on the first attempt; no hook was skipped. The three code
commits were staged file by file from prepared versions (`git update-index`), so that each one
holds one change; each passed the unit tests in the hook on its own.

Hook runs: three commit attempts failed on one flaky clean-room process test each
(`TestKillingTheTree::test_a_taskkill_that_cannot_start_leaves_run_script_as_an_os_error`,
`test_a_timeout_kills_only_the_started_process_tree`, and one `test_scriptengine.py` case not
noted; each passes alone; TODO) and were retried unchanged; one failed because an untracked
`conftest.py` (item 7) applied while the hook had stashed `plcservice.py`, and was redone with
consistent staging. No hook was skipped.

## `nox -s tests`

Round 2, at dcb116c plus this report and `tools/smoke/sample_objects_config.py` (which no test
imports), 2026-12-11. The 2 deselected cases are the `codesys`-marked contract cases (real
tools). No xfail is left (the tester realigned the 7 cases). Round 1's run (at 7d41049: 3470
passed, 4 skipped, 2 deselected, 7 xfailed) is replaced by this one.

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
src\mt4plc\cli\main.py                           236      3     36      1    99%   399->401, 408-409, 421
src\mt4plc\config\env.py                          98      2     30      0    98%   77-78
src\mt4plc\platforms\codesys\harness.py          345      7    124      5    97%   150, 590, 697, 701, 704-707
src\mt4plc\platforms\codesys\layout.py           216      1     82      1    99%   253
src\mt4plc\platforms\codesys\outcomes.py         157      1     54      1    99%   168
src\mt4plc\platforms\codesys\scriptengine.py     250      2     92      5    98%   305->311, 416->418, 453->456, 516, 520
src\mt4plc\sysinfo.py                             61     14     18      5    76%   18, 51, 55-61, 83-86, 106
------------------------------------------------------------------------------------------
TOTAL                                           5563     32   1598     19    99%

61 files skipped due to complete coverage.
Coverage JSON written to file <worktree>\build\coverage.json
Required test coverage of 90% reached. Total coverage: 99.26%
--------------------------- snapshot report summary ---------------------------
9 snapshots passed.
=========================== short test summary info ===========================
SKIPPED [1] tests\unit\app\test_runlock.py:289: an open file cannot be removed on Windows
SKIPPED [1] tests\unit\platforms\codesys\test_layout.py:879: elsewhere the path is returned as it is
SKIPPED [1] tests\unit\platforms\codesys\test_scriptengine_triage.py:549: the POSIX stand-in
SKIPPED [1] tests\unit\platforms\codesys\test_scriptengine_triage.py:554: the POSIX stand-in
========== 3611 passed, 4 skipped, 2 deselected in 328.58s (0:05:28) ==========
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

## Mutation gate (triager)

Run by the triager in WSL with one job (`MT4PLC_MUTATE_JOBS=1`), after the gate clean-up's run and
the phase 5b rerun (WSL order of 2026-12-11), on the branch's own clone
`~/mt4plc-mutate/phase-4b-codesys` (new; no older stats existed). No gate was loosened: no
threshold, no pragma, no exclusion row, no snapshot, no `do_not_mutate` entry changed.

### Runs

1. **56e5f94**, `nox -s mutate -- platforms app`: mutmut's clean test run failed on Hypothesis'
   `differing_executors` health check: `@given` tests written as class methods (mutmut runs a
   test from a second instance). Two such tests (`test_scriptengine_phase4b.py`
   `test_any_positive_integer_is_the_loop_count`, `test_plcservice.py`
   `test_a_stop_slower_than_the_timeout_is_always_a_tool_failure`) moved to module level,
   bodies unchanged (7fba16a; as phase 4's 758041d). The stats file of the failed run was moved
   aside (kept in `~/mt4plc-mutate/stale-stats/`).
2. **7fba16a**: the same failure for a third one, `test_the_extra_time_is_run_seconds_minus_the_default`
   (S-4b3; my first search missed it), moved the same way (a3d4be6). An AST search over `tests/`
   finds no other `@given` method. Stats file moved aside again.
3. **a3d4be6**: mutmut's stats run failed once on the S-4b4 case
   `test_the_same_slow_job_times_out_with_the_short_class_limit` ("DID NOT RAISE"). It passed in
   the stats runs of attempts 1, 2 and 4, alone and with all of `tests/unit/platforms/codesys`
   in the WSL `mutants/` folder: a timing flake (`TODO.md`, the flaky process tests item, where
   the cause is described). Rerun unchanged.
4. **a3d4be6**, rerun (2026-12-11 11:30-16:02, 4.5 h): **passed**.

   ```text
   mutation score per package (gate 85 %)
   ok    platforms   93.77 % (killed 5944, survived 397, timeout 31)
   ok    app         99.95 % (killed 1925, survived 1)
   gate passed
   nox > Session mutate was successful in 5 hours.
   ```

   No mutant was reported as suspicious. Timeouts (counted as detected): `source` 20,
   `outcomes` 6, `scriptengine` 5, as in phase 4 run 7 (31).

Undetected `platforms` mutants by module: harness 131, scriptengine 128, plcservice 32, lock 22,
results 22, c4cli 16, layout 15, counit 12, materializer 10, conversion 5, project 2, runner 1,
outcomes 1.

**Which survivors are new.** The survivors were matched with those of phase 4's last run
(run 7, f1acbfd, `~/mt4plc-mutate/phase-4-runner`) by function and diff text (mutant numbers
shift when lines are added). 35 are new, all triaged below: `app.check.require_timeout` 1,
`plcservice` 32, `project._source_files` 2. Every other survivor is the same mutant as in
phase 4 run 7 (harness, lock, results, c4cli, layout, counit, materializer and conversion have
the same counts; scriptengine has 7 fewer, runner and outcomes are down to the two survivors left
on purpose). Those pre-date this phase and are triaged on main by phase 4's triage and checkpoint
3's clean-up (`-T` and `-U` clauses, rows 50-55, the clean-up's survivors left on purpose); this
branch forks from bdec3aa, before them, and gets them with the merge. The code that phase 4b
added to copied modules (`run_seconds`, `timeout_seconds`, `DEFAULT_RUN_SECONDS`, the run
template's loop) has **no survivor**; nor do `runner.refuse_unbuilt`, the one-harness `check`,
the baseline fault, `run_seconds` or `check --timeout`'s pass-through.

### New code: what was done

| Mutant | Done | Commit |
| --- | --- | --- |
| `app/check.py` `require_timeout` 4: `0 < timeout_s` -> `1 < timeout_s` | killed: `check` and `run` take a `--timeout` of 0.001, 0.5 and 1.0 (expected values from "a positive finite number", decisions 2026-12-10/11); checked by applying the mutant locally | 7ef8e0a |
| `platforms/codesys/project.py` `_source_files` 37, 39: `sorted(present, key=None)`, `key` dropped | simplified: the sort was redundant (every reader of `CodesysProject.files` sorts its keys: `source_hash`, `declarations`, `runner.refuse_unbuilt`); the files now go in in walk order, no behaviour change | 203ba1c |

**Survivors left on purpose (confirmed; no pragma, no row).** Both survived as expected, and
their arguments hold at this HEAD:

- `runner.py` `CodesysRunner._original` 42, `_Original(None, False, ...)` on the failed-compile
  path: `_Original.folder` is read only in `_baseline` (lines 330, 333), which `check` calls only
  when `original.ok`; a cached failed original is never read either.
- `outcomes.py` `diagnostics` 7, `while index <= len(lines)`: the extra pass at
  `index == len(lines)` finds no location (`_locations` does not enter its loop), appends
  nothing and only increments `index`.

### `plcservice.py` (copied, mutated for the first time): clauses

All 32 survivors are in `plcservice.py`, the module that left `do_not_mutate` in this phase.
Clauses for the clean-room tester in `docs/contracts/codesys-plcservice.md`, section "Mutation
triage clauses (phase 4b)" (a96be6f); each was checked against the code (the error-handler facts
in Python 3.12: an unknown `errors` name is a `LookupError` only once a byte cannot be decoded):

| Clause | Mutants |
| --- | --- |
| **P-V1** how the commands are run: captured, as text, `errors="replace"` | `_command` 2, 4, 7, 9, 11, 13, 14; `get_codesys_service_status` 3, 5, 7, 9, 14, 16, 17 (14) |
| **P-V2** the exact progress lines, and the "could not run" warning naming the program | `_command` 16, 17; `restart_codesys_control_service` 10, 11, 12, 55, 56, 57, 94 (9) |
| **P-V3** the polling boundary (`<`, no poll at exactly `timeout`) | `restart_codesys_control_service` 37, 79 (2) |
| **P-V4** the default `timeout=20.0` | `restart_codesys_control_service` 1 (1) |

Equivalent (6; copied code, so no pragma; survivors left on purpose, named in the contract too):

- `restart_codesys_control_service` 33, `stopped = None` for `stopped = False`: read only as
  `not stopped`, and set to `True` before the loop breaks otherwise.
- `_command` 5 and 10, `check=None` and the dropped `check=False`: `subprocess.run`'s default is
  `check=False`, and it tests `check` only for truth.
- `get_codesys_service_status` 11, `restart_codesys_control_service` 16 and 61, `"SC.EXE"` for
  `"sc.exe"`: Windows looks up a program name without regard to case, and `sc.exe` exists only on
  Windows. (A test could pin the spelling of the argument; it would pin text, not behaviour.)

So `plcservice` adds 26 mutants for the clean-room tester and 6 equivalents. With the 26 killed,
`platforms` would be at about 94.2 %.

### Changes to tests of copied modules (mechanical)

The three Hypothesis tests above are the clean-room tester's; they were moved out of their
classes with their bodies unchanged, only `self` dropped and a docstring naming the class they
belonged to. No expected value changed.

### `nox -s tests` at the end of the triage (a96be6f)

```text
Contracts: 3 kept, 0 broken.
Required test coverage of 90% reached. Total coverage: 99.26%
9 snapshots passed.
========== 3614 passed, 4 skipped, 2 deselected in 292.27s (0:04:52) ==========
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
```

The mutation run was not repeated after 7ef8e0a and 203ba1c (it would rerun most of `app`, about
two hours with one job): the kill of `require_timeout` 4 was checked by applying the mutant
locally (the new test fails), and the two `project` mutants are gone with the sorted call.
`nox -s gates` (every package) was not run here; it belongs with the merge.

### Snapshots, exclusions, pragmas, CODESYS

None added or changed. No CODESYS run.

### `TODO.md`

The flaky process tests item (Phase 4b) gets the S-4b4 case and its cause.

### Commits of the triage

- 7fba16a tests/platforms/codesys: two Hypothesis tests at module level, not class methods
- a3d4be6 tests/platforms/codesys: the S-4b3 Hypothesis test at module level too
- 7ef8e0a tests/app: check and run take any positive --timeout, also up to one second
- 203ba1c platforms/codesys/project: no sort of the files dict (every reader sorts)
- a96be6f docs/contracts/plcservice: mutation triage clauses P-V1 to P-V4 (phase 4b)
- (this commit) this section and the `TODO.md` note

### For the author

- 26 `plcservice` mutants wait for the clean-room tester's tests of P-V1 to P-V4.
- The 6 `plcservice` equivalents and the two new-code survivors stay as survivors left on
  purpose, under the pragma rule; the `"SC.EXE"` argument rests on Windows' case-insensitive
  program lookup (say if you want the spelling pinned instead).
- The S-4b4 timing flake (TODO): the clean-room tester could widen the stand-in's margin.

### Round 3 re-check (codesys-runner, 2026-12-11)

| Label | Duration | Exit | Result | As expected? |
|---|---|---|---|---|
| `phase4b round3 plc_restart smoke` (`tools/smoke/plc_restart.py`) | 36 s | 1 | FAILED (ToolFailure): "did not stop (status STOP_PENDING)"; the service read STOPPED shortly after (checked with `sc query`) | No: expected STOPPED and RESULT OK |
| R6 `check` | not run | - | Not run: the smoke test failed, and the instructions forbid retrying with changes | - |

The stop polling gave up while the service was still STOP_PENDING; it was STOPPED a moment later.

### Round 3b: a longer stop wait (builder, 2026-12-12)

Change 23, contract clause **P-4b5**, provisional (`TODO.md`, Phase 4b). No CODESYS run.

- `STOP_TIMEOUT_SECONDS = 120` bounds only the wait for `STOPPED`; `timeout` (20 s) bounds only
  the wait for `RUNNING`. The stop wait ignores `timeout` (not `max(timeout, ...)`), so the
  contract has one rule and the constant is the single place to change.
- Why 120 s: the slow stop took roughly 60-80 s (the smoke test gave up at 36 s and the service
  read `STOPPED` about a minute later, on a machine with about 2.2 GB free); 120 s is 1.5 times
  the upper estimate. 90 s would leave only about 10 s over 80 s. The cost is paid only by a stop
  that really hangs (it fails later); a normal stop ends the wait as soon as `STOPPED` is seen,
  as in the acceptance batch (20 s for the whole smoke test).
- Superseded clean-room cases (they encode the 20 s / `timeout` stop bound or the old message):
  `TestFailedRestart::test_a_stop_that_never_completes_is_a_tool_failure_after_one_timeout`,
  `TestFailedRestart::test_a_denied_stop_without_the_tray_leaves_it_running_and_is_a_tool_failure`,
  `TestCommandsThatCannotRun::test_a_service_that_is_still_running_when_sc_cannot_run_is_a_tool_failure`,
  `TestFinalStatus::test_a_failing_status_query_is_a_tool_failure_not_the_raw_error`,
  `test_a_stop_slower_than_the_timeout_is_always_a_tool_failure`,
  `TestTheServiceMustGoThroughStopped` (4 cases: `test_the_stop_phase_is_bounded_by_the_timeout`,
  `test_start_pending_that_stays_is_a_failure_of_the_stop_phase`,
  `test_a_service_that_comes_up_by_itself_instead_of_stopping_is_a_failure`,
  `test_a_failing_status_query_every_time_is_a_tool_failure`),
  `TestTheToolFailureMessage` (14 cases, every one that checks the text),
  `TestTheSystrayIsUsableExactlyWhenSetAndExisting::test_the_same_test_decides_the_hint`,
  `TestTheStatusAfterThePollingCounts` (3 cases:
  `test_a_stop_one_poll_step_later_than_the_extra_query_is_still_a_failure`,
  `test_control_never_stopped_keeps_the_documented_message_and_no_start`,
  `test_control_a_service_that_stays_running_names_running_not_stopped`): 27 in all, at fc6d029.
  They fail against the new code until the clean-room tester realigns them to P-4b5.
- Commit state: the contract, the `TODO.md` item and this note are committed first. The
  `plcservice.py` change cannot pass the pre-commit unit tests while those 27 cases encode the old
  bound, and tests of copied code are not the builder's to change, so it is left uncommitted in
  the worktree for the tester to realign against; the code and the realigned tests go in together.
  Checked on the uncommitted change: `ruff check` and `mypy` pass; `test_plcservice.py` at fc6d029:
  89 passed, 27 failed (exactly the list above).

### Round 3b re-check (codesys-runner, 2026-12-12, after P-4b5, 7f2663a)

| Label | Duration | Exit | Result | As expected? |
|---|---|---|---|---|
| `phase4b round3b plc_restart smoke` (service STOPPED at start) | 6.6 s | 0 | RESULT OK (5.8 s); only the start path ran | Yes, but the stop was not exercised |
| `phase4b round3b plc_restart smoke (service running)` | 42.4 s | 0 | "Status after stop attempt: STOPPED", then RUNNING; RESULT OK (41.8 s) | Yes |
| `phase4b round3b acceptance check R6` (`check --json`, after `init`) | about 614 s (02:10:10 to about 02:20) | 0 (not captured directly; BaselineFailed would be 3) | `ok` true, `baseline_ok` true, one harness; `timings_s`: compile 49.4, build 213.9, harness 171.2, restart 41.8, baseline 137.5; no messages | Yes |

The stop took about 36 s to reach STOPPED (smoke total 41.8 s, settling 3 s). Free memory was 1.44 GB at the
first run and 2.56 GB before the R6 check. The R6 session is in
`build/phase4b-acceptance-sessions/R6_handmade.round3b.mt4plc`; `tests/fixtures` is clean.

## Mutation gate (round 2)

Run by the triager after the main merge (6098e72), the five code-review fixes and P-4b4/P-4b5
(1094d96). Packages: `platforms`, `app`, and the two that also changed in `src/` since the round 1
run at a3d4be6, `plcverif` and `core` (`textfile.py`; `cli/` is not mutated). One job, nothing
else in WSL, no CODESYS run. No gate was loosened: no threshold, pragma, exclusion row, snapshot
or `do_not_mutate` entry changed.

### Runs

1. **1094d96**, `nox -s mutate -- platforms app plcverif core` (2026-12-12 02:21-07:04), on the
   clone's cache of round 1 (stats and results kept, as asked):

   ```text
   mutation score per package (gate 85 %)
   ok    platforms   96.31 % (killed 5888, no tests 4, survived 223, timeout 30)
   ok    app        100.00 % (killed 1920)
   ok    plcverif    99.82 % (killed 1690, survived 3, timeout 19)
   ok    core       100.00 % (killed 14)
   gate passed
   ```

   The 4 "no tests" were `results._local_name` 1-4: a helper new from the merge (the clean-up's
   change), reached by test files that did not change, and mutmut collects stats again only for
   changed test files. So the kept stats file could also leave undetected mutants that fresh
   stats would kill.
2. **00b724e** (after my runner test below), a rerun of the 230 undetected mutants of run 1 by
   name, with the stats file moved aside so that mutmut collected fresh stats; the same steps as
   `tools/mutate_wsl.sh` (fetch, checkout, clean, `prlimit`, one job), then the same gate script.
   Final result:

   ```text
   mutation score per package (gate 85 %)
   ok    platforms   96.42 % (killed 5895, survived 220, timeout 30)
   ok    app        100.00 % (killed 1920)
   ok    plcverif    99.82 % (killed 1690, survived 3, timeout 19)
   ok    core       100.00 % (killed 14)
   gate passed
   ```

   Killed with fresh stats: the 4 `_local_name` mutants, one `counit` and one `scriptengine`
   survivor (stale-stats survivors), and `runner._incomplete` 16 (my test). Kept: run 1's stats
   and results in `~/mt4plc-mutate/stale-stats/`. `TODO.md` item: stale mutmut stats.

Undetected `platforms` mutants by module: scriptengine 96, harness 46, plcservice 32, c4cli 12,
layout 9, results 7, materializer 5, conversion 4, counit 4, project 2, base 1, runner 1,
outcomes 1. Timeouts (counted as detected): source 20, outcomes 5, scriptengine 5; plcverif:
step7 12, sources 7.

**Which survivors are new.** Matched by function and diff text, as in round 1, against main's
triaged runs: the clean-up's clone (7e46601, in main; `platforms`, `core`), phase 5b's
(17fc86c; `plcverif`) and phase 4's run 7 (f1acbfd; `app` and the older `platforms`
survivors). 34 are new: `plcservice` 32 and `project` 2. Every other survivor is one that main
already triaged: the copied modules' rows and clauses of phase 4 and checkpoint 3, the clean-up's
survivors left on purpose (e.g. `base.PlatformRegistry.__getitem__` 5, `rpartition`), phase 5b's
three `plcverif` survivors (`harness` 2, `outcomes.classify` 75), and this phase's two survivors
left on purpose (`runner._original` 42, `outcomes.diagnostics` 7, both still surviving, their
arguments unchanged). The review fixes' new code (`refuse_unsupported`, `refuses_nothing`,
`verify`'s refusal, the dot-file and OS-file skip, `no_baseline`, the fault states) has no other
survivor.

### New code: what was done

| Mutant | Done | Commit |
| --- | --- | --- |
| `runner._incomplete` 16: `', '.join(no_baseline)` -> `'XX, XX'.join` | killed: a run of both R6 targets whose report has every mutant suite and neither baseline suite names `TS_Valve, TS_Pump` (expected text from finding 3's message, target order); checked by applying the mutant locally | 00b724e |
| `project._ends_with` 6, `project._suffix` 8: `len(name) > len(s)` -> `>=` | **survivors left on purpose** (equivalent at this HEAD, no pragma: the line also holds killable mutants) | - |

The `project` argument: the guard differs only for a name that is exactly a suffix (`.gvl`,
`.fb.st`, ...). Every suffix starts with `.`, and since review finding 4 every file and folder
whose name starts with `.` is skipped before `_known` or the POU scan sees it (`owner.name`
comes from a `^` folder, and dot-folders are pruned too); `declarations()` passes paths, which are
always longer. So no input reaches the guard with such a name. It is kept rather than removed
because the dot-file skip is provisional (`TODO.md`): if the author reverts it, the guard is what
keeps a file named `.gvl` refused instead of read as a GVL without a name.

### `plcservice.py`: clauses (copied code)

The 32 survivors: 30 are round 1's (P-V1 14, P-V2 9, P-V4 1, the 6 equivalents) and 2 are new
since P-4b4 (`stopped = True` in the polling loop -> `False` / `None`). The two P-V3 mutants of
round 1 (`<` -> `<=` in both loops) are now killed (the realigned P-4b5 tests pin the stop
boundary; the start one too). New clauses in `docs/contracts/codesys-plcservice.md`, section
"Mutation triage clauses (phase 4b, round 2)" (6e003bc):

| Clause | Mutants |
| --- | --- |
| **P-V5** a poll that saw `STOPPED` passes the stop phase whatever the extra query returns (needs a fake whose answers follow the queries) | `restart_codesys_control_service`, `stopped = True` -> `False`, -> `None` (2) |
| **P-V6** the default `timeout` (20 s), restated for the start phase, the only one it bounds since P-4b5 (P-V4's examples were all stop-phase ones) | the `timeout=21.0` default (1) |

Still open for the clean-room tester: P-V1 (14), P-V2 (9), P-V5 (2), P-V6 (1): 26 mutants. The
6 equivalents are unchanged; the `stopped = None` argument still holds with P-4b4
(`stopped = stopped or st == "STOPPED"`: `None or x` is `x`, and `not None` is `True`).

### `nox -s tests` (6e003bc)

```text
Contracts: 3 kept, 0 broken.
Required test coverage of 90% reached. Total coverage: 99.28%
9 snapshots passed.
========== 3855 passed, 4 skipped, 2 deselected in 280.17s (0:04:40) ==========
branch coverage per package (gate 95 %)
ok    config      99.52 %
ok    model      100.00 %
ok    analysis   100.00 %
ok    mutation   100.00 %
ok    plans      100.00 %
ok    app         99.92 %
ok    report     100.00 %
ok    plcverif   100.00 %
ok    core       100.00 %
gate passed
```

Incremental, not from scratch: run 1 reran the mutants of changed functions and those covered by
changed test files; the killed results of unchanged functions are round 1's (and, for `plcverif`
and `core`, new in this clone, they all ran). `nox -s gates` over every package was not run.

### Commits (round 2)

- 00b724e tests/codesys/runner: a run without both baseline suites names both test FBs
- 6e003bc docs/contracts/plcservice: triage clauses P-V5 and P-V6 (phase 4b, round 2)
- (this commit) this section and the `TODO.md` item on stale mutmut stats

### For the author

- `project._ends_with` / `_suffix` guard: left as two survivors because it only matters if the
  provisional dot-file skip is reverted; say if you would rather have it removed now.
- The stale-stats item (`TODO.md`): recommendation, `mutate_wsl.sh` always collects fresh stats.
- 26 `plcservice` mutants wait for the clean-room tests of P-V1, P-V2, P-V5, P-V6.
