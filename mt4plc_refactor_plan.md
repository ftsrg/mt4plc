# MT4PLC: plan for a clean rewrite

Version 6.1, 2026-12-06 23:20. Time estimates removed.
Version 6.0, 2026-12-06 23:15. Virtual PLC start-up: reuse the existing campaign code as it is; no redesign (§3.3b).
Version 5.9, 2026-12-06 23:10. The virtual PLC service handling is explicitly `codesys`-only.
Version 5.8, 2026-12-06 23:05. The virtual PLC must be running: the tool checks and (re)starts the CODESYS Control Win service before every PLC execution, copy-first from the campaign (§3.3b).
Version 5.7, 2026-12-06 21:40. Multiple targets per project; every run evaluates a selected subset of mutants in one MUT_RUNNER; verdicts carry their source hash and can go stale (§3.3a).
Version 5.6, 2026-12-06 21:30. Test plans are completely optional; the tool is fully usable with hand-written tests only (goal 2a).
Version 5.5, 2026-12-06 21:25. A Koziolek-style CSV is never a test, only a plan each platform interprets; on MatIEC the tests are test FBs (vocabulary box in §1).
Version 5.4, 2026-12-06 21:05. A web UI is kept possible as a later front end (§3.8); four cheap seams are added in release 1.
Version 5.3, 2026-12-06 21:00. Python 3.12; agents may run CODESYS; all licences TBD and tracked in the repo's `TODO.md` (§9.4).
Version 5.2, 2026-12-06 20:55. Credentials in a local `.env`; fixture source paths listed; handmade CODESYS fixture R6; GEN_BIT counts explained; licence check reduced to a note on publishing.
Version 5.1, 2026-12-06 20:45. Reference projects picked from the campaign (§5.0).
Version 5.0, 2026-12-06 20:40. All decisions settled; the plan is ready for implementation once the §9.1 inputs are provided.
Version 4.9, 2026-12-06 20:35. WSL confirmed working; mutmut is the only mutation tool.
Version 4.8, 2026-12-06 20:30. mutmut in WSL settled.
Version 4.7, 2026-12-06 20:25. Mutation tool provisionally mutmut in WSL, with a smoke test first.
Version 4.6, 2026-12-06 20:20. Everything runs locally (no CI yet, §6.4). The repo starts local and moves
to the research group's GitHub org later.
Version 4.5, 2026-12-06 20:15. All tests are written new; no old tests are copied (§6.0).
Version 4.4, 2026-12-06 20:10. Proven CODESYS code is copied as-is (copy-first, §9.0); estimates updated.
Version 4.3, 2026-12-06 20:05. Adds §9, running the rewrite with coding agents.
Version 4.2, 2026-12-06 20:00. The CoUnit harness design is settled for `codesys`. Adds the testing
strategy (§6): thorough unit tests, and mutation testing of mt4plc itself.

**This is a clean rewrite, not a refactor.**
- The old `plcmutation` repo (`student-serban-bsc/new-src`) is a **reference**: it shows how certain
  problems were solved and which pitfalls exist.
- There is **no backward compatibility**: not with its CLI, its `latest.json` saves, its module
  structure or its behaviour.
- Old code is reused only where it is the best available solution.

Other sources:
- the `codesys-python-api` reference in `new-src/.agents/skills`
- `measurement-campaign`: `matiec_verifier.py`, `c4_builder.py`, `plcverif_outcomes.py`, AGENTS.md
- Koziolek et al. 2024 (ETFA), *Automated Control Logic Test Case Generation using LLMs*

Decisions from the author (2026-12-06):
- CODESYS 3.5 is required for execution, so the conversion is checked before any mutation work.
- Conversion and execution go through the CODESYS Python API; there is no XML.
- The FB under test and the test FB are named in the config.
- The CSV is a test plan, separate from test code.
- A project is either CODESYS or MatIEC, with its own formats.
- MatIEC comes in release 2, and release 1 must make it easy to add.
- Helpers do not appear in the config, except the ones to mutate.
- The word "kind" is not used; the term is **platform**.

## 1. Goals

1. **A project has exactly one platform, set in the config: `codesys` or `matiec`.** The platform
   fixes:
   - the source format,
   - the test-code rendering,
   - the execution.

   Nothing converts between platforms, and nothing compares them.

   | Platform | Sources | Tests | Execution | Release |
   |---|---|---|---|---|
   | `codesys` | CODESYS 4 project (`.fbsdev`) | A CoUnit test FB (`EXTENDS FB_TestSuite`, one test method per test), written by the user or rendered from a plan | c4-cli gate, Script Engine conversion to 3.5, virtual PLC | 1 |
   | `matiec` | Plain IEC 61131-3 `.st` files (OSCAT style) | **Test FBs** (Koziolek style, `FB_TEST_n`), written by the user or rendered from a plan. The runner program and `CONFIGURATION` around them are harness, not tests | `iec2c`, gcc and a minimal runtime | 2 |

   > **Vocabulary (author, 2026-12-06).**
   > - A **test plan** (Koziolek-style CSV) is **never a test**. It is a plan that each platform
   >   interprets however it wants; its renderer turns the plan into that platform's tests.
   > - The CSV's `testN` groups are **plan cases**, not tests.
   > - **Tests** are platform code: on `codesys` the test methods of a CoUnit test FB, on `matiec`
   >   test FBs.
   > - Verdicts and kills always belong to tests. The manifest traces them back to plan cases.

   **In release 1, `platform = "matiec"` is recognized but rejected.** `init` (and any other command)
   stops with a clear message, `MatIEC projects are not supported yet (planned for release 2).`, and
   a dedicated exit code. The rejection happens before any other validation.
2. **The config names only what the project itself cannot provide:**
   - the FB under test (always mutated);
   - the tests (test FB names) or a test plan to render into tests;
   - optionally, `mutate_helpers`: the other POUs that should also be mutated.

   All other POUs are just part of the project, which is always compiled as a whole.

   **2a. Test plans are completely optional** (author, 2026-12-06). The normal case is a project with
   hand-written tests named in `test`, and no CSV anywhere.
   - `init → check → mutants generate → run → report`, PLCverif equivalence checking (`verify
     plcverif`) and every report work fully without plans.
   - Plans only add the `plan …` commands, `plan = …` in the config, and `verify plcverif
     --emit-plan`.
   - Nothing in the core may assume that a plan or a manifest exists. A run without plans reports
     verdicts by the tests' own names, and the session's `plans` list stays empty.
   - **Enforced by tests:** an end-to-end test on the `fake` platform, and one on the R6 fixture,
     run the whole pipeline with no plan and no `plans/` input. Release 1 is checked with the `plans`
     commands unused.
3. **`codesys` checks before it mutates.** First comes a conversion check: does the unmodified
   project compile, convert to 3.5 and build, and does its test FB pass? No mutant is generated until
   this check has passed for the current sources.
4. **All CODESYS 3.5 work goes through the Script Engine Python API.** No XML is exported or
   imported.
5. **The test plan (Koziolek CSV) is its own entity, and never a test.** Each platform's renderer
   interprets it into that platform's tests, and the manifest keeps the two linked.
6. **Platforms are an extension point.** `matiec` in release 2 adds one package and one registry
   line.
7. **Agents can use the tool.** Every read command offers `--json`; mutants come with their source
   context; LLMs and PLCverif produce plans, not code.

