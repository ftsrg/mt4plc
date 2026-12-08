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
- [ ] **CODESYS 4 property layout** (provisional): R6 has only `PROPERTY_GET IsOpen : BOOL` ...
      `END_PROPERTY`. The reader also accepts `PROPERTY_GET` ... `PROPERTY_SET` ... `END_PROPERTY` in one
      file (a guess) and refuses a plain `PROPERTY` header. Recommendation: the author saves one property
      with GET and SET in CODESYS 4 so a fixture can confirm the layout.
- [ ] **Object suffixes in the source hash**: an object saved with a suffix not seen in R1–R6 (a GVL,
      DUT or interface as something other than `*.st` / `*.alias`) would not be hashed. Phase 4 lists
      the suffixes CODESYS 4 writes for GVLs, DUTs and interfaces.
- [ ] **Grammar diverges from the old tool's** (approved 2026-12-07; rules listed in the phase 2
      report): pragmas, IEC strings, `=>`; the quoted identifier `"abc"` is now a WSTRING literal.
- [ ] **Tests changed by the review fixes**: the candidate test that relied on a comment opened
      before the body now asserts body-only lexing; the source hash test asserts the allow-list
      (`Libraries.json` no longer changes the hash). A project without `Application.iecapp` is
      refused.
- [ ] `platforms/codesys` imports `mt4plc.textfile` (`ENCODING`); import-linter passes.

Phase 3:
- [ ] **`plan merge`** (author): a test case is a group of rows. Merge drops a test case when another
      one has the same rows, in the same order, identical in every column except the id. The merged
      plan's origin records the ids of the merged plans.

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
- [ ] **R5's hang and runtime faults**: recorded one (2026-12-08). `check` on R5 passes (479.8 s).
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
- [ ] **ACTIONs and other `^` objects** (author decision 2026-12-07 above) cannot be built yet:
      c4-cli accepted **no** ACTION file in three probes on an R6 copy (`<FB>.fb.st^/A.act.st`,
      `.action.st`, `.act`, `.action`, `.st`, with `ACTION A` / `ACTION A:` headers or a bare body,
      with and without VAR): each time `'A' is no component of 'FB_Valve'`. So the format CODESYS 4
      writes for an ACTION is unknown. Provisional: the reader keeps skipping them (as in phase 2)
      and the harness does not carry them. Options: (a) the author saves one ACTION (and one GVL,
      one enum DUT) in the CODESYS 4 IDE and a fixture is added, then phase 4b reads and mutates
      them; (b) treat a project with an unknown `^` object as unsupported at `init`.
      Recommendation: (a).
