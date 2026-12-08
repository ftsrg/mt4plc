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
- [ ] **Interfaces added in phase 2** (checkpoint 2: not reviewed yet): `Project.children`,
      `Platform.validate_target`, `PouInterface.locals`, `Mutant.file_hash`, `analysis.find_candidates`,
      `OPERATOR_TEXTS`, `expected.toml` schema `mt4plc.expected/1` (phase 2 report, Interfaces changed).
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
- [x] **`plan merge`** (author): a test case is a group of rows. Merge drops a test case when another
      one has the same rows, in the same order, identical in every column except the id. The merged
      plan's origin records the ids of the merged plans. (Done on `phase-3-plans`; the points below
      are what the author's sentence left open.)
- [ ] **Merge: where the origin is recorded** (provisional). `plan merge a b [c ...] -o out` writes
      only a CSV, so the origin `{"source": "merge", "plans": "<id>,<id>"}` lives on the returned
      `TestPlan`; the command prints `import it with --origin merge:<ids>` and `plan import
      --origin merge:<ids>` accepts it. Options: (a) as built; (b) `plan merge` also imports the
      result into the session when there is one (needs a config; today merge needs none).
      Recommendation: (a), add (b) as `--import` later if wanted.
- [ ] **Merge: two different cases with the same name** (provisional). `test0` in both plans with
      different rows: the later one is renamed to the smallest free `<stem><n>` (`test0` -> `test2`
      when `test0`, `test1` exist), so the merged plan has unique case names. Options: (a) as built;
      (b) renumber every case `test0..testN`; (c) refuse. Recommendation: (a): names of cases that
      are kept stay stable, so manifests and kills keep pointing at the same case.
      Review fix: the names of all input cases are reserved first, so a renamed case never takes
      the name of a later case that keeps its own (`merge(A=[test1], B=[test1, test0])` gives
      `test1, test2, test0`; B's `test0` is not renamed).
- [ ] **Rendered tests: when they are rendered again** (provisional). The rendering depends on the
      project (the FB's interface gives the variable types and the `VAR_IN_OUT` arguments), not only
      on the plan id. As built: `Workspace.render` renders every time (`plan render`, `check`, `run`
      via `test_ref`) and rewrites the store when the result differs from what is stored, so
      `rendered_hash` (and the run's staleness check) follows the interface. Options: (a) as built;
      (b) key the store on plan id + renderer version + a hash of the FB interface, render only on a
      miss; (c) render once and trust the store. Recommendation: (a) until rendering is slow
      (it is a few milliseconds for R1-R6); (b) if the store has to be shared between projects.
- [ ] **Rendered store: path length** (provisional). The store lives at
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
- [ ] **Test method names** (provisional; `codesys/renderer.py`). Plan case `testN` becomes the method
      `TestN` (the campaign's name, so the rendered suites equal the recorded R1–R5 ones); a case
      not starting with `test` gets `Test_` in front; a name over 24 characters, or one that clashes
      case-insensitively, gets the campaign's hash name `m_<md5[:8]>`. Alternative: always `m_<hash>`
      (the campaign's names when it appended tests) or `Test_<case>` (the fake platform).
      Recommendation: as built; the manifest maps case to method either way.
- [ ] **Line endings of rendered CODESYS files** (provisional): LF only (mt4plc writes LF). The
      campaign wrote CRLF (Windows default) and CODESYS 4 writes CRLF. The R1 build in the phase 3
      report shows whether c4-cli accepts LF.
- [ ] **Plan reader strictness** (provisional). The campaign's parsers skip a row with fewer than 5
      fields silently; mt4plc refuses it (`line N: expected 5 fields`). The campaign also lowercases
      the direction; mt4plc accepts only `i` / `o`. A row with an empty value or case name is refused.
      Recommendation: keep strict (an LLM plan with a broken row should be fixed or dropped
      knowingly); add `--lenient` only if real LLM plans need it.
- [ ] **`run --plan <id>`** (§3.6) is still "not available yet". A target with `plan = ...` in the
      config already renders and runs its plan. Open: whether `--plan` overrides a target's tests for
      one run (then its tests would be the plan's rendered suite and the run records it as such).
      Needs the runner (phase 4) to be testable on codesys. Recommendation: decide with phase 4/6.
- [ ] **Array values** (`n(x)` repetition) are expanded when a plan is read, up to 65 536 elements
      (larger plans are refused). The MatIEC renderer (release 2) truncates arrays to 250 elements in
      the campaign; that belongs to that renderer, not to the plan.
- [x] **For phase 5**: PLCverif's counterexample CSV names the FB `sut` (`sut.x0`), not the target FB;
      a `TestPlan` has one FB name and the renderer checks it against `target.fb`, so phase 5 must
      write the target's name when it builds the plan. *Done in phase 5:* `plcverif/analyse.py`
      parses with `sut_name=<target FB>`, so emitted plans read `FB_Conveyor.x0`. Checked after the
      merge by `test_an_emitted_plan_reads_back_imports_and_renders` (read_csv gives the same id;
      `plan import` and `plan render` accept it).
- [ ] **Mutation gate scope: top-level modules** (triager, phase 3). `nox -s mutate` runs mutmut on
      `mt4plc.<package>.*` for the §6.3 packages only, so the modules directly in `src/mt4plc/`
      (`textfile.py`, which now holds the long-path code of the rendered store; `errors.py`) are never
      mutated (`sysinfo.py` is excluded on purpose). Phase 3's triager ran `mutmut run
      "mt4plc.textfile.*"` by hand: 14 of 14 killed. Options: (a) add a `core` entry to
      `MUTATED_PACKAGES` that maps to the top-level modules; (b) move `textfile.py` into a package
      (e.g. `app/` or a new `io/`); (c) keep it out and mutate it by hand when it changes.
      Recommendation: (a). It widens the gate, it does not loosen it, but it is a gate change, so
      it waits for the author.

Phase 4:
- [ ] **ACTIONs and other `^` objects** (author, 2026-12-07): read and mutate ACTIONs and the other
      non-METHOD/PROPERTY objects in a POU's `^` folder, together with the harness. Until then the
      reader skips them on purpose (no error): they are in the source hash (`check` goes stale) but
      not in the POU's hash, so editing an ACTION does not make the POU's verdicts stale. When they
      are read, include them in `Workspace.pou_hash` through `Project.children`.
- [ ] **R6 baseline**: the author opened R6 in CODESYS 4; it compiles. The test results could only be
      seen in CODESYS 3.5 and were not checked, so phase 4's first `check` on R6 confirms that
      `TS_Valve` and `TS_Pump` pass.
- [ ] Record R5's hang and one non-hang runtime fault (single runs); check whether the conversion or
      the login needs `Communication.settings.json`; confirm whether the materializer needs a base 3.5
      project (S4 had to use an old campaign `.project`). Smoke-test notes: `projects.primary` was
      `None` despite `--project=` (`projects.open(path, None, True)` needed), `project.find("Device")`
      found nothing (recursive `get_children` + `is_device` worked), systray `start:` returns rc=1 on
      success (poll the state), c4-cli reports positions as (line 1-based, column 0-based, length).
- [ ] Mutation-exclusions row 12 (`CodesysRunner.check` default) is revisited when the stub is replaced.

Phase 5 (open; see `docs/phase-reports/phase-5.md`):
- [ ] **`Project.declarations()`** (provisional, shared interface): PLCverif needs the project's TYPE
      and GVL sources (R3's `oscat_delay_buf` alias). The plan has no way to list sources that are
      not POUs, so `declarations()` was added to the `Project` protocol. It returns the texts of the
      `*.st` / `*.alias` objects that are not POUs, in path order. Options: (a) keep it; (b) let
      `resolve` also return types; (c) PLCverif reads the project folder itself. Recommendation:
      (a). Phase 4 may want to list GVL and DUT suffixes here too.
- [ ] **Helper mutants are judged on the target, transitively** (provisional): every POU on a call
      path from the target to the mutated helper gets a renamed copy (`<name>_Mut_<id>`). The CoUnit
      harness reaches only direct calls, so for a helper that is two calls deep, PLCverif may
      report a counterexample that no CoUnit test can observe. Options: keep the transitive rule,
      or limit it to direct calls, like the harness. Recommendation: keep the transitive rule
      (that is the FB's real behaviour), and note the difference in the report.
- [ ] **POUs shared by several targets** (provisional; changed by the phase 5 review): a mutant is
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
- [ ] **`--mutants` values** (provisional): the plan names `live`. The implementation also takes
      every status and `all` (meaning not excluded and not obsolete). Recommendation: keep them.
- [ ] **`verify plcverif` holds the run lock** (provisional): PLCverif does not use CODESYS, but
      it writes under `.mt4plc/work` and to the session. Recommendation: keep it.
- [ ] **Emitted plans go to `.mt4plc/plans/<fb>_plcverif_<short id>.csv`** (provisional; the plan
      gives no path). The writer goes through the seam `app.verify.write_plan`, which uses
      `mt4plc.plans.write_csv`. Recommendation: phase 3 confirms that this is its writer, or
      switches the seam to it.
- [ ] **`config/env.py`** (new in phase 5; dotenv lookup order: environment, then the project
      folder, then the repo root). Phase 4's branch has its own `config/env.py`. Phase 5's handles:
      `KEY=VALUE`, `export`, `#` comment lines, ` #` inline comments after unquoted values, single
      or double quotes (with an optional `# comment` after them), a leading UTF-8 BOM, CRLF, last
      key wins, empty value = unset; no escapes decoded (a backslash in double quotes stays, which
      differs from python-dotenv) and no `${VAR}` expansion. Recommendation: the orchestrator keeps
      one reader when merging, and keeps these tests (`tests/unit/config/test_env.py`).
- [ ] **METHOD / PROPERTY mutants** cannot be compared yet: the harness compares POU bodies, so
      they get `source_generation_error`. Options: emit the children with the FB (STEP 7 SCL has
      no methods), or exclude them from verify. Recommendation: exclude them from the selection,
      with a message, once the author confirms.
- [ ] **Staleness of analyses**: an analysis records the hash of the mutated POU only
      (`AnalysisResult.pou_hash`, compared by `model/status.derive` with that POU's current hash).
      But an `equivalent` verdict depends on the whole source set. So it does not go stale when:
      - for a helper mutant, the target FB or a POU on the call path changes;
      - for a target-FB mutant, a helper it calls, or a TYPE or other declaration it uses, changes.

      Options: record one hash of the whole source set (every POU and declaration written for the
      job) and have `derive` recompute it. That is a session schema change (a new field) plus a
      status change that needs the resolver, so it is not small; it was not done in the review.
      Recommendation: do it in phase 6 with the report work, together with the shared-POU item
      above.
- [ ] **R3 cannot be analysed by PLCverif**: all 23 mutants are `parse_error`. Two STEP 7 parser
      limits cause this: the array alias `TYPE oscat_delay_buf : ARRAY ...`, and `N` as an
      identifier (`buff.N := LIMIT(0, N, 32);`). The campaign saw the same errors. Options:
      rename identifiers PLCverif reserves, and inline array aliases, in
      `normalize`. Recommendation: leave it for after release 1; it is a normalization change to
      copied behaviour.
- [ ] **mutmut and `plcverif/cli.py`**: plan §6.3 excludes the subprocess wrapper from mutation.
      The `do_not_mutate` list was not changed here (gates are the triager's). Recommendation: the
      triager adds `src/mt4plc/plcverif/cli.py` with this reason.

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