## 2. Facts the design rests on

### 2.1 The CODESYS Python API covers conversion and execution

Checked in `new-src/.agents/skills/codesys-python-api/references/index.md`.

| Need | API |
|---|---|
| Create objects | `create_pou`, `create_interface`, `create_dut`, `create_gvl`; `create_method`, `create_property` |
| Write and read source | `textual_declaration` / `textual_implementation` with `.replace(text)` and `.text`; `has_textual_declaration` / `has_textual_implementation` |
| Navigate | `get_children`, `find(name, recursive)`, `get_name`, `parent`, `is_folder` |
| Tasks and libraries | `create_task_configuration`; the library manager |
| Build | `application.build` / `rebuild` / `generate_code`; `system.get_message_objects(category, severity)` |
| Run | `online.create_online_application`, `login`, `start`, `stop`, `application_state`, `read_value(s)` |
| Results | `IScriptOnlineDevice4.upload_file(remote, local)` |

**Consequences:**
- Nothing needs PLCopenXML.
- The only parsing left is **ANTLR parsing of ST bodies to find mutation points**.
- Object names and types come from the CODESYS 4 file layout (`*.fb.st`, `*.fb.st^/*.meth.st`,
  `*.itf`, `*.prg.st`, …).

### 2.2 The Koziolek et al. test pipeline (paper §III-B and §IV, Fig. 1–3)

This is what the `matiec` platform implements in release 2.

1. **The plan.** The LLM returns a headerless CSV: `testN, stateK, i|o, fb_name.var, value`. Each
   state lists all inputs, then the expected outputs. In mt4plc's vocabulary each `testN` group is a
   **plan case**.
2. **One test FB per plan case.** Koziolek's generator turns each case into its own ST function
   block, `FB_TEST_n`. These FBs are the tests:
   - a `CASE` state machine;
   - in each scan cycle, the FB under test is called with one state's inputs;
   - outputs are checked in the next cycle;
   - `{printf}` embedded C, a MatIEC extension, writes the monitoring output.
3. **One self-contained program.** The test FBs are combined with a test program template and a task
   configuration (`T#20ms`), which together form the harness, and with the ST source of the required
   library POUs, into one ST program.
4. **Build and run.** MatIEC `iec2c` produces C. Linked with a minimal cyclic runtime and compiled by
   gcc with coverage flags, it becomes a binary. Running it writes `RESULT:<test>:PASS|FAIL` lines and
   gcov data.

`measurement-campaign` has a working version of this (`matiec_verifier.py`). It also has a CoUnit
rendering of the same CSV (`c4_builder.py`): one test method per plan case, all states in one method
call, and `AssertEquals_*`.

The two renderings deliberately keep their own semantics: cycle mapping, REAL comparison, elapsed
time. Each renderer writes its semantics into its manifest.

## 3. Design

### 3.1 Configuration (`mt4plc.toml`)

```toml
[project]
platform = "codesys"                     # "codesys" | "matiec" (release 2; rejected in release 1)
path     = "Worked-Example_SimpleConveyorBelt.fbsdev"

[[target]]
fb             = "FB_Conveyor"           # function block under test; always mutated
mutate_helpers = ["Fn_Calculate"]        # optional; other POUs in the project to mutate as well
test           = "TS_Conveyor"           # codesys: the CoUnit test FB, written by the user ...
# plan         = "plans/conveyor.csv"    # ... or a test plan, rendered into the platform's tests (exactly one of test/plan)
# release 2, matiec: test = ["FB_TEST_1", "FB_TEST_2"]   # the test FBs; validation rules TBD in TODO.md

[[target]]                               # any number of targets in one project
fb             = "FB_Pump"
mutate_helpers = ["Fn_Calculate"]        # a POU may be listed by several targets (see §3.3a)
test           = "TS_Pump"

[mutation]
operators = ["AOR", "ROR", "LCR"]
skip_division_mod = true

[codesys]                                # only valid when platform = "codesys"
gateway = "Gateway-1"
device  = "0001"
# No credentials and no tool paths in mt4plc.toml. Both come from the environment (see below).
```

**Secrets and machine-specific settings live in a local `.env` file that is never committed:**

```dotenv
# .env  (git-ignored; template committed as .env.example with empty values)
MT4PLC_CODESYS_USER=
MT4PLC_CODESYS_PASSWORD=
MT4PLC_CODESYS35=C:\Program Files\CODESYS 3.5.21.50\CODESYS\Common\CODESYS.exe
MT4PLC_C4CLI=C:\Program Files\CODESYS-4\c4-cli.exe
MT4PLC_PLCVERIF=...
MT4PLC_NUSMV=...
# plus the virtual PLC settings the reused campaign code needs (codesys only, §3.3b)
```

- **Lookup order:** real environment variables first, then `.env` in the project folder, then `.env`
  in the repo root. Values are loaded with `python-dotenv` (or an equivalent).
- **The password never reaches the logs.**
  - It is passed to the generated Script Engine job through an environment variable of the
    CODESYS child process, never through the script text or the job file.
  - It is redacted from logs, session files and error messages; this is unit-tested.
- **Leak guards:**
  - `.env` and `*.env` are in `.gitignore` from the first commit.
  - A pre-commit secret scanner (`gitleaks` or `detect-secrets`) blocks commits that contain
    credential-like strings.
  - The phase 0 fixture copy fails if it finds `password`/`username` keys or the campaign
    `campaign_config.yaml`.
- **CI:** if CODESYS ever runs in CI, the same variables come from CI secrets. That is future work.

**Validation is file-based and never starts CODESYS.**
1. `platform` is checked first. An unknown value gives an error listing the valid values; `matiec`
   gives the "not supported yet" message.
2. Every named object exists exactly once in the project. Lookup is case-insensitive, and ambiguity
   is refused.
3. `fb` and `test` are function blocks. On `codesys`, `test` extends `FB_TestSuite` and declares
   exactly one instance of `fb`. The `matiec` rules for test FBs are set in release 2.
4. `mutate_helpers` must not contain the target's own `fb` or any test FB.
5. Each `fb` is the target of at most one `[[target]]`. Another target may list it in its
   `mutate_helpers`; §3.3a explains what that means.
6. A `VAR_IN_OUT` in `fb` is reported as unsupported now, instead of failing inside `run`.

### 3.2 Platforms: the extension point

```python
@dataclass(frozen=True)
class Platform:
    name: str                                       # "codesys" | "matiec"
    settings: type[PlatformSettings]                # schema of the [codesys] / [matiec] section
    open_project: Callable[[Path, PlatformSettings], Project]
    renderer: TestRenderer                          # plan -> test code in this platform's format
    runner: Runner                                  # check / prepare / execute

PLATFORMS: dict[str, Platform] = {"codesys": CODESYS}
PLANNED: dict[str, str] = {"matiec": "MatIEC projects are not supported yet (planned for release 2)."}
```