- [ ] **Object suffixes in the source hash** (phase 2 follow-up above). Found by c4-cli probes on an
      R6 copy (phase 4): interfaces are `*.itf` with `*.itf^/*.meth` and `*.prop` children (no
      `.st`), accepted and compiled (the R6 harness); DUTs are `*.struct` (`TYPE D : STRUCT ...
      END_STRUCT END_TYPE`), `*.enum` and `*.union`: a program declaring a variable of each compiled
      without an error about it. **Not** recognized: GVLs as `*.gvl`, `*.gvl.st`, `*.var`,
      `*.var.st`, `*.global.st`, `*.gvar`, `*.gvar.st`, `*.globals`, `*.globalvars`, `*.vars`; DUTs
      as `*.dut`, `*.dut.st`, `*.type.st`, `*.struct.st`, `*.enum.st`. So the GVL format is unknown.
      Proposal (not decided): extend the allow-list by `*.itf`, `*.meth`, `*.prop` (in an
      interface's `^` folder), `*.struct`, `*.enum` and `*.union`; add the GVL suffix once the author
      saves one GVL in the IDE (same as option (a) above).
- [ ] **Copied c4-cli classifier misses type errors** (found on R4's recorded gate log): the copied
      `classify_mutant_build_errors` starts a block only at a line with `error`, `expected`, `not
      defined`, ...; `Cannot convert type 'UDINT' to type 'TIME'` has none, so the old tool mapped
      nothing and gave up (why R4's sibling pairs are in the campaign's `error_logs`). The runner uses
      the new `outcomes.gate_errors` (message + location blocks, 80-column wrapping undone). The
      copied function stays, unused. Options: delete it, or keep it for reference. Recommendation:
      delete it at the next clean-up.
- [ ] **Helper copies are `<helper>_HMut_<id>`** (provisional, part of the approved multi-target
      change): a target FB listed as another target's helper (§3.3a) would otherwise get two objects
      `<FB>_Mut_<id>`. Confirm the name.
- [ ] **CoUnit `<error>` counts as a failing test** (provisional): CoUnit has only been seen writing
      `<failure>`; the runner treats `<error>` like `<failure>` (a kill, or a failed baseline test).
- [ ] **Runtime faults** (provisional): a PLC exception during a run makes the run script write an
      empty report and `RUNTIME ERROR: ...`; the runner then fails the run (`ToolFailure`, exit 4)
      with that message, and no mutant gets a verdict. Bisection / excluding the faulting mutant is
      the "Large selections and hangs" item below. R3 (2026-12-08, after the FB-helper fix of the
      clean-room review): DELAY's mutants now reach the PLC, and `m_ed43670a` / `m_d37809b2`
      (DELAY line 22, `-` -> `+` / `*`, indexing `buf : ARRAY [0..31]` out of range) each fault, so
      `run` on all of R3 fails with exit 4; without them: 14 dead, 7 live (campaign: 10 dead,
      13 live, because DELAY's copies never ran). INC1's 6 mutants stay live (helper mutants
      reach only direct calls, Decided 2026-12-07).
- [ ] **`run --timeout`** is not passed to the PLC run yet: the copied run script waits a fixed 60 s
      (old-tool value) before it stops the PLC and uploads the report. Options: pass `timeout_s` as
      the wait; keep 60 s. Recommendation: pass it, default 60 s.
- [ ] **Work folders** (provisional): builds run in `%LOCALAPPDATA%\mt4plc\w\<key>` (short paths
      for CODESYS 3.5; `c<source hash>` for checks, `r<run workdir>` for runs), emptied when reused
      and never deleted; the run's logs and xUnit report are copied into `.mt4plc/work/<run>`.
      Options: delete the build folder after a successful run; keep the last one for debugging.
- [ ] **Rendered test files** (provisional, with phase 3): `RenderedTests.files` paths are taken as
      relative to the `.fbsdev` folder and written into the harness copy only.
- [ ] **Machine settings lookup** (provisional, `config/env.py`): the real environment, then
      `.env` in the folder of the project, then `.env` in the repository root (nearest `.git`); in
      a linked git worktree also the main working tree's root.
- [ ] **`check` runs one baseline per target** (each target's harness with no mutants: c4-cli,
      materialize, build, PLC run; about 5 min per target on R6), on top of one compile and build of
      the original per source state. Option: one harness with every target's baseline suite (one
      PLC run per check), which needs `Runner.check` to see all targets (protocol change).
      Recommendation: keep per target for release 1.

Later:
- About 20 s start-up per c4-cli call and 20–30 s per CODESYS 3.5 start; a persistent session
  (c4-cli lists a JsonRpcService component) is an optimisation after release 1.

### Plan errata found in phase 0 (the plan itself stays unchanged)
- §5.0 says R5's 8 exclusions are in `manual_exclusions.jsonl`; for `HUMAN_DEC_TO_HEX_simple` they are only
  in `campaign.db` (`status = excluded`). R5's `expected.toml` carries them.
- §5.0 says the CoUnit harness supports methods and properties; the old code does not (decided
  2026-12-07: the harness is extended).

### From the plan (§9.4)
- [ ] **Licence of mt4plc itself**: TBD (author). Needed before the repo is pushed to the research
      group's GitHub org. Constraint: compatible with fixtures that include GPLv3 sources.
- [ ] **Fixture licences** (TBD, author): G4LTL-ST examples (R1, GPLv3 per the folder name), OSCAT
      (R2, R4), LLM-CodeGen-TestGen self-written blocks (R5, from Koziolek et al.), PLC-BEAD (R3).
      Only matters for a public repo; then add NOTICE.md or replace with fetch scripts.
      Same for `.claude/skills/codesys-python-api/` (scraped CODESYS API reference, 5 MB): fine in
      a private repo; drop it or replace it with a fetch script before going public.
- [ ] **Org repo visibility** (private or public): decides whether the fixture licences matter.
- [ ] **CI**: GitHub Actions on Linux calling `nox -s tests` / `nox -s gates`. Open: whether CODESYS
      integration tests ever run in CI (Windows runner, licences, credentials from CI secrets).
- [ ] **Release 2 (MatIEC)**: config and validation rules for user-written test FBs (one or several,
      naming, how they are invoked); MatIEC version and build on WSL; the harness design (one build per
      mutant?); gcov in or out.
- [ ] **Optional clean-up**: replace the 3 copied Script Engine templates with one static runner
      plus a JSON job file (§4), only when it can be verified with real CODESYS runs.
- [ ] **Web UI (later release)**: a local server over `app/`, using the event stream, the run lock and
      the report schema (§3.8). Open: framework, and whether it is read-only first.
- [ ] **Shared POUs across targets** (provisional rule in §3.3a): a mutant in a POU owned by
      several targets is evaluated by all their suites and is dead if any kills it. Confirm, or
      choose "per-target verdicts" instead.
- [ ] **Large selections and hangs**: `--batch-size` to split one selection into several CODESYS
      runs; automatic bisection when a run hangs. Not in release 1.
- [ ] **Known limitations to decide on later**: VAR_IN_OUT in the FB under test (currently refused
      at init); conversion time on large projects (SEQUENCE_8 > 3600 s).

## Decided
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
