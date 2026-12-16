# TODO: open questions

Rules (plan §9.4): an agent that meets an undecided question adds it here with context, options and
a recommendation instead of choosing silently. If work cannot continue, it takes the most reversible
option and marks it `provisional`. The author answers here; answered items move to "Decided" with a
date, and become an ADR in `docs/adr/` if they shape the architecture.

## Open

### To do, by phase (from checkpoint 1, 2026-12-07)
Phase 1 follow-ups (done 2026-12-07, merged; see phase-1 report "Follow-ups after checkpoint 1"):
- [x] **mutmut `suspicious` mutants are rerun once**; the gate fails only if they are still suspicious
      or survive (author). Change in `tools/mutate_wsl.sh` / `tools/gates.py`, listed as a gate change.
- [x] **Scripted UTF-8/LF check**: a test that runs the fake pipeline and asserts that every text file
      mt4plc wrote is valid UTF-8 without CR (author: checked by script, not by hand).

Phase 2 (done on branch `phase-2-core`, see `docs/phase-reports/phase-2.md`):
- [x] **Mutation candidates come from the ANTLR parse tree** (plan §2.1, §4): `analysis/candidates.py`
      replaces the lexer-token shortcut.
- [x] **Operator tables equal the old tool's sets** (§4), with `NOT` removal; R2 25/29 and R6 29/33 hold.
- [x] Config rule 3's CODESYS part (`test` extends `FB_TestSuite`, exactly one `fb` instance).
- [x] **Mutants carry the hash of their whole source file** (`Mutant.file_hash`, session
      `mt4plc.session/1` with a required `file_hash`).
- [x] **Campaign UUIDs mapped to mutants**: `expected.toml` `[[mutant]]` and `[[excluded]]` carry the
      campaign UUID; R4/R5 exclusions are no longer position-based.
- [x] One `expected.toml` schema for R1–R6 (`mt4plc.expected/1`, `tests/fixtures/reference/EXPECTED.md`);
      the contract tests run on R6's CRLF files.

Phase 2 follow-ups (open; each needs the author):
- [x] **Interfaces added in phase 2** **(reviewed 2026-12-13, release review)** (checkpoint 2: not reviewed yet): `Project.children`,
      `Platform.validate_target`, `PouInterface.locals`, `Mutant.file_hash`, `analysis.find_candidates`,
      `OPERATOR_TEXTS`, `expected.toml` schema `mt4plc.expected/1` (phase 2 report, Interfaces changed).
- [x] **Object suffixes in the source hash**: an object saved with a suffix not seen in R1–R6 (a GVL,
      DUT or interface as something other than `*.st` / `*.alias`) would not be hashed. Phase 4 lists
      the suffixes CODESYS 4 writes for GVLs, DUTs and interfaces. Done in phase 4b: an allow-list
      (`.itf` with `.meth`/`.prop`, `.struct`, `.enum`, `.union`, `.gvl`), and a project holding
      any other object is refused (exit 5).
- [ ] **Grammar diverges from the old tool's** (approved 2026-12-07; rules listed in the phase 2
      report): pragmas, IEC strings, `=>`; the quoted identifier `"abc"` is now a WSTRING literal.
- [ ] **Tests changed by the review fixes**: the candidate test that relied on a comment opened
      before the body now asserts body-only lexing; the source hash test asserts the allow-list
      (`Libraries.json` no longer changes the hash). A project without `Application.iecapp` is
      refused.
- [ ] `platforms/codesys` imports `mt4plc.textfile` (`ENCODING`); import-linter passes.

Phase 3:
- [x] **`plan merge`** (author): a test case is a group of rows. Merge drops a test case when another
      one has the same rows, in the same order, identical in every column except the id. The merged
      plan's origin records the ids of the merged plans. (Done on `phase-3-plans`; the points below
      are what the author's sentence left open.)
- [x] **Merge: where the origin is recorded** **(confirmed 2026-12-13, release review)** (provisional). `plan merge a b [c ...] -o out` writes
      only a CSV, so the origin `{"source": "merge", "plans": "<id>,<id>"}` lives on the returned
      `TestPlan`; the command prints `import it with --origin merge:<ids>` and `plan import
      --origin merge:<ids>` accepts it. Options: (a) as built; (b) `plan merge` also imports the
      result into the session when there is one (needs a config; today merge needs none).
      Recommendation: (a), add (b) as `--import` later if wanted.