```python
class Project(Protocol):
    def resolve(self, name: str) -> SourceRef               # exactly-one lookup
    def read(self, ref: SourceRef) -> PouSource             # text + body spans, absolute 1-based positions
    def interface(self, ref: SourceRef) -> PouInterface     # inputs/outputs (for renderers and checks)
    def working_copy(self, dest: Path) -> "Project"         # never write into the user's sources
    def source_hash(self) -> str                            # whole project, because it is compiled as a whole

class TestRenderer(Protocol):
    def render(self, plan: TestPlan, target: Target, project: Project) -> RenderedTests  # files + manifest

class Runner(Protocol):
    def check(self, target: Target, tests: TestRef, project: Project) -> CheckRecord
    def prepare(self, run: RunPlan) -> PreparedRun          # build; compile_error per mutant
    def execute(self, prepared: PreparedRun) -> RunResult   # baseline + per-mutant + per-test verdicts
```

**Shared code, identical for every platform:** candidate finding, operators, mutant identity,
`apply`, test plans, PLCverif, session, reports and CLI.

**How release 1 keeps the extension point honest:**
- **A test-only `fake` platform:** an in-memory project with several POUs per file, a trivial
  renderer, and a runner that kills mutants by rule. The whole pipeline runs against it in the local test suite.
- **Contract tests (`tests/contract/`) that every registered platform must pass:**
  - name resolution;
  - position round-trip (a mutated line from `apply` equals the line in the working copy);
  - the manifest maps every plan case to at least one rendered test;
  - `check` comes before `prepare`.
- **An import-linter rule:** nothing outside `platforms/codesys/` may import from it.
- **A test for the release 1 `matiec` rejection** (message and exit code).

### 3.3 Pipeline (`codesys`)

```
init  ->  check  ->  mutants generate  ->  run  ->  (verify plcverif)  ->  report
          |__ mandatory; cached on the project source hash
```

**`check`:**
1. Compile with c4-cli.
2. Convert to 3.5 in one Script Engine pass and build.
3. **Baseline run (on by default):** first make sure the virtual PLC is running (§3.3b). Then the
   unmutated test FBs of **all** targets must pass every test.
4. Write a check record: source hash, versions, the object inventory from `get_children`, and
   per-stage timings.

`mutants generate` and `run` refuse to start without a valid check and print the command to run.

**`run`:**
1. Make a working copy.
2. Add the **selected** mutants (§3.3a) and the test harness for every target involved.
3. Run the c4-cli gate. Mutants that do not compile are marked `compile_error` and the gate is
   retried without them.
4. Convert to 3.5 and build.
5. **Restart the virtual PLC service** (§3.3b), so every run starts from a clean runtime.
6. Log in, start, wait for the end, `upload_file` the xUnit report and parse it.
7. Run the baseline check.

### 3.3b The virtual PLC must be running (`codesys` only)

Nothing can execute on CODESYS Control Win until the virtual PLC is running. **This is already
solved.** The campaign has working code for it: `measurement-campaign/src/mutation/plcmutation_adapter.py`,
`get_codesys_service_status` and `restart_codesys_control_service`. The old tool may have related
code too.
- **Agents find that code and reuse it, copy-first (§9.0).** It is called at the same points as in
  the campaign: before every PLC execution, so the baseline run in `check` and the execution in
  `run`.
- Its machine-specific settings move to `.env`, like the other tool settings.
- Nothing here is redesigned.
- It lives in `platforms/codesys/`. The `matiec` platform (release 2) runs mutants as ordinary
  native processes and needs no PLC service; neither does the `fake` platform.

### 3.3a Several targets per project, and selecting what a run evaluates

A project may have **any number of targets**. `mutants generate` creates the mutants of every target
at once (or only `--target …`). Each **run then evaluates a selected subset**. One run means one
`MUT_RUNNER`, one CODESYS conversion and one PLC run, however many targets the selection touches.
The intended workflow is to mutation-test everything at once, then recheck single FBs or single
mutants later.

**Selection.** `run` takes filters that combine with AND. With no filter, it runs every mutant that
is not excluded.

| Filter | Selects |
|---|---|
| `--target FB_X` (repeatable) | mutants evaluated by those targets (see the rule below) |
| `--pou NAME` (repeatable) | mutants located in those POUs |
| `--mutant ID` (repeatable) or `--mutants-from file` | exactly those mutants |
| `--status live\|dead\|stale\|never-run\|compile_error\|…` | by current derived status |
| `--operator ROR` (repeatable) | by operator |

`mt4plc run --dry-run …` prints the selection, the targets and test FBs involved, and the mutant
count, without touching CODESYS. The same filters work on `mutants list` and `report`.

**Which tests evaluate a mutant.**
- A mutant in POU *P* is evaluated by the test FB of **every selected target that owns *P***. A
  target owns *P* when *P* is its `fb` or appears in its `mutate_helpers`.
- **Dead if any of those test FBs kills it.** `killing_tests` lists the kills from all suites, each
  qualified by its test FB.
- **Shared POUs are one mutant, not one per target.** A helper listed by two targets, or a target FB
  listed as another target's helper, keeps one id and is evaluated by both suites.

**Harness for several targets.**
- Each involved target gets its own interface, wrapper and shadow suite, generated by the copied
  per-target code (names are derived from the FB name, so they do not clash).
- One `MUT_RUNNER` instantiates the baseline suite of every involved target, plus one suite instance
  per (mutant, evaluating target).
- **The baseline check is per target:** if a target's baseline suite fails, the run is invalid for
  the mutants that target evaluates.
- The old harness builds the runner for one target only. Extending it to several targets is an
  **approved change** to the copied code (§9.0).

**Verdicts across runs.**
- **A mutant's run verdict is the one from the latest run that included it.** Mutants outside a
  run's selection keep their earlier verdict, so rechecking one FB does not touch the others.
- **Every run records the project source hash and the hashes of the test FBs it used.** A verdict
  becomes **`stale`** when the current sources differ from those recorded: the mutated POU, the FB
  under test or an evaluating test FB has changed.
  - Reports flag stale verdicts, and `run --status stale` rechecks exactly those.
  - Scores can be shown as "current" (stale verdicts left out) or "last known" (stale verdicts
    included), and the report says which.
- **Reports are per target and per project.** Each mutant row shows the run its verdict came from
  and how old that run is.

**Why selection also helps with hangs.** A hanging mutant still fails the whole CODESYS run (§3.3).
With `--mutant` and `--pou` the culprit can be narrowed down by hand. Automatic bisection and
splitting large selections into several runs (`--batch-size`) are listed in `TODO.md`, not in
release 1.

### 3.4 Test plans and rendering

- **`TestPlan`:**
  - Its id is a hash of the normalized rows. It also records the target FB and its origin (`llm`
    with model and prompt, `plcverif` with the job, `human`).
  - One reader/writer handles the Koziolek format and its quirks: no header, `n(x)` repetition,
    arrays, scientific notation without a decimal point, quoted values. PLCverif output uses the
    same format.
  - `plan merge` deduplicates rows.
- **A plan is never executed.** Each platform has exactly one renderer, which interprets the plan
  into that platform's **tests**, with its own semantics.
  - `codesys` renders a CoUnit test FB (`TS_<fb>_<planid>`, one test method per plan case) into the
    working copy. It never writes into the user's sources.
  - `matiec` (release 2) renders one test FB per plan case (`FB_TEST_n`). The runner program and
    `CONFIGURATION` it also writes are harness, not tests.
- **`manifest.json`** records the plan id, the renderer and its version, the semantics, and the
  mapping from plan case (`testN`) to the generated tests (method names or test FB names).
  - Verdicts and kills belong to tests.
  - The manifest lets a kill be traced back to the plan case and its rows.
  - User-written tests have no manifest and are reported by their own names.
- **Agent loop:** an LLM or PLCverif writes a plan → `render` it into the platform's tests →
  `check` validates those tests on the original → `run`.

### 3.5 Session (`.mt4plc/session.json`, append-only)

```json
{
  "schema": "mt4plc.session/1",
  "platform": "codesys",
  "config_hash": "sha256:...",
  "checks":  [{"source_hash": "...", "ok": true, "baseline_ok": true, "inventory": ["..."], "timings_s": {}}],
  "plans":   [{"id": "sha256:...", "path": "plans/conveyor.csv", "origin": {"source": "llm", "model": "gpt-5.5", "prompt": "enhanced"},
               "rendered": {"renderer": "codesys/counit@1", "manifest": ".mt4plc/rendered/<planid>/manifest.json"}}],
  "mutants": [{"id": "m_3f9a1c2e", "pou": "FB_Conveyor", "ref": {"file": "FB_Conveyor.fb.st", "child": null},
               "line": 12, "col": 9, "operator": "ROR", "original": ">", "replacement": ">=",
               "excluded": {"reason": "infinite loop", "by": "user"}}],
  "runs":    [{"id": "...", "selection": {"target": ["FB_Conveyor"], "status": ["live"]},
               "source_hash": "...", "test_fb_hashes": {"TS_Conveyor": "sha256:..."},
               "baseline": {"TS_Conveyor": true}, "timings_s": {},
               "results": {"m_3f9a1c2e": {"status": "dead", "evaluated_by": ["TS_Conveyor"],
                                          "killing_tests": ["TS_Conveyor.Test_StartStop"]}}}],
  "analyses":[{"tool": "plcverif", "nusmv_timeout_s": 60,
               "results": {"m_3f9a1c2e": {"outcome": "equivalent", "runtime_s": 3.1, "plan": null}}}]
}
```

- **Mutant ids are deterministic:** a short hash of `(pou, ref, line, col, operator, original,
  replacement)`. Regenerating produces the same ids, without the UUID-reuse table.
- **History is kept by appending.** The current status is derived: the latest run that included the
  mutant, overridden by an `equivalent` verdict, overridden by an exclusion. `stale` is shown on top
  when the recorded hashes no longer match (§3.3a). There are no timestamped copies of the file.
- **PLCverif verdicts can go stale too:** an analysis records the source hash of the POU it analysed.

### 3.6 CLI

```
mt4plc init [--config mt4plc.toml]
mt4plc check [--no-baseline]
mt4plc mutants generate [--target ..] | list [same filters as run, --json, --with-source] | exclude <id> --reason ..
mt4plc plan import x.csv --origin llm:gpt-5.5 | merge a b -o c | render <plan>
mt4plc run [--target ..] [--pou ..] [--mutant ..] [--status ..] [--operator ..] [--dry-run] [--plan <id>] [--timeout ..]
mt4plc verify plcverif [--mutants live] [--nusmv-timeout 60] [--emit-plan]
mt4plc report [--html|--json] [same filters as run] [--scores current|last-known]
```

- **Exit codes:** 0 ok; 2 usage/config; 3 invalid baseline; 4 tool failure; 5 platform not
  supported yet.
- With `--json`, stdout carries only JSON.

### 3.7 Package layout

```
mt4plc/
  config/          schema, validation, platform dispatch (incl. PLANNED rejection)
  model/           SourceRef, PouSource, PouInterface, Mutant, MutantStatus, Session   (pure)
  analysis/        ST grammar + candidate finder
  mutation/        operators, engine, ids, apply
  plans/           TestPlan, csv format, merge, origin
  platforms/
    base.py        Platform, Project, TestRenderer, Runner + PLATFORMS / PLANNED
    codesys/       project (.fbsdev), renderer (CoUnit), runner (check, harness, c4cli, convert,
                   scriptengine, counit results)
  plcverif/        comparison harness, CLI, results -> TestPlan, outcome classifier
  report/          line scores, HTML, console, JSON, kill matrix
  app/             use cases (platform-agnostic)
  cli/
tests/
  platforms/fake.py
  contract/
```

### 3.8 Later front ends (web UI): seams kept open in release 1

A web UI is **not** part of release 1. It must be addable later as a second front end next to the
CLI, without touching the core. Four things in release 1 make that cheap. They cost little, and
they help the CLI and agents too.

1. **All behaviour lives in `app/` use cases.** `cli/` only parses arguments and prints. A web
   server would call the same functions. The import-linter rule forbids `app/` from importing `cli/`.
2. **Progress is reported as structured events**, not prints. A use case takes an `on_event`
   callback (`stage_started`, `stage_finished`, `mutant_result`, `log`, …). The CLI renders the
   events as text, `--json-events` streams them as JSON lines, and a web UI would forward them over
   SSE or a WebSocket. This matters because CODESYS runs take minutes to hours.
3. **One-run-at-a-time is enforced by a lock file** (`.mt4plc/run.lock` with pid, command and start
   time), not just by an agent rule. A UI, the CLI and agents then cannot start two CODESYS runs at
   once, and a crashed run leaves a lock that can be detected as stale.
4. **Report data is separate from rendering.** `report/` builds a typed report model (scores, line
   scores, kill matrix, mutants with source context, PLCverif outcomes). The HTML, console and JSON
   outputs are renderers of that model. Its JSON form has a versioned schema in `docs/schemas/`, so
   a UI can consume exactly what `--json` prints.

**Later, a web UI could be** a small local server (for example FastAPI) bound to `127.0.0.1`, with
the credentials staying in `.env`. It would offer:
- run control with live progress;
- a mutant browser with source diffs, filters and exclusions;
- the kill matrix and per-line scores;
- plan import, merge and render;
- the PLCverif outcomes.

That is a separate release, tracked in `TODO.md`.

## 4. What to take from the old repo (reference, not port)