- [x] **Merge: two different cases with the same name** **(confirmed 2026-12-13, release review)** (provisional). `test0` in both plans with
      different rows: the later one is renamed to the smallest free `<stem><n>` (`test0` -> `test2`
      when `test0`, `test1` exist), so the merged plan has unique case names. Options: (a) as built;
      (b) renumber every case `test0..testN`; (c) refuse. Recommendation: (a): names of cases that
      are kept stay stable, so manifests and kills keep pointing at the same case.
      Review fix: the names of all input cases are reserved first, so a renamed case never takes
      the name of a later case that keeps its own (`merge(A=[test1], B=[test1, test0])` gives
      `test1, test2, test0`; B's `test0` is not renamed).
- [x] **Rendered tests: when they are rendered again** **(confirmed 2026-12-13, release review)** (provisional). The rendering depends on the
      project (the FB's interface gives the variable types and the `VAR_IN_OUT` arguments), not only
      on the plan id. As built: `Workspace.render` renders every time (`plan render`, `check`, `run`
      via `test_ref`) and rewrites the store when the result differs from what is stored, so
      `rendered_hash` (and the run's staleness check) follows the interface. Options: (a) as built;
      (b) key the store on plan id + renderer version + a hash of the FB interface, render only on a
      miss; (c) render once and trust the store. Recommendation: (a) until rendering is slow
      (it is a few milliseconds for R1-R6); (b) if the store has to be shared between projects.
- [x] **Rendered store: path length** **(confirmed 2026-12-13, release review)** (provisional). The store lives at
      `.mt4plc/rendered/<64 hex>/files/<project-relative path>`; below the config folder that is 149
      characters for R6 and 183 for R1, over MAX_PATH (260) from a config folder of 77-111
      characters, and long paths are off on this machine. As built: every read and write goes through
      `textfile.long_path` (the `\\?\` form; Windows only), and `save_rendered` writes into a hidden
      staging folder and moves it into place. Options: (a) as built; (b) also shorten the layout (the
      first 8 hex digits of the id as the folder name, with the full id in the manifest, as the
      campaign's suite names do); (c) refuse a config folder whose store would pass 260. The plain
      path is still shown to the user and recorded in the session; tools that open the files
      (c4-cli, an editor) get the same limit as anywhere else on this machine. Recommendation: (a);
      (b) if a tool that cannot use the extended form has to read the store.
- [x] **Test method names** **(confirmed 2026-12-13, release review)** (provisional; `codesys/renderer.py`). Plan case `testN` becomes the method
      `TestN` (the campaign's name, so the rendered suites equal the recorded R1–R5 ones); a case
      not starting with `test` gets `Test_` in front; a name over 24 characters, or one that clashes
      case-insensitively, gets the campaign's hash name `m_<md5[:8]>`. Alternative: always `m_<hash>`
      (the campaign's names when it appended tests) or `Test_<case>` (the fake platform).
      Recommendation: as built; the manifest maps case to method either way.
- [x] **Line endings of rendered CODESYS files** **(confirmed 2026-12-13, release review)** (provisional): LF only (mt4plc writes LF). The
      campaign wrote CRLF (Windows default) and CODESYS 4 writes CRLF. The R1 build in the phase 3
      report shows whether c4-cli accepts LF.
- [x] **Plan reader strictness** **(confirmed 2026-12-13, release review)** (provisional). The campaign's parsers skip a row with fewer than 5
      fields silently; mt4plc refuses it (`line N: expected 5 fields`). The campaign also lowercases
      the direction; mt4plc accepts only `i` / `o`. A row with an empty value or case name is refused.
      Recommendation: keep strict (an LLM plan with a broken row should be fixed or dropped
      knowingly); add `--lenient` only if real LLM plans need it.
- [x] **`run --plan <id>`** (§3.6) **(done in phase 6, author 2026-12-11, see "Decided")**: it
      overrides the plan's target's tests for one run, after a check of the plan's tests; the run
      records the plan id. Follow-up items in "Phase 6" below.
- [x] **Array values** **(confirmed 2026-12-13, release review)** (`n(x)` repetition) are expanded when a plan is read, up to 65 536 elements
      (larger plans are refused). The MatIEC renderer (release 2) truncates arrays to 250 elements in
      the campaign; that belongs to that renderer, not to the plan.
- [x] **For phase 5**: PLCverif's counterexample CSV names the FB `sut` (`sut.x0`), not the target FB;
      a `TestPlan` has one FB name and the renderer checks it against `target.fb`, so phase 5 must
      write the target's name when it builds the plan. *Done in phase 5:* `plcverif/analyse.py`
      parses with `sut_name=<target FB>`, so emitted plans read `FB_Conveyor.x0`. Checked after the
      merge by `test_an_emitted_plan_reads_back_imports_and_renders` (read_csv gives the same id;
      `plan import` and `plan render` accept it).
- [x] **Mutation gate scope: top-level modules** (triager, phase 3). **Done 2026-12-10 (checkpoint 3 clean-up, option (a)): `core` entry in the mutation and coverage gates.** `nox -s mutate` runs mutmut on
      `mt4plc.<package>.*` for the §6.3 packages only, so the modules directly in `src/mt4plc/`
      (`textfile.py`, which now holds the long-path code of the rendered store; `errors.py`) are never
      mutated (`sysinfo.py` is excluded on purpose). Phase 3's triager ran `mutmut run
      "mt4plc.textfile.*"` by hand: 14 of 14 killed. Options: (a) add a `core` entry to
      `MUTATED_PACKAGES` that maps to the top-level modules; (b) move `textfile.py` into a package
      (e.g. `app/` or a new `io/`); (c) keep it out and mutate it by hand when it changes.
      Recommendation: (a). It widens the gate, it does not loosen it, but it is a gate change, so
      it waits for the author.

Phase 4 (branch `phase-4-runner`, see `docs/phase-reports/phase-4.md`):
- [x] **R6 baseline**: both baselines pass. The first real `check` on R6 (2026-12-08, 810.6 s,
      exit 0): `TS_Valve` 4/4 (`Test_InRange`, `Test_OverRange`, `Test_Disabled`,
      `Test_OpenMethod`) and `TS_Pump` 3/3 (`Test_LowDemand`, `Test_MinFlow`, `Test_Stopped`) PASS,
      26 objects in the inventory. Reports recorded in `tests/fixtures/codesys_outputs/`.
- [x] **R6 `run`** (one development run, 2026-12-08, 454.2 s, exit 0): 29 mutants, 22 dead, 6 live,
      1 compile_error (B9, found by the gate); status, evaluating suites and killing tests equal
      `expected.toml` for every mutant (`tests/unit/platforms/codesys/test_recorded_r6_run.py` checks
      the recorded report). The acceptance batch is still to run (phase 4 report).
- [x] Smoke-test notes, all handled in the copied templates and modules: `projects.open(path, None,
      True)` when `projects.primary` is `None`; the device by recursive `get_children(True)` +
      `is_device`; the systray's rc=1 judged by polling the service state; c4-cli positions are
      (line 1-based, column 0-based, length) (`outcomes.py`, `docs/contracts/codesys-c4cli.md`).
- [x] **Base 3.5 project**: not needed. The materializer creates the 3.5 project from scratch
      (`projects.create`) with the device of `Devices/DeviceTree.json`; R6's `check` ran that way.
- [x] **`Communication.settings.json`**: not needed. The copied run job picks the gateway by name
      (`[codesys]`; the only gateway when there is one) and sets the device address from `[codesys]`,
      as the old tool did; the login reads the environment. R6's `check` logged in and ran without
      the file. Connection settings stay out of the source hash (covered by `[codesys]`).
- [x] Mutation-exclusions row 12 removed (the stub is gone; the default `baseline=True` is killed by
      a runner test).
- [x] **R5's hang and runtime faults**: recorded one (2026-12-08). `check` on R5 passes (479.8 s).
      `run --mutant m_f8e678e9` (one of the 8 excluded "hang" mutants, line 30 `7 - digitIndex` ->
      `+`) did **not** hang: the application went into the exception state (`OperatingState` 4129,
      bit 32) within the job's 60 s, wrote no report, and the run failed with exit 4, "the PLC stopped
      on a runtime fault (Value cannot be null.)" after 294.1 s
      (`tests/fixtures/codesys_outputs/codesys_messages_r5_runtime_fault.log`). The copied job's
      per-second exception check did not fire; the fault surfaced as the report upload's error and
      was classified by the state afterwards. So the campaign's "hang" may have been this exception
      state, not handled by the old tool. Open: (1) the message names the upload error, not the
      exception; recommendation: say "exception state" when bit 32 is set; (2) one faulting mutant
      loses the verdicts of the whole run, so `run` on all of R5 fails unless the 8 are excluded;
      recommendation: as now for release 1 (the user excludes them), bisection later ("Large
      selections and hangs"); (3) a true endless loop (no exception) was not seen.
      Done in phase 4b (decided 2026-12-10): (1) the message says "the PLC application went into
      the exception state (OperatingState N)" when bit 32 is set; (2) as now, and the message
      names the mutant to exclude (`mt4plc mutants exclude <id> --reason "PLC runtime fault"`),
      or, with several mutants in the run, says to find it with single-mutant runs first.
- [x] **ACTIONs and other `^` objects** (author decision 2026-12-07 above) cannot be built yet:
      c4-cli accepted **no** ACTION file in three probes on an R6 copy (`<FB>.fb.st^/A.act.st`,
      `.action.st`, `.act`, `.action`, `.st`, with `ACTION A` / `ACTION A:` headers or a bare body,
      with and without VAR): each time `'A' is no component of 'FB_Valve'`. So the format CODESYS 4
      writes for an ACTION is unknown. Provisional: the reader keeps skipping them (as in phase 2)
      and the harness does not carry them. Options: (a) the author saves one ACTION (and one GVL,
      one enum DUT) in the CODESYS 4 IDE and a fixture is added, then phase 4b reads and mutates
      them; (b) treat a project with an unknown `^` object as unsupported at `init`.
      Recommendation: (a). Decided 2026-12-10: no ACTION support (CODESYS 4 cannot create one);
      done in phase 4b: a project holding an object of unknown kind is refused (exit 5), the
      message naming every such object.
- [x] **Object suffixes in the source hash** (phase 2 follow-up above). Found by c4-cli probes on an
      R6 copy (phase 4): interfaces are `*.itf` with `*.itf^/*.meth` and `*.prop` children (no
      `.st`), accepted and compiled (the R6 harness); DUTs are `*.struct` (`TYPE D : STRUCT ...
      END_STRUCT END_TYPE`), `*.enum` and `*.union`: a program declaring a variable of each compiled
      without an error about it. **Not** recognized: GVLs as `*.gvl`, `*.gvl.st`, `*.var`,
      `*.var.st`, `*.global.st`, `*.gvar`, `*.gvar.st`, `*.globals`, `*.globalvars`, `*.vars`; DUTs
      as `*.dut`, `*.dut.st`, `*.type.st`, `*.struct.st`, `*.enum.st`. So the GVL format is unknown.
      Proposal (not decided): extend the allow-list by `*.itf`, `*.meth`, `*.prop` (in an
      interface's `^` folder), `*.struct`, `*.enum` and `*.union`; add the GVL suffix once the author
      saves one GVL in the IDE (same as option (a) above). Done in phase 4b: the author saved a GVL
      (`<name>.gvl`); the allow-list has all of them, and the SampleObjects fixture holds one GVL
      and one DUT of each kind.
- [x] **Copied c4-cli classifier misses type errors** **(deleted 2026-12-10, checkpoint 3 clean-up; contract `codesys-c4cli.md`)** (found on R4's recorded gate log): the copied
      `classify_mutant_build_errors` starts a block only at a line with `error`, `expected`, `not
      defined`, ...; `Cannot convert type 'UDINT' to type 'TIME'` has none, so the old tool mapped
      nothing and gave up (why R4's sibling pairs are in the campaign's `error_logs`). The runner uses
      the new `outcomes.gate_errors` (message + location blocks, 80-column wrapping undone). The
      copied function stays, unused. Options: delete it, or keep it for reference. Recommendation:
      delete it at the next clean-up.
- [x] **Helper copies are `<helper>_HMut_<id>`** **(confirmed 2026-12-13, release review)** (provisional, part of the approved multi-target
      change): a target FB listed as another target's helper (§3.3a) would otherwise get two objects
      `<FB>_Mut_<id>`. Confirm the name.
- [x] **CoUnit `<error>` counts as a failing test** **(confirmed 2026-12-13, release review)** (provisional): CoUnit has only been seen writing
      `<failure>`; the runner treats `<error>` like `<failure>` (a kill, or a failed baseline test).
- [x] **Runtime faults** (provisional; release 1 decided 2026-12-10, done in phase 4b: the user
      excludes the faulting mutant, the message names the state and the exclude command;
      bisection later): a PLC exception during a run makes the run script write an
      empty report and `RUNTIME ERROR: ...`; the runner then fails the run (`ToolFailure`, exit 4)
      with that message, and no mutant gets a verdict. Bisection / excluding the faulting mutant is
      the "Large selections and hangs" item below. R3 (2026-12-08, after the FB-helper fix of the
      clean-room review): DELAY's mutants now reach the PLC, and `m_ed43670a` / `m_d37809b2`
      (DELAY line 22, `-` -> `+` / `*`, indexing `buf : ARRAY [0..31]` out of range) each fault, so
      `run` on all of R3 fails with exit 4; without them: 14 dead, 7 live (campaign: 10 dead,
      13 live, because DELAY's copies never ran). INC1's 6 mutants stay live (helper mutants
      reach only direct calls, Decided 2026-12-07).
- [x] **`run --timeout`** (done in phase 4b, decided 2026-12-10: it bounds the PLC run, default
      60 s; `ceil(--timeout)` seconds are passed to the run job, whose script limit grows by the
      same amount over 60 s; a value that is not a positive number is a usage error, exit 2. Every
      CODESYS path passes it, so no warning is needed; the fake platform has no PLC run and
      ignores it). Before: the option was not passed to the PLC run: the copied run script waits a fixed 60 s
      (old-tool value) before it stops the PLC and uploads the report. Options: pass `timeout_s` as
      the wait; keep 60 s. Recommendation: pass it, default 60 s.
      **Plan gap** (phase 4 review): the plan names `--timeout` only in the `run` synopsis (§5) and
      never says what it bounds: the PLC run of all suites (one `MUT_RUNNER` job), each mutant (the
      harness runs every suite in one PLC cycle loop, so a per-mutant bound cannot be enforced),
      or the whole `run` including the builds. Today the option is accepted and ignored, without
      a message. Recommendation: define it as the PLC run's wait (the job's 60 s), and until then
      warn when it is given.
- [x] **Work folders** **(confirmed 2026-12-13, release review)** (provisional): builds run in `%LOCALAPPDATA%\mt4plc\w\<key>` (short paths
      for CODESYS 3.5; `c<source hash>` for checks, `r<run workdir>` for runs), emptied when reused
      and never deleted; the run's logs and xUnit report are copied into `.mt4plc/work/<run>`.
      Options: delete the build folder after a successful run; keep the last one for debugging.
- [x] **Rendered test files** **(confirmed 2026-12-13, release review)** (provisional, with phase 3): `RenderedTests.files` paths are taken as
      relative to the `.fbsdev` folder and written into the harness copy only.
- [x] **Machine settings lookup** **(confirmed 2026-12-13, release review)** (provisional, `config/env.py`): the real environment, then
      `.env` in the folder of the project, then `.env` in the repository root (nearest `.git`); in
      a linked git worktree also the main working tree's root.
- [x] **`check` runs one baseline per target** (done in phase 4b, decided 2026-12-10: one harness
      with every target's baseline suite, one PLC run; `Runner.check(suites, project, *,
      baseline)`). Before: each target's harness with no mutants (c4-cli,
      materialize, build, PLC run; about 5 min per target on R6), on top of one compile and build of
      the original per source state. Option: one harness with every target's baseline suite (one
      PLC run per check), which needs `Runner.check` to see all targets (protocol change).
      Recommendation: keep per target for release 1.

Phase 4 code review (open; see "Review fixes" in `docs/phase-reports/phase-4.md`):
- [x] **A denied virtual-PLC restart without `MT4PLC_PLC_SYSTRAY`** (done in phase 4b, option (b)
      with (a) as the message; contract P-4b1 to P-4b3) (review L3): without the
      systray path, the copied restart uses only the service control manager. When Windows denies
      the stop to a non-admin user (rc 5, seen in phase 0), the service stays `RUNNING`, the start
      then finds it running, and `restart_codesys_control_service` returns `True`: the run goes
      on against a PLC that was never restarted, as if the restart had worked. Options: (a) require
      `MT4PLC_PLC_SYSTRAY` (the non-admin path AGENTS.md names) and fail without it; (b) check that
      the service went through `STOPPED` and is `RUNNING` again, else `ToolFailure`; (c) keep as
      is. Recommendation: (b), with the systray tried first as now; (a) as the message when (b)
      fails for a non-admin user.
- [x] **`check` with a baseline runtime fault** (done in phase 4b, option (a)) (review): a PLC
      exception while the unmutated
      tests run makes the runner raise `ToolFailure` (exit 4), and no check record is written.
      The plan (§5) has exit 3 for an invalid baseline. Options: (a) record the check with
      `baseline_ok = false` and the fault message, exit 3; (b) keep exit 4 (the tool could not
      tell whether the tests pass). Recommendation: (a): the fault comes from the user's FB or
      tests without any mutant, so it is the baseline that is invalid.
- [x] **A mutant that compiles in c4-cli but fails the CODESYS 3.5 build** **(decided 2026-12-13, release review: (a) until a case is seen, then (b))** (review; the plan is
      silent): only the c4-cli gate turns a mutant into `compile_error`. If the 3.5 build of the
      gated harness fails, the whole run fails (`ToolFailure`, exit 4). Not seen on R1-R6.
      Options: (a) as now; (b) map the 3.5 build messages to mutants like the gate, and retry
      without them; (c) bisect the mutants. Recommendation: (a) until a case is seen, then (b).
- [x] **Warnings in the c4-cli gate** **(decided 2026-12-13, release review: keep; record a real warning when the author has an example)** (provisional, review H2): c4-cli's messages carry no
      severity word, and implicit narrowing conversions are errors in c4-cli (recorded probe,
      `c4cli_r6_conversion_errors.log`), so no warning output has been recorded. The gate drops
      the "will be reported in future versions" messages and compares the number of messages
      with a location to `Build complete -- N errors`; a mismatch (a warning with a location)
      fails the run (`ToolFailure`) instead of marking mutants. Options: keep; or record a real
      warning (the author knows one c4-cli emits) and tell warnings apart by their text.
      Recommendation: record one when the author has an example.
- [ ] **Clean-room cases pending realignment** (provisional, review M2):
      `tests/unit/platforms/codesys/conftest.py` marks the 4 `TestFbHelperDeclarations::
      test_the_declaration_forms_that_keep_the_original` cases as strict `xfail`: they encode the
      quirk the review removed (`:= init` and `ARRAY OF` now redirected; pointer/reference only is
      now an error). The builder may not edit the tester's file, and the pre-commit unit hook
      would block every commit. Delete the conftest entries when the tester realigns the cases.
      Phase 4b: those 4 cases are gone (realigned) and main had no such conftest; the file is new
      in phase 4b and holds the 7 `test_plcservice.py` cases superseded by contract P-4b1 (listed
      in `docs/contracts/codesys-plcservice.md`). Same rule: delete the entries when the tester
      realigns the cases.
- [ ] **Gate scope questions** (review; also under "Gate changes for the author" in the phase 4
      report): (1) `platforms/codesys/plcservice.py` is in `do_not_mutate`, but plan §6.3 exempts
      only the subprocess wrapper (`backend.py`); plcservice also decides (status polling, the
      systray fallback). (2) The 8 copied CODESYS modules are excluded from `ruff format` (kept in
      the pinned layout for the §9.2 diff) and carry lint exemptions. (3) `ToolBackend` /
      `_tool_backend` and the OS lock primitives (`_try_lock`, `_unlock`) are `# pragma: no
      cover`. Options per item: keep, or narrow. Recommendation: (1) mutate plcservice's
      decisions with the commands faked (its tests already fake them); (2) keep until the phase 4
      review is closed, then reformat once in a commit of its own; (3) keep: they only call the
      tools and are exercised by `pytest -m codesys` and the real lock test.
      Phase 4b: (1) done (plcservice.py left `do_not_mutate`); (3) kept, and `_tool_backend` moved
      to `backend.tool_backend` (no cover, with `ToolBackend`); (2) is gate clean-up work.

Phase 4 mutation triage (open; see "Mutation gate (triager)" in `docs/phase-reports/phase-4.md`):
- [x] **Older exclusion rows hide killable mutants** **(decided 2026-12-12, checkpoint 6: (a) drop the pragmas, survivors left on purpose; done on `checkpoint6-gates`: pragmas and rows gone, the 13 equivalents are survivors left on purpose, `docs/phase-reports/checkpoint6-gates.md`)** (found 2026-12-10 while applying the author's
      rule "no pragma hides a mutant a test kills", round 2 of the checkpoint 3 clean-up). Rows 11
      (fixed), and 50-52 of the first version (fixed) were removed. The same check (a static
      comparison of mutmut's mutants with and without pragmas) shows collateral in rows 1-8, 10 and 13:
      `data = None` / `encode(None)` / `decode(None)` next to the `"UTF-8"` spelling (rows 3, 4, 5, and
      `mutant_id` in `mutation/ids.py`); `json.dumps(separators=None)`, `ensure_ascii=None`, the dropped
      arguments and `ensure_ascii=False -> True` (rows 1, 2); `with_suffix(None)`, `tmp = None`,
      `encoding=None` and the dropped `encoding` of the two `write_text` calls (rows 6, 7, 8, 13);
      `Session(..., None)` and the dropped arguments (row 10). Options: (a) drop each pragma and
      list the equivalent as a survivor left on purpose (as done for row 11); (b) keep. Recommendation:
      (a), by the owners of those files (`app/`: package A). Not changed here.
- [x] **Rows 53-55 now hide mutants that WSL tests can kill** **(decided 2026-12-12, checkpoint 6: (a) drop the three pragmas and rows; done on `checkpoint6-gates`: all 120 mutants of the four functions killed, `docs/phase-reports/checkpoint6-gates.md`)** (triager, checkpoint 3 clean-up,
      2026-12-11). The three rows rest on "runs only on Windows; mutmut runs in WSL, where the
      block is never executed". That is no longer true. The H-U6 tests (`test_harness_checkpoint3.py`)
      run the `robocopy` block in WSL, with the module's `os` replaced (row 53). The lock tests of
      f746d44 run the `msvcrt` calls with a stand-in `msvcrt` (row 55). Clause S-U2 asks for the
      same for `taskkill` (row 54). Options: (a) drop the three pragmas and rows, and let those
      tests kill the mutants; (b) keep (the author's earlier decision). Recommendation: (a), once
      the S-U2 tests exist. Not changed here: the brief says to leave rows 53-55.
- [ ] **Redundant code in copied modules, shown by equivalent mutants** **(decided 2026-12-12, checkpoint 6: kept for release 1; revisit after release 1)** (triager, checkpoint 3
      clean-up; proposals only, the code is copied). (1) `scriptengine._run_script`: `--noUI` is
      always appended, so `headless` is always true. The `else cmd` of `command = ... if headless
      else cmd` and the `headless and` of `if headless and profile_name` are dead (mutants 215,
      217). (2) `_run_script`: `"_"` in `character in ("_", "-")` changes nothing, because any other
      character becomes `_` anyway (mutant 12). (3) `results._baseline_failures`: `detail` is never
      `None` there (the test case has a failure or an error), so `if detail is not None else ""` is
      dead (mutants 56, 65). Options: simplify as changes beyond §9.0, or keep. Recommendation:
      keep for release 1 (each costs one survivor, no behaviour).
- [ ] **Three new-code equivalent survivors** **(decided 2026-12-13, release review: (1) and (2) after release 1; (3) kept)** (checkpoint 3 clean-up). (1) `runner._tool_backend`
      2: decided 2026-12-10, "`_tool_backend` moves into `backend.py`". Not done by the gate
      clean-up, because phase 4b changes `runner.py`; whoever owns `runner.py` next should do it.
      (2) `runner.CodesysRunner._original` 42, `_Original(None, False, ...)` on a failed compile:
      the folder is read only for a compiled original. One constructor call for both paths
      (`_Original(folder, compiled.ok, messages, inventory, versions)`) would make the mutant
      killable. Same owner as (1). (3) `outcomes.diagnostics` 7, `while index <= len(lines)`: at
      `index == len(lines)` `_locations` finds nothing and the loop ends. A pragma would also hide
      `len(None)`, so it stays a survivor. Recommendation: (1) and (2) in phase 4b or the next
      `runner.py` change; (3) keep.
- [x] **Two contrived triage clauses** **(decided 2026-12-12, checkpoint 6: (b) drop the two tests, accept the two survivors; done on `checkpoint6-gates`: tests dropped, clauses marked "not tested by author decision 2026-12-12"; see `docs/phase-reports/checkpoint6-gates.md` for the two mutants)** (checkpoint 3 clean-up): S-U6 item 6 (a marker holding
      `٣`, U+0663) and the read half of M-U2 (a manifest holding `Łódź`). Each kills one
      encoding mutant of a file that mt4plc itself writes in ASCII. Options: (a) the clean-room
      tester writes them; (b) the author accepts the two as survivors left on purpose.
      Recommendation: (a), they are cheap. The author may choose (b).
- [x] **The `MUT_RUNNER` state-12 fix is not compiled yet** **(decided 2026-12-12, checkpoint 6: compiled and confirmed on R6 in the phase 4b acceptance batch, 2026-12-11)** (checkpoint 3 clean-up, 2026-12-10):
      state 12 now uses `RIGHT(<name>, <n>) = '<instance>'` instead of `FIND(...) > 0` (clause H-U1).
      The unit tests pin the text only. Whether CODESYS compiles it and the suite names end with the
      instance name as assumed is for the phase 4b R6 `check`/`run` to show. If a suite name does
      not end with its instance name, the fallback is `FIND(...) > 0` with a following-character
      test. Recommendation: confirm on R6 before the next release.
- [x] **Build leftovers in a fixture break the R6 tests.** **(decided 2026-12-12, checkpoint 6: (b) a test with a clear message and (c) a rule in AGENTS.md; done on branch checkpoint6-followups: `tests/test_fixtures_clean.py`, AGENTS.md "CODESYS")** After the phase 4 merge, `nox -s tests`
      on main failed (18 failed, 6 errors in `test_harness.py`, `test_harness_triage.py`,
      `test_runner.py`): `tests/fixtures/reference/R6_handmade/R6_handmade.fbsdev` held git-ignored
      `.library-cache/` and `Application.iecapp^/.compileContexts/` from a c4-cli build run on the
      fixture itself (2026-12-07 12:47). The tests copy the fixture folder whole. Moved aside (kept in
      the orchestrator's scratchpad), then 3416 passed. Options: (a) the fixture copies
      (`shutil.copytree`) ignore generated folders; (b) a test that fails with a clear message when
      a fixture holds them; (c) keep, and never build in `tests/fixtures`. Recommendation: (b), plus
      (c) as a rule in `AGENTS.md`.
- [x] **`platforms` below the 85 % mutation gate.** Resolved by (1): run 7 (7391f1c) gave
      93.78 %, gate passed. Proposals (2) and (3) no longer block the gate; they stay open for the
      author as cleanups (checkpoint 3). As it was: most undetected mutants are in copied modules,
      whose tests only the clean-room tester writes (426 of them have no test at all in WSL: the
      `_run_script` stand-in is a Windows `.cmd`). Proposals, author to decide: (1) the clean-room
      tester writes the tests of the new contract clauses (`docs/contracts/codesys-*.md`,
      "Mutation triage clauses (phase 4)") and ports the stand-in to POSIX (clause S-T7);
      (2) the equivalent mutants listed in the report become rows of
      `docs/mutation-exclusions.md`; (3) the Windows-only branches (robocopy, `taskkill`, the
      lock's `msvcrt` calls, `to_extended_path`'s `nt` branch) are either tested with a patched
      `os.name` where that is safe (clause L-T2) or listed as exclusions / moved into small
      `do_not_mutate` modules. Recommendation: (1) and (2) first, then decide (3) on the numbers.
- [ ] **Rendered CoUnit tests are written with the platform's newline** **(decided 2026-12-13, release review: (a), after release 1)** (`runner._write_rendered`:
      `encoding=ENCODING`, no `newline`), so on Windows they get CRLF, against the "mt4plc writes
      no CR" rule of phase 1. c4-cli compiles either. Options: (a) add `newline="\n"`; (b) keep.
      Recommendation: (a), with a test under `windows_text_defaults`.
- [x] **Hypothesis deadline flake** in `tests/unit/plcverif/test_harness.py::
      test_harness_structure_invariant`: done in phase 5b (author: a larger deadline). The test
      has `deadline=timedelta(seconds=2)`: about 60 times the typical worst example (1-33 ms).
- [x] **Open points in the triage clauses** **(done 2026-12-10: contracts H-U2..H-U5, L-U1, L-U2 and the L-T2 example; the mixed paths of L-T3 are fixed as L-U1, a change beyond §9.0)** (from the clean-room testers; the contracts are not
      changed yet, the tests leave these unpinned or take the behaviour as found). Options per
      point: (a) state the behaviour as found in the contract; (b) change the code (a change beyond
      §9.0). Recommendation: (a) for all, except the first, where (b) is worth a look.
      - L-T3: the "same parent" message prints the previous file as an absolute `\\?\` path and
        the second as a relative one.
      - L-T3: a non-`int` interval or priority gets `invalid task fields: <task>` (the type check
        comes first); the clause does not say which reason.
      - L-T2: the clause's example patches the global `os.name`, which also affects pathlib; the
        tester replaced the module's `os` with a `SimpleNamespace`. Reword the example.
      - H-T3: `<body>` is undefined for a non-empty implementation: the raw text between the last
        `END_VAR` and the terminator, blank lines included, is copied.
      - H-T14: the path form in `schedule_runner`'s `FileNotFoundError` is not stated.
      - H-T7, H-T11, H-T12: discovery rejects a header repeated in a comment, so those cases are
        reachable only after discovery (sources changed later, or a hand-built layout).
      - H-T7: the renaming also touches a comment line before the header (`// a comment` becomes
        `// _mut_a comment`).

Phase 4b (open; see `docs/phase-reports/phase-4b.md`):
- [x] **GVLs and DUTs in the CODESYS 3.5 build: refused for now** (author, 2026-12-10; done in
      phase 4b round 2). `check` and `run` on a codesys project that holds a `*.gvl`, `*.enum`,
      `*.struct` or `*.union` object exit 5 (`PlatformNotSupported`, raised by the runner's
      `check` and `prepare` before any tool step), naming the objects and saying that the 3.5 build
      does not carry them yet. An alias is carried and not refused. Reading, the source hash,
      `declarations()` and `init` are unchanged.
- [ ] **Carry GVLs and DUTs in the CODESYS 3.5 build** **(decided 2026-12-12, checkpoint 6: after release 1)** (for later; the refusal above holds until
      then). The copied layout reads only `.st`, `.itf`, `.meth`, `.prop` and `.alias`
      (`layout._SOURCE_SUFFIXES`), so the materialized 3.5 project has no GVL and no DUT other
      than aliases. Recommended fix: extend the layout (read the four suffixes), the conversion
      (a GVL's `NAMESPACE <name> ... END_NAMESPACE` becomes a 3.5 GVL named `<name>`; a DUT's
      `TYPE ... END_TYPE` text as is) and the materialize template (`create_dut` / `create_gvl` in
      the Script Engine). This is a change to copied code (contract clauses, clean-room tests) and
      needs CODESYS runs; add a CoUnit test FB and an `mt4plc.toml` to SampleObjects so that
      `check` and `run` can be tried on it. Then drop the refusal.
- [x] **`mutants generate` on a refused project** **(decided 2026-12-12, checkpoint 6: (a) accept)** (consequence of the refusal; provisional: as
      is). The author's answer keeps `mutants generate` as it is, but `generate` needs a passed
      check of the current sources (`CheckRequired`, exit 2: "run `mt4plc check` first"), and
      `check` now refuses such a project, so `generate` cannot run on it either
      (`tests/unit/cli/test_cli.py` shows this). Options: (a) accept it until the 3.5 build
      carries GVLs and DUTs; (b) let `generate` run without a check when the check is refused for
      this reason. Recommendation: (a); generated mutants could not be run anyway.
- [x] **`check --timeout`** (author, 2026-12-11; done in phase 4b round 2): same meaning and
      default (60 s) as `run --timeout`; it bounds the baseline PLC run. `Runner.check` takes
      `timeout_s`; a reused (cached) check is not run again, whatever the timeout.
- [x] **SampleObjects source forms** (checked in phase 4b round 2 with c4-cli, under the lock):
      the author's unchanged project (sources only) builds with 0 errors, but only because nothing
      refers to the enumeration or the structure. Once they are used, c4-cli rejects the forms the
      IDE saved: the enum `TYPE sampleEnumeration : INT ( enum_member := 0 );` (even the author's
      own one-member file: c4-cli reads `INT ( ... )` as a subrange, "Border 'enum_member := 0' of
      array is no constant value") and `TYPE sampleStructure : INT STRUCT ... END_STRUCT`
      ("':= or ;' expected instead of 'STRUCT'"). So c4-cli and the IDE disagree; the fixture keeps
      the usual forms (`TYPE e : ( ... ) INT;`, `TYPE s : STRUCT ... END_STRUCT`), which c4-cli
      builds. The 10 errors of the first fixture build: 5 from the enum form, 3 follow-on errors
      where `PLC_PRG` uses the enum, 2 from the GVL variable `limit` (read as the standard function
      `LIMIT`). Possibly worth a report to CODESYS (author).
- [ ] **GVL text in `declarations()` keeps `NAMESPACE` and `{attribute ...}` lines** (for work
      package C): the CODESYS 4 GVL is `NAMESPACE <name> VAR_GLOBAL ... END_VAR END_NAMESPACE`,
      and its variables are used qualified (`sampleGVL.step`). PLCverif needs plain
      `VAR_GLOBAL` and unqualified names, or a struct instance. `declarations()` returns the text
      as stored. Recommendation: the PLCverif step rewrites it (C decides how).
- [x] **Flaky clean-room process tests under load** **(decided 2026-12-12, checkpoint 6: the clean-room tester widens the stand-in margins; done 2026-12-12 on `cleanroom-timing-margins`: the TestKillingTheTree stand-in waits until killed (`hang(120)`, was 8 s) with a 6 s timeout (was 2 s); the `HANGING` tree test and the timeout/output test in `TestWaiting` use 6 s (was 3 s); S-4b4's "short class limit" test uses a stand-in that stays up until killed (was 2 s against 1 s); four tests that need the stand-in's output before a 2 s timeout now use 6 s (triage, triage_checkpoint3); assertions unchanged)**: `test_scriptengine.py::TestKillingTheTree`
      cases (taskkill stand-ins with 2 s timeouts) failed in several runs during phase 4b (one
      case per run, most often `test_a_taskkill_that_cannot_start_leaves_run_script_as_an_os_error`
      with a missing `rec.json`; once `test_a_timeout_kills_only_the_started_process_tree`, a
      missing `pids` file after the 3 s timeout), and pass when run alone. Environmental (load on the
      machine); for the clean-room tester: longer stand-in timeouts. Not loosened here.
      Phase 4b triage: one more, `test_scriptengine_phase4b.py::TestRunScriptTimeoutSeconds::
      test_the_same_slow_job_times_out_with_the_short_class_limit` (S-4b4: a stand-in that ends
      after 2 s against a 1 s limit) failed once in mutmut's stats run in WSL with "DID NOT RAISE"
      and passed in the two runs before and after, alone and with all codesys tests.
      `_run_script` asks whether the process has ended before it compares the time with the
      deadline, so a stall of the test process of about 1 s past the deadline makes it return the
      finished job normally. Same recommendation: a wider margin (e.g. a stand-in that ends after
      10 s), by the clean-room tester.
- [x] **OS and version-control files in the application folder** **(decided 2026-12-12, checkpoint 6: confirmed as is)** (provisional, phase 4b code
      review; author to confirm). The object-kind allow-list refused `Thumbs.db`, `desktop.ini`,
      `.gitkeep` and other dot-files as unknown kinds, so every command exited 5. Now every file
      or folder whose name starts with `.`, and `Thumbs.db` / `desktop.ini` (case-insensitive),
      is skipped: not refused, not read, not hashed (as before the allow-list). Question: confirm,
      or name other files to skip (e.g. `*.bak`, `*~`, `*.orig`). Recommendation: confirm as is;
      add names when a user meets one.
- [x] **`verify` on a project with GVLs or non-alias DUTs** **(decided 2026-12-12, checkpoint 6: refuse for now; later (a), the PLCverif step rewrites GVLs and strips attributes)** (provisional, phase 4b code review).
      `Project.declarations()` returns the GVL, enum, struct and union texts as stored, and
      `plcverif/sources._declarations` includes every text without a `TYPE` match, so a GVL
      (`{attribute 'qualified_only'}`, `NAMESPACE`) and an attributed enum would go into every
      PLCverif job. For now `verify` refuses such a project like `check` and `run` (exit 5, the
      same message), through a new provisional hook `Platform.refuse_unsupported` (codesys:
      `runner.refuse_unbuilt`; default: refuses nothing). `declarations()` is unchanged. Revisit
      with the item "Carry GVLs and DUTs in the CODESYS 3.5 build" and the work package C item on
      the GVL text: options (a) PLCverif rewrites GVLs (plain `VAR_GLOBAL`, unqualified names)
      and strips CODESYS 4 attributes; (b) PLCverif gets only the declarations the analysed POUs
      use. Recommendation: (a), with (b) if jobs get slow.
- [x] **A `RUNTIME ERROR` without a readable `OperatingState`** **(decided 2026-12-12, checkpoint 6: keep: fail and blame no one)** (provisional, phase 4b code review).
      The run job writes `RUNTIME ERROR` for the exception state (bit 32) and also for an online
      call that timed out in any other nonzero state; the runner now counts only bit 32 as a
      runtime fault (failed baseline in `check`, exclude advice in `run`) and fails any other
      state with a `ToolFailure` that blames neither the tests nor a mutant ("the PLC did not
      answer in time (OperatingState <n>) ...; run again"). The state comes from the job's
      separate `OperatingState: <n>` line (recorded as a number, e.g. 4129); the run template is
      unchanged. When that line is missing or not a number, mt4plc cannot tell the two cases
      apart and also fails with a `ToolFailure` that blames no one. Options: keep that; or treat
      it as a runtime fault, as before. Recommendation: keep it (a rerun is cheap; a wrong
      "exclude this mutant" is not), and revisit if a recorded log ever shows such a line.
- [x] **How long the restart waits for the virtual PLC to stop** **(decided 2026-12-12, checkpoint 6: (a) keep 120 s)** (provisional, phase 4b round
      3b; author to confirm the value). Since the restart must reach `STOPPED` (decided
      2026-12-10), a slow stop is fatal. In the round 3 re-check the stop phase gave up after
      the 20 s `timeout` while the service was `STOP_PENDING`; it was `STOPPED` about a minute
      later (free memory about 2.2 GB). The stop phase now has its own bound,
      `plcservice.STOP_TIMEOUT_SECONDS = 120` (the start keeps `timeout`, 20 s); a normal stop
      still ends the wait as soon as `STOPPED` is seen, so the value only delays the failure of
      a stop that really hangs. Options: (a) keep 120 s (1.5 times the slowest stop seen);
      (b) 90 s (the coordinator's first figure, little margin over 80 s); (c) make it a `.env`
      setting; (d) on a stop that hangs, kill the runtime process instead of failing.
      Recommendation: (a); revisit with (c) if a slower machine needs more.
- [x] **Stale mutmut stats after a merge** **(decided 2026-12-12, checkpoint 6: (a) always fresh stats; done on branch checkpoint6-followups, provisional in how: see "Fresh mutmut stats" below)** (gate tooling; phase 4b triage, round 2). `nox -s mutate`
      keeps the clone's `mutants/mutmut-stats.json` (which tests reach which function), and
      mutmut collects stats again only for test files that changed. After the main merge, the
      run on 1094d96 reported 4 `results._local_name` mutants as "no tests" (a function new from
      the merge, reached by unchanged tests) and 3 more undetected mutants that fresh stats
      killed (one in `counit`, one in `scriptengine`, besides the one my new test killed); the
      gate still passed, so nothing was hidden this time, but a score could be too low or a
      survivor false. Any commit can cause it (a new helper called from code that unchanged
      tests reach), not only a merge. Options: (a) `tools/mutate_wsl.sh` always moves the stats
      file aside, so mutmut collects fresh stats (one traced test run, a few minutes; the cached
      results stay); (b) only when `src/` changed since the clone's previous commit; (c) keep,
      and let the triager rerun the undetected mutants with fresh stats (done here).
      Recommendation: (a).
- [ ] **Fresh mutmut stats: emptied durations, not a moved file** **(confirmed 2026-12-13, release review; fix the `.prev` backup after release 1)** (provisional, checkpoint 6
      follow-ups; agreed with the coordinator, for the author to confirm). Moving
      `mutants/mutmut-stats.json` aside, as answer (a) put it, makes mutmut 3.10 take its
      full-run path (`collect_or_load_stats` with no file loaded), which skips
      `_forget_tests_in_changed_files` (resets every cached verdict of a function an edited test
      file covered), `_reset_results_for_test_changes` (reruns survived and no-tests mutants that
      new tests reach) and `_apply_config_change_invalidation`. The cached verdicts would then
      never be invalidated by test changes: a kill by a dropped test (the five `FB_Maß` tests,
      the two contrived ones) would still count, and a triager's new killing test would not be
      seen. Built instead: `tools/gates.py fresh-stats mutants` (called by `tools/mutate_wsl.sh`
      before each run) copies the file to `mutmut-stats.json.prev` and empties its
      `duration_by_test`, keeping every other key. mutmut lists the tests it has stats for as
      the keys of `duration_by_test` (`runners/harness.collected_test_names`), so every test is
      new and traced again, on the incremental path that keeps the three resets. Side effect:
      every survived and no-tests mutant of a function some test reaches is rerun on each run
      (`_reset_results_for_test_changes` with every test new); killed results stay. Not yet
      seen in a real run (no mutation run in this package): the first `nox -s mutate` should
      print "Found <all> new or changed tests, rerunning stats collection". Options: (a) keep
      this; (b) the literal move, accepting the lost resets; (c) the literal move plus a reset
      of every cached result (a full rerun each time). Recommendation: (a).
      **First real runs (checkpoint6-gates, 2026-12-12):** every run printed "fresh-stats: 4118
      tests forgotten" and mutmut "Found 4118 new or changed tests, rerunning stats collection"
      (about 2.5 min at one job); the incremental path also named the changed test files. One
      flaw: when a stats collection fails (here the `ResourceWarning` flake below), the stats file
      stays emptied, and the next `fresh-stats` ("0 tests forgotten") copies that empty file
      over `mutmut-stats.json.prev`, losing the last good stats (the run itself is still right).
      Fix proposal: `fresh-stats` leaves `.prev` alone when the file has no durations.
- [x] **A `ResourceWarning` flake gives false kills in `scriptengine._run_script`** (triager,
      checkpoint6-gates, 2026-12-12). `_Drain.collect` leaves a stream to its daemon reader
      thread when the thread is still blocked (a grandchild holds the pipe, the S-U6 timeout
      tests with `_short_drain_join`). When that thread ends later, the unclosed stream is
      collected during whatever test then runs, and `filterwarnings = ["error"]` fails that test
      (`PytestUnraisableExceptionWarning`). In WSL it broke 2 of 4 mutmut runs (clean tests,
      stats), and in mutmut's per-mutant order of `_run_script`'s tests the **original** code
      fails at `TestSU6Traceback::test_the_error_file_is_read_as_utf8_with_replacement[timeout]`
      after 106 passes: every `_run_script` mutant no earlier test kills counts as killed
      (`_run_script` 317 is one; how many others is unknown), so the `platforms` score may hold
      false kills. Options: (a) `_read` closes its stream in a `finally` after EOF (a change of
      the copied module beyond §9.0); (b) the S-U6 timeout tests wait for the reader threads
      (clean-room tester); (c) keep. Recommendation: (a), then rerun the `_run_script` mutants.
      **Fixed in the code (author 2026-12-12, "fix the flake first"; branch `fix-drain-flake`,
      `docs/phase-reports/fix-drain-flake.md`):** option (a). Each reader closes its stream in a
      `finally`, and `collect` only joins; contract clause S-U10. The leaking test is
      `TestSU6TimingAndTheMarker::test_the_timeout_check_is_greater_or_equal_to_the_deadline`
      (timeout 0: the kill can land before the stand-in reads its parent, so it hangs its full
      60 s holding the pipes). WSL, mutmut's `_run_script` test order, 4 parallel runs: 7 of 8
      runs failed before, 0 of 40 failed with the `TextIOWrapper` warning after (1 of 40 failed
      once on an unrelated `unclosed scandir iterator` warning, not reproduced). Then open:
      the clean-room test of S-U10, then a triager rerun of the `_run_script` mutants (mutant
      317 should then show as a survivor, decision 3).
      **Resolved (triager rerun, 2026-12-12, `docs/phase-reports/fix-drain-flake.md`, "Mutation
      rerun (triager)"):** S-U10 tested (056f065, 8d49c67); in WSL, mutmut's `_run_script` test
      order on the unmutated code passed 21 of 21 runs (1 alone, 20 as 4 in parallel); mutant 317
      is now a survivor. The two follow-ups below are new.
- [ ] **A `_Drain` reader that fails before its `try` leaves its stream open** **(decided 2026-12-13, release review: (a), after release 1, with the S-U11/S-U12 tests)** (triager,
      fix-drain-flake rerun, 2026-12-12; copied code, proposal only). `_Drain._read` sets up
      `text`, `pipe` and the decoder before the `try`/`finally` that closes the stream. The real
      code never fails there, but 17 mutants do (`_Drain.__init__` 5, 6, 8, 9, 12, `_Drain._read`
      1, 3, 4, 5, 9, 10, 14, 15, 16, `_run_script` 234, 240, 243): a test fails first (a kill),
      then the unclosed streams raise `ResourceWarning`s in pytest's own `unconfigure`, mutmut's
      worker exits 35 and the mutant counts as **suspicious** (undetected in the gate), twice in a
      row. Before the fix `collect` closed these streams and they were killed. Options: (a) start
      the `try` at the top of `_read` (and close the stream in the `finally` also when the setup
      fails; S-U10 item 1 "also when reading fails" would then cover the setup), a further change
      of the copied module beyond §9.0; (b) keep, and accept 17 undetected `platforms` mutants
      (about 0.3 points). Recommendation: (a), then rerun these 17 by name.
- [ ] **mutmut never runs the S-T10 test for the `daemon` mutants** (triager, fix-drain-flake
      rerun, 2026-12-12). `_Drain.__init__` 7, 10, 11 (`daemon=None`, dropped, `False`) fail
      `test_reader_threads_do_not_keep_python_alive` when it runs with them active, but that test
      calls `_Drain` only in its child process, so mutmut's stats do not map it to `_Drain` and
      the mutants survive. Contract clause S-U12 asks the clean-room tester to also construct a
      `_Drain` in the test process. Then rerun these 3 by name.
- [ ] **Clean-room tests for S-U11 and S-U12 are not written yet** **(decided 2026-12-13, release review: after release 1, together with the `try` change)** (deferred by the author,
      2026-12-13: "leave them in to-do and do phase 7"). S-U11 covers `_run_script` 345, 347, 348,
      351, 352 (the `CompletedProcess` after a marker with code 0; on POSIX only the code-0 path
      without a marker is tested). S-U12 is the item above. Next: the clean-room tester writes
      both from `docs/contracts/codesys-scriptengine.md`, then a triager reruns those 8 mutants
      (and the 17 of the item two above, if (a) is taken) by name.

Phase 5 (open; see `docs/phase-reports/phase-5.md`):
- [x] **`Project.declarations()`** **(confirmed 2026-12-13, release review)** (provisional, shared interface): PLCverif needs the project's TYPE
      and GVL sources (R3's `oscat_delay_buf` alias). The plan has no way to list sources that are
      not POUs, so `declarations()` was added to the `Project` protocol. It returns the texts of the
      `*.st` / `*.alias` objects that are not POUs, in path order. Options: (a) keep it; (b) let
      `resolve` also return types; (c) PLCverif reads the project folder itself. Recommendation:
      (a). Phase 4 may want to list GVL and DUT suffixes here too.
- [x] **Helper mutants are judged on the target, transitively** (author 2026-12-10: keep; the
      difference is noted in `plcverif/sources.py` and `docs/contracts/plcverif.harness.md`, phase
      5b): every POU on a call
      path from the target to the mutated helper gets a renamed copy (`<name>_Mut_<id>`). The CoUnit
      harness reaches only direct calls, so for a helper that is two calls deep, PLCverif may
      report a counterexample that no CoUnit test can observe. Options: keep the transitive rule,
      or limit it to direct calls, like the harness. Recommendation: keep the transitive rule
      (that is the FB's real behaviour), and note the difference in the report.
- [x] **POUs shared by several targets** **(done in phase 6: `--target` with verdicts scoped per
      target, author 2026-12-10; the owner rule below is kept, applied to the selected owners in
      whose scope the mutant is live)** (provisional; changed by the phase 5 review): a mutant is
      analysed against one owner: the target whose FB is its POU, else the first owner (config
      order) whose FB reaches the POU through its calls. If no owner reaches it (a helper only a
      METHOD or the test FB calls), the result is `source_generation_error`, never a verdict.
      (Before the review it was always the first owner; an owner that did not call the helper
      compared the FB with an unchanged copy of itself, and PLCverif "proved" it `equivalent`,
      which overrode a CoUnit kill.)
      **Consequence still open:** a shared helper's `equivalent` verdict comes from one owner only,
      and it overrides the run verdict for every target. If another owner's tests can observe the
      change, the mutant is reported equivalent although it is not equivalent there. Options:
      (a) one owner, as now (most reversible; no schema change); (b) analyse every owner that
      reaches the POU and record `equivalent` only if all agree (several results per mutant,
      a session schema change); (c) a `--target` option, with the verdict scoped to that target.
      Recommendation: (b) together with the staleness item below; (a) until then.
- [x] **`--mutants` values**: done in phase 5b (author: only `live`). Other values are usage
      errors (exit 2).
- [x] **`verify plcverif` holds the run lock** **(confirmed 2026-12-13, release review)** (provisional): PLCverif does not use CODESYS, but
      it writes under `.mt4plc/work` and to the session. Recommendation: keep it.
- [x] **Emitted plans go to `.mt4plc/plans/<fb>_plcverif_<short id>.csv`** **(confirmed 2026-12-13, release review)** (provisional; the plan
      gives no path). The writer goes through the seam `app.verify.write_plan`, which uses
      `mt4plc.plans.write_csv`. Recommendation: phase 3 confirms that this is its writer, or
      switches the seam to it.
- [x] **`config/env.py`** **(confirmed 2026-12-13, release review)** (new in phase 5; dotenv lookup order: environment, then the project
      folder, then the repo root). Phase 4's branch has its own `config/env.py`. Phase 5's handles:
      `KEY=VALUE`, `export`, `#` comment lines, ` #` inline comments after unquoted values, single
      or double quotes (with an optional `# comment` after them), a leading UTF-8 BOM, CRLF, last
      key wins, empty value = unset; no escapes decoded (a backslash in double quotes stays, which
      differs from python-dotenv) and no `${VAR}` expansion. Recommendation: the orchestrator keeps
      one reader when merging, and keeps these tests (`tests/unit/config/test_env.py`).
- [x] **METHOD / PROPERTY mutants** (done in phase 5b: left out of verify's selection; a log line
      names how many live ones were skipped and why) cannot be compared yet: the harness compares POU bodies, so
      they get `source_generation_error`. Options: emit the children with the FB (STEP 7 SCL has
      no methods), or exclude them from verify. Recommendation: exclude them from the selection,
      with a message, once the author confirms.
- [x] **Staleness of analyses** **(done in phase 6: each analysis result records its target and
      `sources_hash`, one hash over its job's sources; `app/jobs.py` builds the job again to compare.
      Schema 1 analyses are always stale)**: an analysis records the hash of the mutated POU only
      (`AnalysisResult.pou_hash`, compared by `model/status.derive` with that POU's current hash).
      But an `equivalent` verdict depends on the whole source set. So it does not go stale when:
      - for a helper mutant, the target FB or a POU on the call path changes;
      - for a target-FB mutant, a helper it calls, or a TYPE or other declaration it uses, changes.

      Options: record one hash of the whole source set (every POU and declaration written for the
      job) and have `derive` recompute it. That is a session schema change (a new field) plus a
      status change that needs the resolver, so it is not small; it was not done in the review.
      Recommendation: do it in phase 6 with the report work, together with the shared-POU item
      above.
- [x] **R3 cannot be analysed by PLCverif** (done in phase 5b as far as mt4plc can: see the three
      phase 5b items below and `docs/phase-reports/phase-5b.md`): all 23 mutants were `parse_error`. Two STEP 7 parser
      limits cause this: the array alias `TYPE oscat_delay_buf : ARRAY ...`, and `N` as an
      identifier (`buff.N := LIMIT(0, N, 32);`). The campaign saw the same errors. Options:
      rename identifiers PLCverif reserves, and inline array aliases, in
      `normalize`. Recommendation: leave it for after release 1; it is a normalization change to
      copied behaviour.
Phase 5b (open; see `docs/phase-reports/phase-5b.md`):
- [x] **The phase 5 R3 diagnosis was wrong: `N` is not reserved; positional calls are the cause** **(decided 2026-12-12, checkpoint 6: (a) keep the rewrite)**
      (provisional fix). PLCverif's STEP 7 grammar (`Step7Language.xtext` in the PLCverif jar)
      takes a call's parameters either as one unnamed expression or as a list of named ones, so
      `INC1(i, N)` and `LIMIT(0, N, 32)` give `missing ';' at 'N'` and `mismatched input ','`.
      A test job showed that `N` as an identifier verifies. `plcverif/step7.py` now gives the
      parameter names to positional calls of the job's **own** FUNCTIONs that have only
      `VAR_INPUT` parameters (names in declaration order); calls of anything else are left as
      they are. Options: (a) keep; (b) drop the rewrite and accept `parse_error` for such calls.
      Recommendation: (a): CODESYS assigns positional arguments to the inputs in declaration
      order, which is what the named form says.
- [x] **PLCverif's CLI does not resolve standard functions** **(decided 2026-12-12, checkpoint 6: (a) leave for release 1; ask the PLCverif authors (item under "Author"))** (`LIMIT`, `INT_TO_REAL`; found on R3,
      phase 5b). With the alias inlined and `INC1` called by name, all 23 R3 jobs still fail, now
      only on the positional `LIMIT(0, N, 32)` (FT_AVG line 21, DELAY line 22). Test jobs showed
      that the named form fails too ("The called unit '' is not a valid function or function
      block"), and so does `INT_TO_REAL`, positional or named: the PLCverif jar ships a
      `lib/builtin.scl`, but the CLI job does not seem to load it. So R3 stays `parse_error`,
      and each job's detail names the `LIMIT` line. Options:
      (a) leave it (R3 is the only fixture with such calls); (b) mt4plc writes typed helper
      FUNCTIONs for the standard functions a job calls (careful: `LIMIT` with `MN > MX` and the
      conversion rounding must match CODESYS); (c) fix or configure PLCverif's builtin library
      loading (outside mt4plc). Recommendation: (a) for release 1, and ask the PLCverif authors
      about (c).
- [x] **Reserved STEP 7 names** **(decided 2026-12-12, checkpoint 6: (a) keep the derived set)** (provisional; `plcverif/step7.py` `RESERVED_WORDS` and the shape
      pattern). The set is derived from PLCverif's own grammar files (keywords of the lexer that
      the `IdLike` rule does not accept as names, and the address / timer / counter shapes the
      lexer turns into other tokens), minus IEC/CODESYS keywords a CODESYS project cannot use as
      names anyway. Such names are renamed `S7_<name>` in every text of the job and mapped back in
      results and plans. Options: (a) keep the derived set; (b) a smaller set from observed
      failures only. Recommendation: (a); no fixture uses one of these names today, so the
      rename is tested on hand-written sources only.
- [x] **Copied-code tests marked `xfail` for the clean-room tester** (phase 5b): the three rule 3
      cases in `tests/unit/plcverif/test_harness.py` that pin the old behaviour (`'a;b'` cut at the
      first `;`, whitespace-only type or value accepted) are `xfail(strict=True)` until the tester
      rewrites them from clauses HAR-B1 and HAR-B2. *Done: the tester rewrote them in 33f2826; no
      `xfail` is left in `tests/unit/plcverif/` (checked by the triager).*
- [x] **Timing flake in `tests/unit/platforms/codesys/test_scriptengine.py::
      test_a_timeout_kills_only_the_started_process_tree`** **(decided 2026-12-12, checkpoint 6: with the item on flaky process tests; done 2026-12-12: timeout 3 s -> 6 s, see the item on flaky process tests)** (seen once in phase 5b's commit hook
      while a PLCverif job loaded the machine; it passed on the retry). Not phase 5b's code.
      Recommendation: the codesys package's owner looks at its timing margin.
- [x] **mutmut and `plcverif/cli.py`**: plan §6.3 excludes the subprocess wrapper from mutation.
      The `do_not_mutate` list was not changed here (gates are the triager's). Recommendation: the
      triager adds `src/mt4plc/plcverif/cli.py` with this reason. *Closed by the triager: already
      decided by the author on 2026-12-10 (checkpoint 3-5, "Phase 5": `plcverif/cli.py` is not
      added to `do_not_mutate`). Left as it is.*
- [x] **`END_VAR` inside a string or comment ends the PLCverif interface block** **(decided 2026-12-12, checkpoint 6: (a) keep)** (copied
      `plcverif/harness.py` `_interface_variables`; found by the phase 5b triager while settling
      the clean-room tester's HAR-B2 question). The block is read up to the first whole word
      `END_VAR`, also inside `'...'` or `(* ... *)`, so `s : STRING := 'END_VAR';` in a
      `VAR_INPUT` hides that input and every later one. If that leaves no inputs and no outputs,
      the job is refused with "requires I/O declarations"; otherwise the harness silently drives
      fewer inputs (the missing ones stay at their defaults, which can hide a difference). No
      R1–R6 source has such a string or comment. Written into the contract as found (quirk, kept).
      Options: (a) keep (copy-first); (b) skip string literals and comments when looking for
      `END_VAR` (a change beyond §9.0, with a clause). Recommendation: (a) for release 1.

Later:
- About 20 s start-up per c4-cli call and 20–30 s per CODESYS 3.5 start; a persistent session
  (c4-cli lists a JsonRpcService component) is an optimisation after release 1.

#### Phase 6 (reports, scoped verdicts, `run --plan`)

- [x] **Session schema 2: old sessions are migrated, not refused** **(decided 2026-12-12, checkpoint 6: (a) migrate)** (provisional). `mt4plc.session/1`
      is read and written back as `/2`: each run result is split per target by the test FB that
      qualifies each killing test (`<TestFB>.<test>`) and the run's `targets` map; a result whose
      test FB no recorded target names gets target `null` and counts for every target. Schema 1
      analyses get target `null` and no sources hash, so they count for every target and are
      always stale (verify again to refresh them). Options: (a) migrate (done; most reversible:
      a v1 file is only rewritten when the session is next saved); (b) refuse with "re-run";
      (c) keep both schemas. Recommendation: (a).
- [x] **`run --plan` verdicts are not the target's own verdicts** **(decided 2026-12-12, checkpoint 6: (a) as built)** (provisional). The run records
      `override` and `plans`; `model/status.target_verdict` skips the target's part of such a run,
      so a plan tried with `run --plan` changes neither the target's verdict nor the scores, and
      the target's configured tests keep their last verdict. The report's "tests and plans" table
      scores every test FB and plan that evaluated a target, side by side. Options: (a) as built
      (compare plans without changing the verdicts); (b) the latest run wins, whatever its tests.
      Recommendation: (a); a plan that should count goes into the config (`plan = ...`).
- [x] **`run --plan`: which targets run** **(decided 2026-12-12, checkpoint 6: confirmed as built)** (provisional). Without `--target`, only the plan's
      target is evaluated; with `--target`, the plan's target must be among them (else exit 2) and
      the others keep their configured tests. When the filters (`--pou`, `--status`, ...) leave no
      mutant of the plan's target, nothing is run, not even the other targets' mutants: exit 0 with
      `no selected mutant is owned by <FB>, the target of the plan; nothing to run` (the same exit
      as an empty selection; code review, phase 6 round 2). `--dry-run` shows the selection and
      checks nothing.
      The check of the plan's tests (`Runner.check` with the rendered suite, baseline on) is kept
      in `session.plan_checks` per (sources, config, plan); a failed one is not reused. On the
      codesys platform that check is one more CODESYS job per new plan.
- [x] **`run --plan`: what the plan check builds** **(decided 2026-12-12, checkpoint 6: (a) only the plan's suite)** (provisional, merge with phase 4b, 2026-12-12).
      Phase 4b's `Runner.check(suites, project, *, baseline, timeout_s)` builds one harness for
      the suites it is given. `app/run.check_override` gives it the plan's suite only, with the
      baseline and `run --timeout` (none: the platform's default); a baseline that faults on the
      PLC is a failed baseline, exit 3, as in `check`. Options: (a) as built: the other selected
      targets' configured suites are covered by the project's `check`, and the cache key (sources,
      config, plan) stays exact; (b) the run's whole harness (the plan's suite plus the other
      selected targets' suites), which would also catch a clash between the rendered plan FB and
      the other test FBs before the run, but re-runs their baselines (R5: about 8 minutes) and
      makes the cache key depend on the selected targets. Recommendation: (a); the run's own
      baseline still reports a clash (no verdicts for that target, exit 3).
- [x] **The overall verdict over several targets** **(decided 2026-12-12, checkpoint 6: confirmed)** (provisional, see "Decided" 2026-12-11):
      dead if any target's verdict is dead, else live if any is live, else compile_error if any,
      else equivalent if all are, else never-run. Stale: a dead verdict only when every dead
      target verdict is stale; any other when any target verdict is stale. Documented in
      `model/status.py`. Open only for confirmation.
- [x] **A stale `equivalent` verdict cannot be refreshed** **(decided 2026-12-12, checkpoint 6: (a) verify also takes stale equivalents; done on branch checkpoint6-followups, `app/verify._select`)** when its run verdict was `dead` or the
      mutant is not live: `verify --mutants` takes only `live` (author 2026-12-10), and the stale
      equivalent hides the live run verdict. A stale equivalent of a live mutant still counts as
      `equivalent (stale)`, not `live`, so verify does not select it. Options: (a) verify also takes
      the mutants whose verdict in scope is a stale `equivalent`; (b) a stale equivalent falls back
      to the run verdict (then verify selects it as live). Recommendation: (a).
- [x] **`report --html` prints to stdout** **(decided 2026-12-12, checkpoint 6: stdout, as built)** (provisional): redirect it to a file
      (`mt4plc report --html > report.html`). The page is ASCII (other characters as references),
      so the console code page does not matter. `--json` wins over `--html`. Option: `-o <file>`.
- [x] **A target's score in the report** **(decided 2026-12-12, checkpoint 6: confirmed)** uses that target's own verdicts on every mutant it owns,
      the project score each mutant's combined verdict (so a shared helper mutant killed only by
      another target's tests counts as live for this target). Line scores and the kill matrix use
      the combined verdict in the report's scope. Confirm.
- [x] **Runs list ages** **(confirmed 2026-12-13, release review)** are coarse (`<1 min`, `12 min`, `5 h`, `3 d`) in the console and HTML;
      the JSON has `age_s`. The report lists every run that evaluated a reported mutant, `run --plan`
      ones too.
- [x] **`split_by_target` and a `dead` result without killing tests** **(decided 2026-12-12, checkpoint 6: keep)**: a part is dead only when it
      has a kill qualified by its test FB. A runner that reports `dead` without test names (none
      does today) would be recorded as `live` per target. Recommendation: keep; every runner
      reports the failing tests.
- [x] **Case-folding tests with non-ASCII target names** **(decided 2026-12-12, checkpoint 6: (b) drop the five tests, survivors left on purpose; done on `checkpoint6-gates`: the four test functions dropped; 3 of the 5 mutants survive, the two `history_targets` ones are killed by an ASCII test, `docs/phase-reports/checkpoint6-gates.md`)** (phase 6 triager). Five `.upper()` ->
      `.lower()` mutants (`status.history_targets` 2, `status.recorded_tests`,
      `reporting._analyses`, `JobHashes.__call__`) differ only for names whose upper and lower
      case fold differently, such as `FB_Maß` / `FB_MASS`. IEC identifiers are ASCII, but the
      session does not check that, so the mutants are killable; the triager killed them with
      tests that pin "names are folded with `str.upper()`, as `is_for` does". Options: (a) keep
      the tests; (b) drop them and accept the five as survivors left on purpose (no pragma: each
      line has killable mutants too). Recommendation: (a).

#### Phase 7 (docs; found while writing `README.md`, `docs/architecture.md`, `docs/adding-a-platform.md`)

- [ ] **Release 2 needs several test FBs per target; the core has one** **(decided 2026-12-13, release review: in release 2 the core takes a list of test FBs; CODESYS keeps a list of one)** (plan §3.1 shows the matiec
      config `test = ["FB_TEST_1", "FB_TEST_2"]`, §3.4 renders one test FB per plan case). As built,
      `Target.test` is one string (`config/schema.py`, `config/load.py`), and `TestRef.test_fb`,
      `Manifest.test_fb`, `RunResult.baseline` keys and `split_by_target` (killing tests qualified
      `<test FB>.<test>`) all assume one test FB per target. Options: (a) the matiec platform groups
      its test FBs under one suite name (e.g. `TESTS_<fb>`, killing tests `TESTS_<fb>.FB_TEST_n`),
      and the config names them in a platform setting, so the core is unchanged; (b) the core
      takes several test FBs per target (config schema, `TestRef`, `Manifest`, status and report),
      a change outside `platforms/matiec/`. Recommendation: decide together with the open item
      "Release 2 (MatIEC)"; (a) keeps the release 2 done criterion, (b) is the cleaner model.
      Written into `docs/adding-a-platform.md`, "Known gaps".
- [x] **"No change outside `platforms/matiec/`, the registry and the docs" (plan §5 row 8) cannot hold
      for tests and gate config.** **(decided 2026-12-13, release review: read as "no production
      code outside them")** `tests/contract/test_platform_contract.py` lists its platforms
      explicitly (`fake`, `codesys`) instead of taking them from `PLATFORMS`; the release 1
      rejection tests (`tests/unit/config/test_load.py`, `tests/unit/cli/test_cli.py`,
      `tests/unit/platforms/test_base.py`, `tests/e2e/test_pipeline.py`) must go; `pyproject.toml`
      needs an import-linter contract and a pytest marker; `.env.example` new keys. Options: (a) read
      the criterion as "no production code outside them" (tests, fixtures, `pyproject.toml` gate
      config and `.env.example` allowed, each listed in the phase report); (b) make the contract
      tests take every registered platform plus a per-platform fixture registry, so that a new
      platform needs no test edit there. Recommendation: (a), with (b) as an optional clean-up.
- [ ] **A missing tool setting has two exit codes.** **(decided 2026-12-13, release review: PLCverif's becomes a `ConfigError` (exit 2), after release 1)** A missing or wrong CODESYS setting
      (`MT4PLC_C4CLI`, `MT4PLC_CODESYS35`, `MT4PLC_PLC_SERVICE`) is a `ConfigError`, exit 2
      (`platforms/codesys/tools.py`); a missing or wrong PLCverif setting (`MT4PLC_PLCVERIF`,
      `MT4PLC_NUSMV`) is a `ToolFailure`, exit 4 (`app/verify.tool_from_env`). Plan §3.6: 2 is
      usage/config, 4 is tool failure. Options: (a) keep (the README documents both); (b) PLCverif's
      becomes a `ConfigError` (exit 2); (c) both become exit 4. Recommendation: (b): an unset key is
      a configuration problem, as for CODESYS.
- [x] **nox and pre-commit are not project dependencies** **(decided 2026-12-13, release review: keep, as documented)** (`pyproject.toml` dev group has neither); on
      the author's machine they are uv tools. The README now says `uv tool install nox` and
      `uv tool install pre-commit`. Options: (a) keep, as documented; (b) add them to the dev group.
      Recommendation: (a); the nox sessions build their own environments with uv anyway.

### Plan errata found in phase 0 (the plan itself stays unchanged)
- §5.0 says R5's 8 exclusions are in `manual_exclusions.jsonl`; for `HUMAN_DEC_TO_HEX_simple` they are only
  in `campaign.db` (`status = excluded`). R5's `expected.toml` carries them.
- §5.0 says the CoUnit harness supports methods and properties; the old code does not (decided
  2026-12-07: the harness is extended).

### From the plan (§9.4)
- [ ] **Report the c4-cli / IDE enum and struct disagreement to CODESYS** (author, checkpoint 6):
      the IDE saves `TYPE e : INT ( m := 0 );` and `TYPE s : INT STRUCT ... END_STRUCT`, which c4-cli
      rejects once used (see "SampleObjects source forms" under Phase 4b).
- [ ] **Ask the PLCverif authors about the builtin library** (author, checkpoint 6): the CLI job does
      not resolve `LIMIT` or `INT_TO_REAL` although the jar ships `lib/builtin.scl` (all 23 R3 jobs).
- [x] **`plcservice` contract wording** (checkpoint 6: write the behaviour as found; done on
      branch checkpoint6-followups, doc only: P-V1, the new "Polling" paragraph, P-V2): P-V1's
      `check=False` (only falsy is pinned), whether a sleep comes before the first status poll
      (none: the first poll comes at once), P-V2's warning per poll on a failing status query,
      and "decoded as UTF-8 by the fake" (now: the test stand-in decodes as UTF-8).
- [ ] **Licence of mt4plc itself**: TBD (author). Needed before the repo is pushed to the research
      group's GitHub org. Constraint: compatible with fixtures that include GPLv3 sources.
- [ ] **Fixture licences** (TBD, author): G4LTL-ST examples (R1, GPLv3 per the folder name), OSCAT
      (R2, R4), LLM-CodeGen-TestGen self-written blocks (R5, from Koziolek et al.), PLC-BEAD (R3).
      Only matters for a public repo; then add NOTICE.md or replace with fetch scripts.
      Same for `.claude/skills/codesys-python-api/` (scraped CODESYS API reference, 5 MB): fine in
      a private repo; drop it or replace it with a fetch script before going public.
- [x] **Org repo visibility** (decided 2026-12-13: **public**). So the fixture licences, the
      CODESYS API reference and the personal paths below must be handled before the first push.
- [ ] **CI** **(2026-12-13, release review: the plan's full mutation run is done when CI runs mutation on Linux)**: GitHub Actions on Linux calling `nox -s tests` / `nox -s gates`. Open: whether CODESYS
      integration tests ever run in CI (Windows runner, licences, credentials from CI secrets).
      Author 2026-12-13: start minimal, see "Remote repo" below; the rest stays open.

### Remote repo (author 2026-12-13: the org repo exists and is public; CI minimal first)
Author 2026-12-13: noted as needed; not worked on now (the release review comes first). Nothing is
pushed until these are done.

**Author answers 2026-12-16** (advisor's pre-publication checklist):
- [x] Licence: **Apache-2.0** (the research group's usual licence). LICENSE file at the root so GitHub
      recognises it; NOTICE lists contributors ("Contributors to the mt4plc project"), third-party
      code and dependencies.
- [x] History: **kept, but not on `main`.** `main` = one squashed commit of the cleaned tree; the full
      history, rewritten clean (no CODESYS material, no home paths, public author e-mail), goes on a
      separate branch together with the agents, hooks and process documents, as a record of how
      the tool was built.
- [x] Agents and hooks (`.claude/`) leave `main` and live only on that branch. `AGENTS.md` stays
      public on `main` but is rewritten for further work: no mention of the old repo or the plan.
- [x] README: a short AI-assistance note pointing to that branch; not a focus point.
- [x] Org repo: `https://github.com/ftsrg/mt4plc`, empty (2026-12-16: returns 404 when logged
      out, so it is private or not yet visible; make it public only after the clean push).
- [x] `st.g4`: the author's adaptation of `jc211/Siemens-SCL-Antlr-Grammar` for CODESYS syntax.

**New blockers found 2026-12-16:**
- [x] **`st.g4` licence.** The upstream repo (one commit, 2019) has **no licence file**, so by default
      all rights are reserved; 75 % of `st.g4`'s non-blank lines are identical to upstream lines. It
      cannot be published under Apache-2.0 as is (nor can the generated parser). Options: (a) ask
      the upstream author to add a permissive licence (an issue on the repo); (b) base the grammar
      on a permissively licensed one and port the CODESYS changes; (c) write it anew.
      Recommendation: (a) now, (b) if there is no answer.
      **Author 2026-12-16: use it, citing the original repository** (header in `st.g4`, `NOTICE`).
- [x] **CODESYS device descriptions in the fixtures** (`Devices/.devDesc-cache/`, 18 files, CODESYS
      GmbH's XML). c4-cli needs them to compile (fixture `SOURCE.md`). Options: (a) keep them with a
      note; (b) drop them from the history and the tree, and have the fixture copy step fill them in
      from the local CODESYS installation. Recommendation: (b), verified by one CODESYS build.
      **Author 2026-12-16: (b). Done** (`tests/device_cache.py`; `docs/phase-reports/publish-prep.md`).
- [x] **The plan on `main`.** 259 references to "plan §…" / the plan / the old repo in src, tests and
      tools, more in the ADRs and contracts. Options: (a) keep the plan on `main` as a frozen design
      document; (b) only on the history branch, and reword the references. Recommendation: (a).
      **Author 2026-12-16: (a).**

**Done 2026-12-16** (`docs/phase-reports/publish-prep.md`): LICENSE, NOTICE, CITATION.cff, fixture
licences (`tests/fixtures/reference/NOTICE.md`), README (licence, citing, acknowledgements, contact),
the rewritten history and the squashed `main` in `../mt4plc-publish` (built by
`../mt4plc-publish-kit/build_publish.sh`). Left for the author: `nox -s tests` on the public `main`
(stopped for lack of memory), confirming the `.env` password check had a value, the push, the
GitHub description and topics, making the repository public.

**Public means, before the first push:**
- [ ] **The history is published too.** Removing a file in a new commit leaves it in the history,
      so whatever goes public must be clean in every commit: the CODESYS API reference, any fixture
      that may not be redistributed, personal paths. Also public with the history: the commit
      author e-mail on all 412 commits, and the `Claude-Session:` links in the agents' commit
      messages. Options: (a) publish a fresh history (one squashed commit of the cleaned tree;
      the full history stays local); (b) rewrite the history with `git filter-repo` (drop paths,
      replace texts, change the author e-mail); (c) push as is. Recommendation: (a), simple and
      safe; (b) if the per-phase history should be public.
- [ ] **Third-party content inventory.** Each item needs a known licence that allows redistribution,
      with its notice in `tests/fixtures/reference/NOTICE.md`, or a fetch script instead:
      R1 (G4LTL-ST, GPLv3 per the folder name, 576 files), R2 and R4 (OSCAT), R3 (PLC-BEAD),
      R5 (LLM-CodeGen-TestGen, Koziolek et al.), `SampleObjects`, the recorded PLCverif outputs.
      Also `.claude/skills/codesys-python-api/` (scraped CODESYS documentation, copyright of
      CODESYS GmbH: drop it from the public tree, or a fetch script). Also
      `src/mt4plc/analysis/grammar/st.g4`: copied from the old repo with no header; its origin
      (written by the author, or taken from elsewhere) decides its licence.
- [ ] **mt4plc's own licence** (author, open): see "Licence of mt4plc itself" above. A permissive
      licence (MIT or Apache-2.0) for the code works alongside GPLv3 fixtures if those keep their
      own notice (aggregation, the tests only read them); GPLv3 for everything is the simple
      copyleft choice. The research group or university may have a default; check it first.

The three items above (licence, visibility, fixture licences) now block the first push: the
licence must be chosen before it, and the visibility decides the fixture-licence and personal-path
items below.
- [ ] **Who pushes.** `AGENTS.md` says "Never push", and `.claude/settings.json` denies
      `git push`. Options: (a) keep: agents commit and merge locally, the author pushes `main`;
      (b) let the orchestrator push `main` after a merge (change both files). Recommendation: (a).
      Only `main` exists locally; the phase branches were merged and deleted.
- [ ] **Pre-push check (plan §6.4).** Fixtures: no personal paths in tracked files under
      `tests/fixtures` (checked 2026-12-13, clean); credentials were rejected per commit by the
      pre-commit hooks from the first commit. Still to do once: run detect-secrets and the `.env`
      password check over **the whole history**, not only the tree, since the history is pushed.
- [ ] **Personal paths outside the fixtures** (only if the repo goes public): 9 tracked files name
      the author's home folder: the plan, `TODO.md`, `docs/reference-pins.md`, four phase reports,
      and `tools/smoke/s1_c4cli_build.py` / `s4_plc_login.py` (hardcoded source paths). Options:
      (a) leave them in a private repo; (b) before going public, replace them with placeholders, and
      make the two smoke scripts take the path as an argument. Recommendation: (a) now, (b) at publish.
      Now public (2026-12-13): (b) is required before the first push.
- [ ] **Minimal CI** (proposal). One GitHub Actions workflow, on push and pull request:
      checkout, `astral-sh/setup-uv`, Python 3.12, `uv tool install nox`, `nox -s tests`. No
      secrets (the `codesys` and `plcverif` tests are not in `nox -s tests`), no mutation, no
      nightly `gates`, no lint job (pre-commit runs ruff and mypy locally). Open point: the coverage
      gate was only ever measured on Windows; on Linux the Windows-only branches (e.g. `msvcrt` in
      the lock, `CREATE_NEW_PROCESS_GROUP`) are not taken, and a per-package branch gate may fail.
      Options: (a) Linux runner, as the plan says, after one `nox -s tests` run in WSL shows the
      gates pass there; (b) a `windows-latest` runner, the same as the local contract (slower, more
      runner minutes in a private repo). Recommendation: (a) if the WSL run passes, else (b) until
      the coverage question is settled. Later: nightly `gates` on Linux (then mutmut no longer
      needs WSL, plan §6.4), a lint job, and a CI note in the README's Development section.
- [ ] **Release 2 (MatIEC)**: config and validation rules for user-written test FBs (one or several,
      naming, how they are invoked); MatIEC version and build on WSL; the harness design (one build per
      mutant?); gcov in or out.
- [ ] **Optional clean-up**: replace the 3 copied Script Engine templates with one static runner
      plus a JSON job file (§4), only when it can be verified with real CODESYS runs.
- [ ] **Web UI (later release)**: a local server over `app/`, using the event stream, the run lock and
      the report schema (§3.8). Open: framework, and whether it is read-only first.
- [x] **Shared POUs across targets** **(done in phase 6: per-target verdicts, author 2026-12-10;
      the overall rule is "Decided" 2026-12-11, provisional)** (provisional rule in §3.3a): a mutant
      in a POU owned by several targets is evaluated by all their suites and is dead if any kills
      it. Confirm, or choose "per-target verdicts" instead.
- [ ] **Large selections and hangs**: `--batch-size` to split one selection into several CODESYS
      runs; automatic bisection when a run hangs. Not in release 1.
- [ ] **Known limitations to decide on later**: VAR_IN_OUT in the FB under test (currently refused
      at init); conversion time on large projects (SEQUENCE_8 > 3600 s).

## Decided
- 2026-12-13 (author, release review page): **release 1 is accepted, without a tag yet.** The
  release evidence is the changed-only mutation check (`docs/phase-reports/release-review-gates.md`);
  the plan's full mutation run is done once CI runs mutation on Linux. Every remaining provisional
  answer of phases 3-6 is confirmed as built, and the phase 2 interfaces are reviewed. Phase 7
  findings: release 2 widens the core to a list of test FBs; "no change outside" means no
  production code; PLCverif's missing setting becomes exit 2 after release 1; nox and pre-commit
  stay uv tools. After release 1: the `_Drain` `try` change with the S-U11/S-U12 tests, the
  fresh-stats `.prev` fix, LF for rendered CoUnit files, the two `runner.py` clean-ups. Kept: the
  3.5-build and c4-cli warning handling until a case is seen, the third `SC.EXE` survivor
  (`get_codesys_service_status` 11, left on purpose). Reviewed: the gates, R1-R6, the HTML
  reports, the README walkthrough, the docs and ADRs, the phase 2 interfaces. Open: the licence.
- 2026-12-12 (author, checkpoint 6 page): every provisional choice of phases 4b, 5b and 6 is
  confirmed as built, except: **`verify` also takes mutants whose verdict in scope is a stale
  `equivalent`**; **`tools/mutate_wsl.sh` always collects fresh mutmut stats**; **exclusion rows
  53-55 and the pragmas of rows 1-8, 10 and 13 are dropped** (the equivalents become survivors left
  on purpose); **the two contrived-input tests and the five `FB_Maß` tests are dropped** (seven
  survivors left on purpose); **the clean-room tester widens the stand-in margins** of the timing
  tests; **fixture leftovers**: a test that fails with a clear message, plus a rule in `AGENTS.md`;
  **the four `plcservice` contract wording problems** are written as the code behaves;
  **`.claude/hooks/guard.py`** gets formatting and line-length fixes only. Kept: the 120 s stop
  wait, the OS-file skip, GVL/DUT refusal in `verify` (later the PLCverif step rewrites GVLs), GVLs
  and DUTs in the 3.5 build after release 1, the `RUNTIME ERROR` rule, the `SC.EXE` and
  `project` length-guard survivors, `_require_override_ok` as is, the redundant copied code (for
  release 1). Reviewed: the phase 4b acceptance batch, changes 20-23, the code-review behaviour
  changes, the HTML reports, the reference reports, the schemas, the gates.
- 2026-12-11 (author): **`run --plan <id>` overrides the selected target's tests for one run
  only** (the config is not changed). The run records the plan id with its verdicts, so plans can
  be compared. The override suite gets its own check, through the runner's check path, tested on
  the fake platform (no CODESYS in phase 6). Done in phase 6; details and the provisional choices
  in "Phase 6" above.
- 2026-12-11 (phase 6, **provisional**, for the author to confirm): **the overall verdict of a
  mutant over its targets** is dead if any target's verdict is dead; else live if any is live;
  else compile_error if any; else equivalent if all are; else never-run (`model/status.combine`).
- 2026-12-10/11 (author, answers to the phase 4b round 1 report):
  - **GVLs and non-alias DUTs in the CODESYS 3.5 build: refused for now.** `check` and `run` on a
    project holding a `.gvl`, `.enum`, `.struct` or `.union` object exit 5 with a message naming
    them; reading, hashing, `declarations()`, `init` and `mutants generate` stay as they are. The
    fix (layout, conversion, materialize template) is an open item for later.
  - **`check --timeout`** is added, with the same meaning and default (60 s) as for `run`: it
    bounds the baseline PLC run.
  - **Pragma rule (2026-12-10):** no `# pragma: no mutate` may hide a mutant that a test kills or
    could kill. mutmut hides every mutant of a node that starts on the pragma line, including
    `x = None`, `f(None, ...)` and dropped arguments of a call or assignment that contains it. A
    pragma stays only if everything it hides is equivalent; otherwise the pragma and its row go,
    and the mutant is listed as a survivor left on purpose in the phase report. (Applied in phase
    4b round 2: rows 14 and 15 removed.)
  - **Rows 53-55 of `docs/mutation-exclusions.md`** (Windows-only branches, written by work
    package B) stay, under the earlier decision on Windows-only branches (checkpoint 3-5: patch
    `os.name` where safe, exclusion rows for the rest).
- 2026-12-10 (author, during phase 5b): **no `# pragma: no mutate` may hide a mutant that a test
  kills or could kill.** Where a pragma's node would also hide a killable sibling, the pragma and its
  row are dropped, and the equivalent mutant stays a survivor, listed in the phase report with its
  argument. Code is not moved to module level to escape mutation. Applied in phase 5b: rows 20 and 22
  kept (each `""` is alone on its line and hides only its `"XXXX"` mutant); rows 21 (P8) and 23 (P12)
  dropped, leaving 3 equivalent survivors in `plcverif` (`docs/phase-reports/phase-5b.md`, "Survivors
  left on purpose"). Phase 5b's P11 (`textfile.ENCODING`) and P1/P13/P14 (lower-case patterns with
  `(?i)`) are accepted.
- 2026-12-10 (checkpoint 3-5, author). Open items above that these answer are checked off by the work
  package that carries them out (phase 4b, phase 5b, gate clean-up, phase 6).
  - **Phase 3.** counit P1-P6: exclusions for P1, P3, P4, simplifications for P2, P5, P6. The 8
    renderer quirks (E3, E4, E5, E6, E8, E9, E11, E15) stay for release 1. As built: `plan merge`
    origin, the later same-name case renamed, render every time, the rendered store's path length,
    test method names. Rendered CODESYS files are LF. The plan reader stays strict (`--lenient` only
    if real LLM plans need it). `run --plan <id>` is decided in phase 6. The mutation gate gets a
    `core` entry for the top-level modules (`textfile.py`, `errors.py`).
  - **Phase 4.** Source-hash suffixes `.itf`, `.meth`, `.prop`, `.struct`, `.enum`, `.union` and
    `.gvl` (the author saved a GVL: `<name>.gvl`, wrapped in `NAMESPACE <name> ... END_NAMESPACE`).
    GVLs and DUTs are read, not mutated: in the source hash, in `Project.declarations()`, in build
    copies. **ACTIONs:** CODESYS 4 cannot create one (the author could not; c4-cli accepted no
    spelling), so there is no ACTION support, and a project holding an object of unknown kind is
    refused (exit 5) with a message naming it. The sample project
    (`<USERPROFILE>\c4-ws\SampleProject.fbsdev`, sources only) becomes a fixture, and may be filled
    with content. The copied c4-cli classifier is deleted. `<helper>_HMut_<id>` confirmed. CoUnit
    `<error>` counts like `<failure>`. Runtime faults: the user excludes faulting mutants for
    release 1, bisection later, the message says "exception state" when bit 32 is set. `run
    --timeout` bounds the PLC run (default 60 s), and warns while it is not passed through. Build
    work folders: keep the last one. **`check` runs one harness for all targets** (a `Runner.check`
    protocol change). PLC restart without `MT4PLC_PLC_SYSTRAY`: check that the service went through
    STOPPED, else `ToolFailure`, with the "needs MT4PLC_PLC_SYSTRAY" message for non-admins. A
    faulting baseline in `check` is recorded as `baseline_ok = false` with the fault, exit 3. A
    mutant that passes c4-cli but fails the 3.5 build: stays as now (whole run fails), also once a
    case is seen. c4-cli warnings: keep the gate as built; no warning example known. Rendered CoUnit
    tests written with CRLF on Windows: keep. Equivalent mutants in copied modules: exclusion rows,
    plus the two simplifications (harness line 450, layout `_infer_parent_object_name`). New-code
    equivalents: pragmas plus rows, `_tool_backend` moves into `backend.py`. Windows-only branches:
    patch `os.name` where safe, exclusion rows for the rest. Gate scope: mutate `plcservice.py`'s
    decisions with the commands faked; `ruff format` the copied modules once, in a commit of its
    own; `ToolBackend` and the OS lock primitives stay `no cover`. Clause open points: write the
    behaviour as found into the contracts, and look at a fix for the mixed paths (L-T3). **The
    `MUT_RUNNER` `FIND` quirk is fixed** (exact suite names). Reviewed: the copied modules and the
    19 changes beyond §9.0, the CODESYS run log and acceptance batch. **CODESYS batch approved** for
    phase 4b: `check` on R6 with one harness, `run` on R6 with `--timeout`, `check`/`run` on R1 and R3
    (regression), a baseline-fault `check`, the PLC restart check, a c4-cli build of the
    sample-objects fixture. One at a time under the lock.
  - **Phase 5.** P1-P14 as proposed per row; keep the pragma and row 13; `plcverif/cli.py` is not
    added to `do_not_mutate`. Rule 3 quirks: **fix (a) and (c)** as changes beyond §9.0, keep (b).
    Keep `Project.declarations()`. Helper mutants: transitive, and the difference to the CoUnit
    harness is documented. **Shared POUs: a `--target` option with scoped verdicts**, done in phase
    6 together with staleness (one hash over the job's sources). METHOD and PROPERTY mutants are
    left out of verify's selection, with a message. **R3: normalise now** (rename reserved names,
    inline aliases), as part of the PLCverif step. **`verify --mutants` takes only `live`.** Keep the
    run lock for `verify plcverif`. Emitted plan path confirmed. Hypothesis deadline flake: a larger
    deadline.
  - Reviewed and accepted: the phase 2 interfaces, the five R1-R5 snapshots, phase 3's `sorted()`
    change.
- 2026-12-07 (checkpoint 2): the mutant counts per operator and their explained differences against the
  campaign are fine; all 10 spot-checked mutants (`mutants list --with-source`, R1-R6) look right. Reviewed
  and accepted: the two reader behaviour changes from the triage, the tests changed by the review fixes,
  the phase 2 gate changes (incl. scanner-loop timeouts counted as detected), `platforms/codesys`
  importing `mt4plc.textfile`, the four review fixes. The phase 2 interfaces are still to be reviewed
  (Open above).
- 2026-12-07 (checkpoint 2): **CODESYS 4 property layout confirmed** by the author: GET and SET are written
  into one `.prop.st` file as `PROPERTY_GET` ... `PROPERTY_SET` ... `END_PROPERTY`, as the reader
  assumes. No GET+SET fixture will be added.
- 2026-12-07 (checkpoint 2): CODESYS batches approved: phase 3's c4-cli builds of R2-R5 with their
  rendered CoUnit suites; phase 4's acceptance runs (`check` on R1, R3, R6; R4 compile-error
  classification; `run` on R1, R3, R6; R6 single-target and single-mutant rechecks). One at a time under
  the lock.
- 2026-12-07 (author, phase 2 review): **the grammar is fixed** although the plan says "keep the
  grammar": pragmas are `{...}` only (also over several lines), the words TITLE, VERSION, FAMILY,
  AUTHOR, NAME, NON_RETAIN, UNLINKED no longer hide the rest of a line, `=>` is a token, strings
  follow IEC rules (`$` escapes, no backslash escapes). R1–R6 mutant sets and UUID map unchanged.
- 2026-12-07 (author): **unary `+` / `-` stay AOR candidates** (old-tool parity); documented in
  `analysis/candidates.py` and `tests/fixtures/reference/EXPECTED.md`.
- 2026-12-07 (author): **ACTIONs and other `^` objects** are read and mutated in phase 4 with the
  harness; phase 2 skips them on purpose (Phase 4 to-do above).
- 2026-12-07 (author): **the CODESYS source hash is an allow-list** of source files (POU sources and
  the project structure files), not "everything but caches"; connection settings such as
  `Communication.settings.json` are covered by `[codesys]` in the config hash. Built as
  `Application.iecapp` + `*.st` + `*.alias` in the application folder, plus (author, same day)
  `Libraries.json`, `Libraries.lock.json` and `TaskConfiguration.json` directly in it: library and
  task settings change how the project compiles and runs.
- 2026-12-07 (checkpoint 1): the phase 1 interfaces (`platforms/base.py`, config schema, session schema,
  CLI surface, `AGENTS.md`), the 12 rows of `docs/mutation-exclusions.md`, the e2e snapshots and the work
  done ahead of its phase were reviewed by the author. Confirmed as built: a missing or stale check exits
  2; a busy run lock exits 4; a per-mutant timeout counts as killed; `obsolete` mutants are kept, never
  run and not scored, and `obsolete` wins over `excluded`; `mutants exclude` and `plan import` are
  allowed during a run (session lock); report schema `mt4plc.report/0` until phase 6, then `/1`;
  `PLATFORMS` is a lazy read-only mapping; the WSL clone uses uv-managed Python 3.12.14;
  `gen_expected.py` stays outside ruff/mypy; the gate scripts in `tools/` are not mutation-tested.
  Settled by the plan and built: a failed baseline drops the verdicts of the mutants that target
  evaluates; with `--json`, an argparse usage error prints nothing on stdout.
- 2026-12-07 (checkpoint 1): the detect-secrets exclusion of `Libraries.lock.json` is approved.
- 2026-12-07 (checkpoint 1): the phase 0 provisional choices are confirmed (check-record versions,
  application login proved by phase 4's `check`, fixture contents, CRLF fixtures and positions,
  one `expected.toml` schema in phase 2, R1's derived formal stage, R2 `_simple` via the flag, R4's
  sibling compile-error logs, `--mutant` without `--target`), except R4/R5's position-based exclusions:
  campaign UUIDs are mapped to mutants instead (phase 2 to-do).
- 2026-12-07 (checkpoint 1): the campaign's hardcoded credential defaults stay as they are (author: does
  not matter); mt4plc never copies them.
- 2026-12-07 (checkpoint 1): the commit trailer names the model that made the change, not always Opus.
- 2026-12-07: **methods and properties**: the copied CoUnit harness is extended to carry user METHODs and
  PROPERTYs on the interface/wrapper/mutant copies and to mutate inside them (an approved change beyond
  §9.0, phase 4). R6's method/property entries in `expected.toml` are no longer provisional.
- 2026-12-07: **helper mutants reach only direct calls** from the FB under test (an FB instance nested
  inside it still calls the original helper). Release 1 keeps this and documents it as a known
  limitation; R6 does not depend on it. Revisit after release 1.
- 2026-12-07: **recorded tool outputs with personal paths** are copied with the user-specific prefix
  replaced by a fixed placeholder, mechanically, by a committed script; documented in the fixture's
  `SOURCE.md`.
- 2026-12-07: **R3's 10 `source_generation_error`s** were an old-tool bug and are not reproduced. Phase 5
  re-derives the outcomes of those helper mutants; R3's 3 `parse_error`s remain its error-class example.
- 2026-12-07: kill only the CODESYS process mt4plc started, not `taskkill /IM CODESYS.exe` (an approved
  change to the copied virtual-PLC code, beyond §9.0).
- 2026-12-07: Windows long paths stay off; mt4plc uses `\\?\` prefixes and short work roots.
- 2026-12-07: branch renamed `master` -> `main`.
- 2026-12-07: c4-ws layout confirmed by the phase 0 fixtures agent (see each fixture's `SOURCE.md`).
- 2026-12-06: `.env` credentials filled by the author; `.claude/settings.json` applied by the author
  (allowlist, push/secret deny rules, guard hook).
- 2026-12-06: reference sources pinned to the current local commits of the old repo and the campaign
  (`docs/reference-pins.md`).
- 2026-12-06: agents commit locally, as granularly as reasonable; nothing is pushed until the author
  says so.
- 2026-12-06: agents may run CODESYS unattended, one run at a time under `tools/codesys_lock.py`;
  batches over several projects need the author's approval.
- 2026-12-06: the virtual PLC is restarted without admin rights through `CODESYSControlSysTray.exe`,
  as in the campaign code (`sc.exe` is denied for this user).
- 2026-12-06: several targets per project; each run evaluates a selected subset of mutants (target,
  POU, mutant id, status, operator) in one MUT_RUNNER; verdicts go stale when sources change.
- 2026-12-06: test plans are completely optional; the tool is fully usable with hand-written tests only.
- 2026-12-06: a test plan (Koziolek CSV) is never a test, only a plan each platform interprets; tests
  are CoUnit test FBs (codesys) or test FBs (matiec).
- 2026-12-06: name `mt4plc`; Python 3.12; platforms `codesys` (release 1) and `matiec` (release 2,
  rejected with a message in release 1); mutmut in WSL; no backward compatibility; no CI for now;
  credentials in a git-ignored `.env`; agents may run CODESYS, one run at a time; the CoUnit harness
  design is kept for codesys; tests are written new; reference projects R1–R6.