| Problem | How `plcmutation` / the campaign solves it | Take for the rewrite? |
|---|---|---|
| CODESYS 4 layout (`^` containers, `\\?\` long paths, libraries, tasks) | `adapters/codesys4_project.py` | **Yes, knowledge.** Rewrite against the `Project` protocol. The edge cases are documented in `docs/codesys_api_performance_evaluation.md` |
| Converting to 3.5 in one Script Engine pass | `codesys4_materializer.py` + `materialize_project_script.py.tmpl` | **Copy as-is in release 1** (copy-first, §9.0): the three proven templates plus their filling code (`script_builder` / `codesys_adapter._run_script`). A single static runner script with a JSON job file stays an *optional later clean-up*, done only when CODESYS runs can verify it |
| Build diagnostics | `codesys4_cli.classify_mutant_build_errors`, `validate_build_script` | **Yes, the logic:** mapping compiler errors to mutants, then retrying without them |
| Starting and restarting the virtual PLC service | campaign `plcmutation_adapter.py`: `get_codesys_service_status`, `restart_codesys_control_service` | **Yes, copy-first, as it is** (§3.3b) |
| Running CoUnit and fetching results | `run_campaign_script.py.tmpl` (login/start/poll/`upload_file`), `result_parser.py` | **Yes, the sequence and the failure modes** (runtime faults, timeouts) |
| Test harness for CODESYS (all mutants in one application) | ITF interface + wrapper + shadow suite (`sut()` → `sut.Call()`) + `MUT_RUNNER` with one suite instance per mutant, plus mutant copies of `mutate_helpers` | **Yes, settled (author, 2026-12-06).** This is the design that works on CODESYS. Rewrite it cleanly inside `platforms/codesys/harness.py` and keep it there; it is not part of the platform interface. The MatIEC harness is designed separately in release 2 (for example, one build per mutant) |
| Finding mutation points | ANTLR `st.g4`, run on the body wrapped in `FUNCTION_BLOCK…END`, offsets shifted back | **Keep the grammar.** Try parsing whole POU files directly to avoid the offset shift |
| Mutant identity across regeneration | UUID plus reuse via identity tuples | **No:** use deterministic hash ids (§3.5) |
| Operators | `mutator/operators/*`, singleton repository | **Keep the operator sets.** Use a plain registry, no singletons |
| Session | `latest.json` with config, environment and state mixed, plus a timestamped copy on every save | **No:** config and session are separate; append-only history |
| PLCverif | `verif_exporter` (normalization, comparison harness), `plcverif_cli`, `plcverif_results`; campaign `plcverif_outcomes.classify` | **Yes, the knowledge** (SCL compatibility, NuSMV timeouts, the outcome classes). Rewrite with the counterexample output as a `TestPlan` |
| Plan formats and renderers | campaign `matiec_verifier` (parser, Koziolek runner, C runtime, gcov), `c4_builder` (CoUnit suite) | **Yes, the parser quirks and the CoUnit rendering** in release 1; the MatIEC parts in release 2 |
| Reports | `reporting/*` (MLOC line scores, HTML) | **Rewrite** on the new session; the old HTML is a visual reference |
| Nothing | XML model, `pou_factory`, `codegen/`, XSDs, xsdata, `.project` input, Flask `web/` | **No** |

## 5. Phases

Agents may run CODESYS themselves (§9.1), one project at a time.

**Every phase is done only when its modules meet the §6 gates:** unit tests, branch coverage and
mutation score, with surviving mutants either killed or justified.

### 5.0 Reference projects (picked from the measurement campaign, 2026-12-06)

Source: `measurement-campaign/reports/campaign.db` (`v_latest_completed`, `mutant_results`,
`plcverif_results`) and `reports/manual_exclusions.jsonl`. Each project covers a different path
through the pipeline.

| # | Artifact (campaign pair) | Origin | Covers | Known values from the campaign |
|---|---|---|---|---|
| R1 | `G4LTL_Example_IndustrialAutomation_Example4` (`_simple`) | G4LTL-ST synthesis | End-to-end baseline; PLCverif, then plan, then rerun loop; deterministic ids on a medium-sized FB | 81 mutants (LCR 56, ROR 25); 26 dead / 55 live (32.1 %); PLCverif t60: **16 equivalent / 39 counterexample**; formal stage reached 100 % (65 killed, 16 equivalent) |
| R2 | `HUMAN_GEN_BIT` (`_enhanced`) | OSCAT (Koziolek set) | Stateful FB, all three operators, a user-written-style suite; also the **release 2 MatIEC reference** (IEC-strict, has Koziolek's CSV plans) | 25 mutants (AOR 4, ROR 12, LCR 9); 24 dead / 1 live (96 %); the live mutant is a NuSMV timeout at t60. The `_simple` run was made **before** `skip_division_mod` was enabled: 29 mutants (AOR 8). This gives a two-sided check: the rewrite must produce **25 with `skip_division_mod = true` and 29 with `false`** |
| R3 | `human_plcbead_FT_AVG` (`_enhanced`) | PLC-BEAD | **`mutate_helpers`** with a helper FB (`DELAY`) and a helper function (`INC1`); PLCverif error classes | 23 mutants = FT_AVG 10 + DELAY 7 + INC1 6 (AOR 13, LCR 6, ROR 4); 10 dead / 13 live. Without `mutate_helpers` only the 10 FT_AVG mutants must appear. PLCverif: 3 `parse_error`, 10 `source_generation_error` |
| R4 | `HUMAN_GEN_SIN` (`_simple`) | OSCAT (Koziolek set) | **Compile-error path:** 4 AOR mutants on TIME operands do not compile in CODESYS. The campaign excluded them by hand; the rewrite must mark them `compile_error` automatically through the c4-cli gate and retry | 29 mutants (AOR 21, ROR 6, LCR 2); 16 dead / 9 live / 4 excluded (64 %) |
| R5 | `HUMAN_DEC_TO_HEX` (`_simple`) | Koziolek (self-written in their paper) | **Hang and exclusion path:** 8 mutants hang the PLC (loops); `STRING` output | 19 mutants (AOR 12, ROR 3, LCR 4); 10 dead / 1 live / 8 excluded (90.9 %). The 8 exclusions are in `manual_exclusions.jsonl` and become `mutants exclude` entries in the fixture. A run **without** them is expected to fail as a run-level hang, and that is a test of the failure reporting |

**Real CODESYS runs in phase 4:** R1 first, then R3. R2, R4, R5 and the handmade R6
follow before the release review.

**R6: a handmade CODESYS 4 project for what the campaign does not cover.** No campaign artifact
uses METHODs or PROPERTYs; all sources are plain IEC FBs and functions, and `mutant_results` has no
method locations. The CoUnit harness supports them, so phase 0 adds a small handmade project,
`tests/fixtures/reference/R6_handmade/`, containing:
- `FB_Valve`: a body with ROR/LCR/AOR candidates; one METHOD (`Open(Pct : INT) : BOOL`) with
  candidates; one PROPERTY (`IsOpen : BOOL`, Get accessor with a comparison);
- `Fn_Clamp`: a helper function with candidates, listed in `mutate_helpers`;
- `Fn_Unused`: a helper function with candidates, **not** listed, so it must produce no mutants;
- `TS_Valve`: a CoUnit test FB (`EXTENDS FB_TestSuite`, one `FB_Valve` instance) with a few tests
  that kill some mutants and deliberately leave at least one alive;
- one deliberate AOR candidate on a TIME operand, which must become `compile_error` like R4;
- **a second target for §3.3a:**
  - `FB_Pump`, whose body calls `FB_Valve`, with its own test FB `TS_Pump`;
  - `FB_Pump` lists `Fn_Clamp` in its `mutate_helpers` too, so `Fn_Clamp`'s mutants are evaluated
    by both suites;
  - at least one `Fn_Clamp` mutant is killed only by `TS_Pump`;
  - one project run with both targets, then a recheck with `--target FB_Valve` only and one with
    `--mutant <id>` only.

Agents write it. Its **expected mutant list is worked out by hand** and stored in `expected.toml`
(§6.0). The author opens it once in CODESYS 4, checks that it compiles and the suite passes, and
does one real run in phase 4.

**Where the fixtures come from.** Agents copy these when the repo exists. The `<pair>` values are
the campaign pair ids from the table above.

| What | Source path (author's machine) |
|---|---|
| CODESYS 4 project with its test FB | `<USERPROFILE>\c4-ws\<pair>\` (the campaign's `pair_id` is the c4-ws directory name; the agent confirms the `.fbsdev` layout and reads the test FB name from it) |
| PLCverif outputs per mutant (R1, R2, R3) | Under the same c4-ws project, in its mutation output `plcverif-analysis/` folder (location to confirm). Also the `plcverif_results` rows in `campaign.db`, and `reports/plcverif_outcomes_snapshot_20261031.csv` |
| Campaign mutation results (`latest.json`, report) | `<USERPROFILE>\Egyetem\2026-27-1\dipterv-meresek\measurement-campaign\reports\mutation_saves\<pair>\iter0\latest.json` and `report.html` |
| Test plans (CSV) | `…\measurement-campaign\artifacts\tests\passed_matiec\<pair>_passed.csv`. Checked to exist for all five: R1 3.4 kB, R2 35 kB, R3 8.7 kB, R4 1.2 kB, R5 1.6 kB |
| Original ST sources | `…\measurement-campaign\artifacts\sources\` (`g4ltl\<aid>\`, `human\<FB>\`, `human\plcbead\<FB>\`, helpers in `human\INCLUDE\`) |
| Manual exclusions (R4, R5) | `…\measurement-campaign\reports\manual_exclusions.jsonl`, the rows with `project = <pair>` |
| Expected numbers | `…\measurement-campaign\reports\campaign.db` (`v_latest_completed`, `mutant_results`); the agent generates `expected.toml` from the DB with a small script kept in `tests/fixtures/reference/` |

**Never copy:** `campaign_config.yaml` (it holds the CODESYS user name and password), `.opt`
files, `.precompilecache`, `.compileinfo`, `.bootinfo*`, or anything under `.library-cache`.

**Publishing note (not a blocker).** The fixtures contain third-party source code: G4LTL-ST
examples (GPLv3), OSCAT, the `LLM-CodeGen-TestGen` blocks, and PLC-BEAD. That only matters when
the repo is **published**:
- In a private org repo, it is essentially a non-issue.
- Before making the repo public, add the licence notices for the sources in
  `tests/fixtures/reference/NOTICE.md`. Anything that may not be redistributed gets replaced by a
  fetch script.

### Release 1

| # | Phase | Content | Done when |
|---|---|---|---|
| 0 | Reference projects | Copy R1–R5 from the paths in §5.0 into `tests/fixtures/reference/`; build the handmade R6; generate `expected.toml` from `campaign.db` (R1–R5) and by hand (R6); `.gitignore`, `.env.example` and the secret scanner in place before the first fixture commit; `AGENTS.md` and `TODO.md` (§9.4) created. These are **sanity checks, not parity requirements**. | Fixtures and expected values exist; the secret scan is clean; the author has opened R6 once in CODESYS 4 |
| 1 | Skeleton, extension point, test tooling | Local git repo `mt4plc`; Python 3.12 (`requires-python = ">=3.12,<3.13"` for now), uv, ruff, mypy (strict on pure modules); pytest with pytest-cov (branch coverage), Hypothesis, syrupy and the markers; the local gate command and pre-commit hooks (§6.4); mutmut in the WSL Ubuntu clone with `nox -s mutate` calling `wsl -d Ubuntu-24.04 …` (decision 2); committed ANTLR parser with a sync check; `platforms/base.py`, the `fake` platform, contract tests, import-linter, the `matiec` rejection with its test. | `nox -s gates` green locally, with the coverage and mutation gates active from the first commit; `init → report` runs end to end on `fake`; `platform = "matiec"` gives exit code 5 and the message |
| 2 | Config and core | Config schema and validation; `analysis/`, `mutation/` (deterministic ids, `apply`), session; `mutants generate/list/exclude`; `platforms/codesys/project.py`. | The codesys project passes the contract tests; mutant counts on the reference projects are plausible against the campaign's, and any difference is explained |
| 3 | Plans and the CoUnit renderer | `plans/`, the codesys renderer, manifests. | Campaign plans render into suites that build in c4-cli |
| 4 | CODESYS runner, `check` first | **Copy-first** (§9.0): the 3 Script Engine templates, materializer, c4-cli gate and error classification, harness generation and xUnit parser (code only; **new tests** per §6.0); new glue to config, session and deterministic ids; `check` (compile, convert, build, baseline, inventory); CoUnit harness (ITF/wrapper/shadow suite/`MUT_RUNNER`, §4); gate and retry; run; xUnit; per-test verdicts; timings. | R1 and R3: `check` passes; `run` gives plausible scores (author runs it); R4 compile errors are classified automatically; R6 two-target run and single-target / single-mutant rechecks behave as in §3.3a |
| 5 | PLCverif | Harness, CLI, results → `TestPlan`, outcome classifier. | R1 t60 ≈ 16 equivalent / 39 counterexample; R3 shows the error classes; `--emit-plan` → render → `run` kills them |
| 6 | Reports | Line scores, HTML, console, JSON, kill matrix. | Reports for the reference projects |
| 7 | Docs | README, `docs/architecture.md`, `docs/adding-a-platform.md` (the release 2 checklist), ADRs. | A new user can go from config to report on one example |

**Order:** 0 → 1 → 2 → 3 → 4 → 5 → 6 → 7.
- **Phase 4 depends only on phase 2,** not on the plan work in phase 3. R1–R6 use the CoUnit test
  FBs already in their projects as they are, so the CODESYS runner is proven without plans.
- **Phase 5** can run in parallel with phase 4.

### Release 2

| # | Phase | Content | Done when |
|---|---|---|---|
| 8 | `matiec` platform | `platforms/matiec/`: `.st` project, Koziolek renderer, `iec2c`/gcc/runtime runner with one build per mutant, timeouts, parallel jobs, gcov. Move `matiec` from `PLANNED` to `PLATFORMS`. | Passes `tests/contract/`; OSCAT GEN_BIT runs end to end locally (MatIEC needs a Linux or WSL toolchain); no change outside `platforms/matiec/`, the registry and the docs |

## 6. Testing strategy

**The rule: every module has unit tests from its first commit, and the local gate command (§6.4)
enforces coverage and mutation gates on it.** Code that only runs against real tools (CODESYS, c4-cli, PLCverif) is kept thin. The
logic around it is pure Python and fully tested.

### 6.0 Where tests and expected values come from

**No test is copied from the old repo or the campaign; every test is written new.** The old tests
are not trusted.

**Expected values come only from:**
1. the module's written contract (docstring or the spec in this plan);
2. **recorded real tool outputs**, which are ground truth (c4-cli logs, CODESYS messages, xUnit
   files, PLCverif logs, campaign results);
3. values worked out by hand in the test itself.

**Never** take an expected value by running the implementation and pasting its output. The one
exception is snapshot tests, and every new or changed snapshot is reviewed.

**For copied code, tests are written against the contract and the recorded outputs, not by reading
the implementation.** The agent session that writes the tests for a copied module is not the one
that copied it, and gets only the module's interface, contract and fixtures. Mutation testing then
shows what the tests missed.

**The old tests may be read once, after the new suite is written, as a checklist of scenarios.**
Any scenario that is missing is re-derived under the rules above, never copied.

### 6.1 Test layers

| Layer | What | Tools | Runs |
|---|---|---|---|
| Unit | Pure functions and classes: config validation, operators, `apply`, mutant ids, candidate finding, plan parsing and merge, status derivation, session (de)serialization, report computations, outcome classification | pytest | Every local check |
| Property-based | **Plans:** read→write→read round-trips, and merge is idempotent. **Mutants:** `apply` changes exactly one token at the recorded position; ids are deterministic and unique per project; the original line is restored after undo. **Positions:** a multi-POU file maps back to the right body | Hypothesis | Every local check |
| Snapshot | Generated text: CoUnit suites from plans, harness files (interface, wrapper, shadow suite, mutant copies, `MUT_RUNNER`), Script Engine job JSON, HTML and JSON reports. Snapshot changes are reviewed in the commit diff | syrupy | Every local check |
| Tool boundary | `c4-cli`, CODESYS, PLCverif and NuSMV are called through one subprocess wrapper. Tests replay **recorded real outputs**: c4-cli build errors, CODESYS message dumps, CoUnit xUnit files, runtime faults, PLCverif logs for each outcome class. These come from `c4-ws` and the campaign, so the parsing and error classification are tested without the tools | pytest + fixtures | Every local check |
| Contract | `tests/contract/` for every registered platform (§3.2) | pytest (parametrized) | Every local check |
| End to end on `fake` | The whole CLI path (`init → check → generate → run → verify → report`), including `--json` output, exit codes and the `matiec` rejection. Run twice: **without any test plan** (hand-written tests only) and with a plan | pytest + `CliRunner`/subprocess | Every local check |
| Integration | Real CODESYS, c4-cli and PLCverif on the reference projects | pytest markers `codesys`, `plcverif` | Run by the author, before each release and after harness or runner changes |

**The IronPython scripts** (the three copied templates) run inside CODESYS, so it cannot be tested automatically against the real
API. It is kept as thin as possible: it reads a job file, calls the API and writes a result file.
All decisions are made in CPython, before the job is written or after the result is read. The
script itself:
- is written in the Python subset that CODESYS's script engine accepts;
- is unit-tested in CPython against stub objects for `projects`, `online` and `system`, so each job
  type and each failure path is executed once;
- is excluded from the mutation gate (see 6.3).

### 6.2 Coverage gates

- **Branch coverage of at least 95 %** for `config`, `model`, `analysis`, `mutation`, `plans`,
  `app`, `report` and `plcverif` (excluding its subprocess call).
- **At least 90 % overall**, excluding the IronPython runner script and the generated ANTLR parser.
- `# pragma: no cover` is allowed only with a reason on the same line. The gate command greps for pragmas without
  a reason.

### 6.3 Mutation testing of mt4plc itself

Yes, this is possible, and it fits the topic: the mutation testing tool is itself mutation-tested.

**Tool: mutmut 3.**
- mutmut requires fork support, so on Windows it only runs inside WSL. Native Windows support is an
  open, unfinished PR.
- **Settled: mutmut inside WSL (Ubuntu)**, running on a clone inside the WSL filesystem. Running on
  `/mnt/c` is slow, so the clone is synced from the Windows repo with a local `git pull`. The code
  being mutated (the core and the `fake` platform) needs no CODESYS, so it runs fine there.
  `nox -s mutate` calls `wsl -d <distro> …`, so the command can be started from Windows.
- mutmut 3 only mutates code inside functions. That fits here, because module-level code is mostly
  constants and dataclass definitions.

**Scope:**
- **Mutated:** `config`, `model`, `analysis` (excluding the generated parser), `mutation`, `plans`,
  `app`, `report`, `plcverif` (parsing and classification), and the pure parts of
  `platforms/codesys`: job building, harness and renderer text generation, xUnit parsing, and
  build-error classification.
- **Not mutated:** the generated ANTLR parser, the IronPython runner script, the subprocess wrapper,
  and the CLI argument wiring (the end-to-end tests cover it).

**Gates:**
- **At the end of every phase:** a run on the packages the phase touched. Both tools keep results,
  so unchanged mutants are not rerun.
- **Before each review checkpoint and before a release:** a full run.
- Target: a **mutation score of at least 85 % per mutated package**, with surviving mutants
  triaged.

**Triage of survivors.** For each surviving mutant, do one of three things:
1. add a test that kills it;
2. mark it equivalent with `# pragma: no mutate` plus a reason, and record it in
   `docs/mutation-exclusions.md`;
3. simplify the code, if the mutant shows dead or redundant logic.

**For the thesis:** this dogfooding gives a concrete, citable statement about the tool's own test
quality (coverage, mutation score, number of justified equivalents). It also supports the threats to
validity, since bugs in the tool itself would distort the PLC results.

### 6.4 Running the gates locally (no CI yet)

There is no CI for now. All gates run on the author's Windows machine, through **one command**, so
agents and the author check exactly the same thing.

| Command | Contents | When |
|---|---|---|
| pre-commit hooks | ruff (lint + format), mypy on changed files, the `no cover/no mutate` pragma check, fast unit tests | Every commit (installed in phase 1) |
| `nox -s tests` | All non-integration tests with branch coverage and the §6.2 thresholds (`--cov-fail-under`), plus import-linter | Before every commit an agent hands over |
| `nox -s mutate -- <packages>` | Mutation run on the given packages against the §6.3 threshold | End of each phase |
| `nox -s gates` | `tests` plus a full mutation run plus the ANTLR sync check | Before review checkpoints and releases |
| `pytest -m codesys` / `-m plcverif` | Integration tests against the real tools | By agents or the author, one CODESYS run at a time (§9) |

**Rules:**
- **A phase is done when `nox -s gates` passes locally,** and the phase report contains its output
  (coverage per package, mutation score per package, the list of new exclusions).
- **Nothing may depend on CI existing.** The `nox` sessions are the contract, and a later CI only
  calls them.
- **Repo:** a local git repo from day one, with a commit per agent work package. Before the first
  push to the research group's GitHub org, check that the fixtures contain no credentials or absolute
  personal paths. Licence notices only matter if the repo is made public (§5.0).

**Future work: CI.** Once the org repo exists, add GitHub Actions on Linux that run `nox -s tests`
on every push and `nox -s gates` nightly. With CI on Linux, mutmut no longer needs WSL. The
`codesys` and `plcverif` integration tests stay local, because they need Windows and licensed tools.

## 7. Risks

- **The extension point erodes during release 1** (CoUnit names, `.fb.st` paths or harness details
  leaking into the core). Countermeasures: the `fake` platform, the contract tests and the
  import-linter rule. Release 2's done criterion measures it.
- **Positions in multi-POU `.st` files (release 2).** The `Project.read` contract returns absolute
  body spans. `fake` already uses several POUs per file.
- **Rewriting the CoUnit harness** is the most delicate step: shadow-suite rewriting, methods and
  properties on the wrapper, and helper mutant copies. Test the generated files in unit tests and
  with c4-cli on the reference projects before the first CODESYS run.
- **Cost of `check`.** The baseline run adds a few minutes. It is cached on the source hash;
  `--no-baseline` exists for iteration.
- **Conversion time** for large projects (SEQUENCE_8: > 3600 s) remains. The `check` timings will
  show where it goes.
- **TDK numbers stay with the frozen campaign setup.** `mt4plc` is not used to regenerate them.

## 8. Decisions (all settled)

1. ~~Name~~ **Settled: `mt4plc`** (package, CLI and repo; author, 2026-12-06).
2. ~~Mutation tool~~ **Settled: mutmut in WSL.** WSL works, checked 2026-12-06: Ubuntu on WSL2, default
   distro, Python 3.12.3, uv installed, and the mutmut smoke test passed. The plan assumes this
   environment; there is no fallback.

The test harness is settled. CODESYS keeps the existing ITF/wrapper/shadow suite/`MUT_RUNNER`
design. MatIEC gets its own harness in release 2, behind the same `Runner` interface.

## 9. Running the rewrite with coding agents

The phases are written as agent-sized work packages: one phase per session, with the §6 gates as
objective "done" criteria. An `AGENTS.md` in the new repo holds the rules:
- **CODESYS runs are allowed** (author, 2026-12-06), but only **one at a time**, because there is a
  single virtual PLC and a single CODESYS 3.5 instance. Every run is listed in the phase report with
  its project, duration and result. Batches over many projects still need the author's go-ahead.
- **Open questions go into `TODO.md`** (§9.4). An agent never decides an open question silently.
- Never loosen a gate to make `nox -s gates` pass, and never accept snapshot or exclusion changes
without listing them in the phase report.

### 9.0 Copy-first rule for proven tool-facing code

Code that talks to CODESYS, c4-cli or PLCverif **and has worked in the campaign** is copied as-is
and only wrapped. Rewriting it would throw away verification that only real tool runs can provide.

**Copied as-is:**
- the 3 Script Engine templates and their filling code;
- `codesys4_materializer` / `codesys4_conversion`;
- `codesys4_cli` (gate and error classification);
- the harness part of `codesys4_mutation`;
- `result_parser`;
- the campaign's virtual-PLC handling (`get_codesys_service_status`,
  `restart_codesys_control_service`) (§3.3b);
- the PLCverif harness, CLI and results modules, and the campaign's `plcverif_outcomes`;
- `c4_builder`'s CoUnit rendering.

**Tests are not copied** (author, 2026-12-06): the copied code gets a new test suite, written under
the §6.0 rules.

**Allowed changes:**
- imports and names;
- adapters to the new types: config, session, deterministic mutant ids, the `Project` protocol;
- removing dead branches (XML, legacy `.project`);
- **extending the harness from one target to several in one `MUT_RUNNER`** (approved by the author,
  §3.3a). The per-target generation stays as it is; only the runner and the orchestration around it
  change.

The phase report lists every other change with a reason, and the author reviews it as a diff against
the old file.

### 9.1 Inputs the author provides up front

| Input | Why agents cannot do it alone |
|---|---|
| ~~Python version~~ **3.12** (matches WSL's 3.12.3). ~~Name, mutation tool, WSL~~ **settled**. **mt4plc's own licence: TBD → `TODO.md`** | Ownership decisions |
| Fill the local `.env` (CODESYS user and password, tool paths) and the gateway/device in `mt4plc.toml`. The tool starts the virtual PLC itself, with the campaign's code (§3.3b) | Machine-specific; credentials stay with the author and never enter the repo |
| ~~Reference projects~~ **Done:** R1–R5 picked, with their source paths, and R6 handmade (§5.0). Agents copy them in phase 0 | — |
| ~~Permission to harvest recorded tool outputs~~ **Given**, implied by the fixture paths in §5.0. The secret scanner and the phase 0 checks guard against credentials | — |
| ~~Whether agents may run CODESYS~~ **Yes**, one run at a time (see the rules above) | — |

### 9.2 Review checkpoints

| After | What to review | Why it needs a human |
|---|---|---|
| Phase 1 | `platforms/base.py` protocols, config schema, session schema, CLI surface, `AGENTS.md` | Everything else builds on these. A wrong interface is the most expensive mistake to fix later |
| Phase 2 | Mutant counts per operator on the reference projects compared with the campaign; spot-check 10 mutants with `mutants list --with-source` | Judging whether a difference is a bug or an improvement needs domain knowledge |
| Phase 3 | One rendered CoUnit suite per reference project; the snapshot diff | Plausibility of the test semantics |
| Phase 4 | Diff of copied CODESYS modules against the old repo (only glue may differ); the agents' run log for `check` and `run` on R1, R3 and R6 | Confirms the copied code still behaves the same in the new pipeline |
| Phase 5 | PLCverif outcomes on Example4 | Confirms the classification matches what was seen in the campaign |
| Phase 6–7 | HTML report, README walkthrough | Visual and usability judgement |
| Ongoing | Every diff to `docs/mutation-exclusions.md`, `# pragma: no cover/no mutate`, snapshot updates and gate thresholds | Agents under a gate tend to mark survivors "equivalent" or accept snapshots to get green. This is the one place to be strict |

**Spot-check test quality too:** do the tests assert meaningful things, and do the expected values
come from the allowed sources in §6.0?

### 9.3 Parallel work

Phase 5 (PLCverif) can run in parallel with phase 4 (CODESYS runner) in a separate worktree. It is
also largely copy-first: `verif_exporter`, `plcverif_cli`, `plcverif_results` and the campaign's
outcome classifier.

### 9.4 `TODO.md` in the repo: open questions

Phase 0 creates `TODO.md` in the repo root, alongside `AGENTS.md`. It holds every question that is
**not decided yet**.

**Rules:**
- An agent that meets an undecided question adds it here, with context, options and a recommendation,
  instead of choosing silently. If the work cannot continue without an answer, the agent picks the
  most reversible option and marks it `provisional`.
- The author answers in the file. Each answered item moves to the "Decided" section with a date, and
  becomes an ADR in `docs/adr/` if it shapes the architecture.
- Open items are reviewed at every checkpoint (§9.2).

**Initial contents:**

```markdown
# TODO: open questions

## Open
- [ ] **Licence of mt4plc itself**: TBD (author). Needed before the repo is pushed to the research
      group's GitHub org. Constraint: compatible with fixtures that include GPLv3 sources.
- [ ] **Fixture licences** (TBD, author): G4LTL-ST examples (R1, GPLv3 per the folder name), OSCAT
      (R2, R4), LLM-CodeGen-TestGen self-written blocks (R5, from Koziolek et al.), PLC-BEAD (R3).
      Only matters for a public repo; then add NOTICE.md or replace with fetch scripts.
- [ ] **Org repo visibility** (private or public): decides whether the fixture licences matter.
- [ ] **CI**: GitHub Actions on Linux calling `nox -s tests` / `nox -s gates`. Open: whether CODESYS
      integration tests ever run in CI (Windows runner, licences, credentials from CI secrets).
- [ ] **c4-ws layout** of the reference pairs: confirm the `.fbsdev` location, the test FB names and
      where the PLCverif outputs are stored (phase 0 agent).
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
- 2026-12-06: several targets per project; each run evaluates a selected subset of mutants (target,
  POU, mutant id, status, operator) in one MUT_RUNNER; verdicts go stale when sources change.
- 2026-12-06: test plans are completely optional; the tool is fully usable with hand-written tests only.
- 2026-12-06: a test plan (Koziolek CSV) is never a test, only a plan each platform interprets; tests
  are CoUnit test FBs (codesys) or test FBs (matiec).
- 2026-12-06: name `mt4plc`; Python 3.12; platforms `codesys` (release 1) and `matiec` (release 2,
  rejected with a message in release 1); mutmut in WSL; no backward compatibility; no CI for now;
  credentials in a git-ignored `.env`; agents may run CODESYS, one run at a time; the CoUnit harness
  design is kept for codesys; tests are written new; reference projects R1–R6.
```

