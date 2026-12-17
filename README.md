# mt4plc

Mutation testing for PLC programs. mt4plc changes one operator at a time in the function blocks
you name (a **mutant**), runs your unit tests against every mutant, and reports which mutants the
tests detect (**dead**) and which they miss (**live**). Optionally it asks PLCverif whether a live
mutant is equivalent to the original, and turns PLCverif's counterexamples into test plans.

Release 1 supports one platform, `codesys`: CODESYS 4 projects (`.fbsdev`) with CoUnit tests,
executed on CODESYS 3.5 and its virtual PLC. `matiec` (plain IEC 61131-3 `.st` files) is planned
for release 2 and is rejected with exit code 5.

| Document | What |
|---|---|
| This README | install, config, walkthrough from config to report, exit codes, developer setup |
| [`docs/architecture.md`](docs/architecture.md) | packages, data flow, session, platforms, harness, reports |
| [`docs/adding-a-platform.md`](docs/adding-a-platform.md) | the release 2 checklist (`matiec`) |
| [`docs/adr/`](docs/adr/README.md) | architecture decision records |
| [`docs/contracts/`](docs/contracts/) | the contracts of the copied tool-facing modules |
| [`docs/schemas/report-1.schema.json`](docs/schemas/report-1.schema.json) | the JSON report schema |
| [`mt4plc_refactor_plan.md`](mt4plc_refactor_plan.md) | the original specification of release 1, kept as a design record (not updated) |
| [`AGENTS.md`](AGENTS.md) | rules for contributors and AI agents |

## How it works

```
init ─► check ─► mutants generate ─► run ─► (verify plcverif) ─► report
        │                            ▲
        └ mandatory, cached ─────────┘  run evaluates a selection; rerun any part later
```

| Step | Does | Needs CODESYS |
|---|---|---|
| `init` | validates `mt4plc.toml` against the project, creates `.mt4plc/session.json` | no |
| `check` | compiles with c4-cli, converts to CODESYS 3.5 and builds, runs the unmutated tests of every target once | yes |
| `mutants generate` | finds AOR, ROR and LCR mutants in each target FB and its `mutate_helpers` | no (needs a passed `check`) |
| `run` | builds one harness with the selected mutants, runs it on the virtual PLC, records a verdict per mutant | yes |
| `verify plcverif` | optional: equivalence check of live mutants with PLCverif and NuSMV | no (needs PLCverif) |
| `report` | scores, line scores, kill matrix, mutants; console, JSON or HTML | no |

Words used here: a **target** is one FB under test with its tests. **Tests** are the methods of a
CoUnit test FB. A **test plan** is an optional Koziolek-style CSV that mt4plc renders into a CoUnit
test FB; it is never a test itself.

## Install

Requirements: Windows (for the `codesys` platform), [uv](https://docs.astral.sh/uv/), git.
mt4plc uses Python 3.12; uv installs it if needed.

```powershell
git clone https://github.com/ftsrg/mt4plc.git
cd mt4plc
uv sync
uv run mt4plc --help
```

`uv run mt4plc ...` works from the repository folder and from any folder below it. The examples
below run in a work folder under the repository's `build/` folder (git-ignored), so `uv run` finds
the project and mt4plc finds the repository's `.env`.

## Prerequisites per platform

| Platform / tool | Needed for | Setting (`.env`) |
|---|---|---|
| `codesys`: CODESYS 4 with `c4-cli.exe` | `check`, `run` (compile, mutant gate) | `MT4PLC_C4CLI` |
| `codesys`: CODESYS 3.5 (`CODESYS.exe`, Script Engine; tested with 3.5.21.50 SP21 Patch 5) with the CoUnit library | `check`, `run` (build, PLC run) | `MT4PLC_CODESYS35` |
| `codesys`: the virtual PLC, CODESYS Control Win V3 x64, as a Windows service | `check` (baseline), `run` | `MT4PLC_PLC_SERVICE` (service name), `MT4PLC_PLC_SYSTRAY` (path of `CODESYSControlSysTray.exe`; needed without administrator rights) |
| `codesys`: a PLC user | the login to the virtual PLC, if it requires one | `MT4PLC_CODESYS_USER`, `MT4PLC_CODESYS_PASSWORD` (no login without a user) |
| PLCverif CLI (`plcverif-clic.exe`) and NuSMV (optional) | `verify plcverif` only | `MT4PLC_PLCVERIF`, `MT4PLC_NUSMV` |
| `matiec` | release 2 | |

### Machine settings: `.env`

Tool paths and credentials never go into `mt4plc.toml`. Copy [`.env.example`](.env.example) to
`.env` and fill it in:

```dotenv
MT4PLC_CODESYS_USER=<plc user>
MT4PLC_CODESYS_PASSWORD=<plc password>
MT4PLC_CODESYS35=C:\Program Files\CODESYS <version>\CODESYS\Common\CODESYS.exe
MT4PLC_C4CLI=C:\Program Files\CODESYS-4\c4-cli.exe
MT4PLC_PLCVERIF=<path>\plcverif-clic.exe
MT4PLC_NUSMV=<path>\NuSMV.exe
MT4PLC_PLC_SERVICE=<name of the CODESYS Control Win service>
MT4PLC_PLC_SYSTRAY=<path>\CODESYSControlSysTray.exe
```

- Lookup order: real environment variables, then `.env` in the project folder, then `.env` in the
  repository root (the nearest folder above with `.git`). An empty value counts as not set.
- `.env` is git-ignored; never commit it. The password reaches CODESYS only through the
  environment of the CODESYS process and is redacted from messages and the session.
- A missing CODESYS setting stops `check` or `run` with exit 2 and names the key; a missing
  PLCverif setting stops `verify plcverif` with exit 4.

## The config file: `mt4plc.toml`

One file per project, next to the project. Example (the R6 reference project,
`tests/fixtures/reference/R6_handmade/`), annotated:

```toml
[project]
platform = "codesys"            # "codesys"; "matiec" is rejected in release 1 (exit 5)
path     = "R6_handmade.fbsdev" # the CODESYS 4 project folder, relative to this file

[[target]]                      # one entry per FB under test; any number
fb             = "FB_Valve"     # the function block under test; always mutated
mutate_helpers = ["Fn_Clamp"]   # optional: other POUs to mutate with it
test           = "TS_Valve"     # the CoUnit test FB in the project ...
# plan         = "plans/valve.csv"  # ... or a test plan to render into one (exactly one of test / plan)

[[target]]
fb             = "FB_Pump"
mutate_helpers = ["Fn_Clamp"]   # a POU may be listed by several targets: one mutant, both suites run it
test           = "TS_Pump"

[mutation]                      # optional
operators = ["AOR", "ROR", "LCR"]   # default: all three
skip_division_mod = true        # default true: no mutant replaces an operator by / or MOD

[codesys]                       # required for platform = "codesys"
gateway = "Gateway-1"           # the gateway name of your CODESYS 3.5 installation
device  = "0001"                # the device address of the virtual PLC
```

**Where to find `gateway` and `device`.** In the CODESYS 3.5 IDE, open a project with a CODESYS
Control Win device, double-click the device and open "Communication Settings": the gateway's name
is shown there, and "Scan Network" shows the virtual PLC with its address. If the machine has only
one gateway, mt4plc uses it whatever `gateway` says; if the name matches none of several, the run
fails and the message lists the available gateways. The reference projects' values (`Gateway-1`,
`0001`, marked "provisional" in their `mt4plc.toml`) are the author's machine's.

Rules checked by `init` (file-based; no tool is started):

1. `platform` first: an unknown value lists the valid ones; `matiec` exits 5.
2. Every named object exists exactly once in the project (case-insensitive).
3. `fb` and `test` are function blocks; on `codesys`, `test` extends `FB_TestSuite` and declares
   exactly one instance of `fb`.
4. `mutate_helpers` does not contain the target's own `fb` or any test FB.
5. Each `fb` is the `fb` of at most one `[[target]]`.
6. `fb` has no `VAR_IN_OUT` (not supported yet).

Unknown sections and keys are refused. Names in all commands are case-insensitive; mutant ids are
exact.

## Quick example without CODESYS

The test-only `fake` platform that runs the whole pipeline in the test suite **cannot be selected
from a config file**: `platform = "fake"` gives `unknown platform 'fake'; valid platforms: codesys`
(exit 2). Without CODESYS you can validate a config, look at an empty report, and work with test
plans. On a copy of the R1 reference project, from the repository root (the target folder must not
exist yet; `Copy-Item` would copy into it, and `init` would then say `session kept`):

```powershell
New-Item -ItemType Directory -Force build\walkthrough | Out-Null
Copy-Item -Recurse tests\fixtures\reference\R1_g4ltl_ex4 build\walkthrough\R1
cd build\walkthrough\R1

uv run mt4plc init
uv run mt4plc plan import G4LTL_Example_IndustrialAutomation_Example4_simple_passed.csv --origin llm:gpt-5.5:enhanced
uv run mt4plc plan render G4LTL_Example_IndustrialAutomation_Example4_simple_passed.csv
uv run mt4plc report
```

Output on stdout. `...` marks text left out: paths are shortened, plan ids are printed as the
full `sha256:` hash (64 hex digits), and the report has one line per target and an empty
`mutants:` section:

```
config ok: codesys project ...\build\walkthrough\R1\G4LTL_Example_IndustrialAutomation_Example4_simple.fbsdev
targets: G4LTL_Example_IndustrialAutomation_Example4
session created: .mt4plc\session.json
imported plan sha256:0f696c03... for G4LTL_Example_IndustrialAutomation_Example4
rendered plan sha256:0f696c03...: .mt4plc/rendered/0f696c03.../manifest.json
mt4plc report (codesys), scores: current, targets: all
project: 0 mutants, n/a | dead 0 | live 0 | ...
target G4LTL_Example_IndustrialAutomation_Example4 (G4LTL_Example_IndustrialAutomation_Example4_Tests): 0 mutants, n/a | ...
mutants:
```

The rendered CoUnit suite is in `.mt4plc/rendered/<plan id>/files/`; `manifest.json` maps each
plan case to its test method. `mutants generate` and everything after it need a passed `check`,
which needs CODESYS.

## Walkthrough: from config to report on R6

R6 (`tests/fixtures/reference/R6_handmade/`) is a small CODESYS 4 project with two targets
(`FB_Valve`, `FB_Pump`), a shared helper (`Fn_Clamp`), a METHOD, a PROPERTY and one mutant that
does not compile. It needs the CODESYS prerequisites and a filled `.env`. Set `[codesys] gateway`
and `device` to your machine's values first.

**Never build inside `tests/fixtures/`**: copy the project to a work folder first. A build in place
leaves caches that break the tests.

- **One CODESYS job at a time per machine.** mt4plc takes the machine-wide lock itself; a second
  `check` or `run` waits and says so. Contributors working inside this repository wrap every
  command that starts CODESYS in `python tools/codesys_lock.py run --label '<what>' -- <command>`
  (see [Development](#development)).
- **Output streams.** Results go to stdout; progress lines (`... check`, `done check (484.5 s)`)
  and per-mutant lines go to stderr. In Windows PowerShell 5.1, redirecting stderr (`2>`,
  `2>&1`) shows mt4plc's progress lines as `NativeCommandError` records; that is harmless.

### 1. Copy and `init`

From the repository root (the target folder must not exist yet; `Copy-Item` would copy into it):

```powershell
New-Item -ItemType Directory -Force build\walkthrough | Out-Null
Copy-Item -Recurse tests\fixtures\reference\R6_handmade build\walkthrough\R6
uv run python -m tests.device_cache build\walkthrough\R6\R6_handmade.fbsdev
cd build\walkthrough\R6
uv run mt4plc init
```

The second line copies the project's CODESYS device description from your CODESYS installation
into the copy (`Devices/.devDesc-cache`): the repository does not redistribute CODESYS files, and
c4-cli does not compile without it. Your own projects already have it.

```
config ok: codesys project ...\build\walkthrough\R6\R6_handmade.fbsdev
targets: FB_Valve, FB_Pump
session created: .mt4plc\session.json
```

Progress lines (`... validate`, `done validate (0.0 s)`) go to stderr; results go to stdout.

### 2. `check`

Optional smoke test first: `uv run mt4plc check --no-baseline` compiles with c4-cli and converts
and builds in CODESYS 3.5 without the PLC run (about 4 minutes on R6), so a wrong tool path shows
up early. It does not test the virtual PLC, the login or `[codesys]`, and the full `check`
afterwards does the compile and build again.

```powershell
uv run mt4plc check
```

```
... check                                    (stderr)
done check (484.5 s)                         (stderr)
check ok: baseline passed, 26 objects        (stdout)
```

About 8 to 9 minutes on the author's machine: compile, conversion to 3.5 and build, then one harness
with both baseline suites, a virtual PLC restart and one PLC run. A second `check` on unchanged
sources is instant: `check ok (cached): baseline passed, 26 objects`. Options: `--no-baseline`
(compile and build only), `--timeout SECONDS` (how long the PLC runs the tests; default 60).

### 3. `mutants generate`, `list`, `exclude`

```powershell
uv run mt4plc mutants generate
uv run mt4plc mutants list --pou Fn_Clamp --with-source
uv run mt4plc mutants exclude m_212cbc36 --reason "walkthrough example"
```

```
29 new mutants, 29 in total (FB_Valve 25, FB_Pump 12)

m_19fff4fb Fn_Clamp:8:7 ROR < -> >= never-run
    - IF (X < Lo) OR (Hi < Lo) THEN
    + IF (X >= Lo) OR (Hi < Lo) THEN
...                                  (7 more mutants, each with its two lines)
8 mutants
excluded m_212cbc36
```

- `Fn_Clamp`'s mutants count for both targets, so the per-target numbers add up to more than the
  total.
- Ids are deterministic: generating again on unchanged sources gives the same ids and adds none.
- `mutants generate --target FB` generates for some targets only.
- An excluded mutant is never run and not scored. Exclude mutants you have shown to be
  equivalent, or that fault the PLC, and give the reason. `m_212cbc36` is excluded here only as an
  example (it would be live: no test uses `Cmd = 100`); the numbers in steps 4 and 5 include this
  exclusion.

### 4. `run`

Look at the selection first; `--dry-run` starts no tool:

```powershell
uv run mt4plc run --dry-run
uv run mt4plc run
```

```
would run 28 mutants with FB_Valve (TS_Valve), FB_Pump (TS_Pump)
  m_9d835c27
  ...
```

`run` builds one harness with all selected mutants, gates it with c4-cli (mutants that do not
compile become `compile_error` and the gate is retried without them), builds it in CODESYS 3.5,
restarts the virtual PLC, runs it and reads the CoUnit report. Output of `uv run mt4plc run`, in
the order it appears (about 8 minutes on the author's machine):

```
... prepare                                  (stderr)
done prepare (316.6 s)                       (stderr)
... execute                                  (stderr)
done execute (152.9 s)                       (stderr)
m_9d835c27: dead                             (stderr, one line per mutant)
m_0e2f416f: dead
...
m_c61f830b: dead
run r0001: 28 mutants (compile_error 1, dead 22, live 5) with FB_Valve (TS_Valve), FB_Pump (TS_Pump)    (stdout)
```

The per-mutant lines come after `done execute`, all at once. When stdout and stderr go to
different files, the summary line is the only line on stdout. Without the exclusion of step 3 the
same run has 29 mutants: 22 dead, 6 live, 1 compile_error. `--timeout SECONDS` bounds the PLC run
(default 60).

If a mutant makes the PLC fault (for example an array index out of range), the run fails with exit
4 and the message says how to find and exclude the mutant: with several mutants, find it with
`run --mutant ID`, then `mutants exclude ID --reason "PLC runtime fault"`.

### 5. `report`

```powershell
uv run mt4plc report                      # console
uv run mt4plc report --json > report.json # JSON, schema mt4plc.report/1
uv run mt4plc report --html > report.html # one self-contained HTML page
```

The report is printed on stdout; redirect it to keep it. Excerpt of R6's console report after
steps 3 and 4 (`...` marks lines and fields left out):

```
mt4plc report (codesys), scores: current, targets: all
project: 29 mutants, 81.5 % | dead 22 | live 5 | compile_error 1 | equivalent 0 | excluded 1 | never-run 0 | obsolete 0 | stale 0
target FB_Valve (TS_Valve): 25 mutants, 73.9 % | dead 17 | live 6 | compile_error 1 | ... | excluded 1 | ...
target FB_Pump (TS_Pump): 12 mutants, 66.7 % | dead 8 | live 4 | compile_error 0 | ...
tests and plans:
  FB_Valve TS_Valve [configured]: 25 mutants, 73.9 % | dead 17 | live 6 | never-run 0
  ...
lines:
  ...
  Fn_Clamp.fn.st:8 6 mutants, 50.0 %  IF (X < Lo) OR (Hi < Lo) THEN
  ...
mutants:
  ...
  m_0a43bd53 Fn_Clamp:8:13 LCR OR -> AND: dead killed by TS_Pump.Test_LowDemand [r0001, 8 min ago]
      targets: FB_Valve: live; FB_Pump: dead
  ...
```

Without the exclusion the project score is 78.6 % (22 dead, 6 live) and FB_Valve's 70.8 %.

- The score is `dead / (dead + live)`. A target's score uses its own tests' verdicts; the project
  score uses the combined verdict (dead if any target's tests kill the mutant).
- `--scores current` (default) leaves stale verdicts out of the score; `--scores last-known`
  includes them.
- `report` takes the same filters as `run` (below); `--target` scopes the verdicts to those
  targets.

### 6. Rechecks

After editing a source or a test FB, run `check` again; verdicts made on the old sources are
flagged **stale**.

```powershell
uv run mt4plc check
uv run mt4plc mutants list --status stale
uv run mt4plc run --status stale           # recheck exactly the stale verdicts
uv run mt4plc run --target FB_Valve        # recheck one FB; FB_Pump's verdicts stay
uv run mt4plc run --mutant m_0a43bd53      # recheck one mutant (repeatable)
uv run mt4plc run --mutants-from ids.txt   # ids, one per line
```

Each run records its own verdicts; mutants outside its selection keep their earlier verdicts.

### 7. Test plans (optional)

A plan is a headerless CSV, one row per line: `testN, stateK, i|o, <fb>.<variable>, value`. Each
`testN` group is a plan case; it becomes one test method.

```powershell
uv run mt4plc plan import plans\valve.csv --origin llm:<model>[:<prompt>]   # or human, plcverif[:<job>]
uv run mt4plc plan merge a.csv b.csv -o merged.csv   # drops duplicate cases; needs no config
uv run mt4plc plan render <plan file or id prefix>   # into .mt4plc/rendered/
uv run mt4plc run --plan <plan file or id prefix>    # try the plan's tests for one run
```

- `run --plan` evaluates the plan's target with the rendered tests for this run only. The plan's
  tests are checked first (one more CODESYS job per new plan). Its verdicts do not replace the
  target's own; the report's "tests and plans" table compares them.
- To use a plan for good, name it in the config (`plan = "plans/valve.csv"` instead of `test`),
  then `check` and `run`.

### 8. PLCverif (optional)

Needs `MT4PLC_PLCVERIF` and `MT4PLC_NUSMV`; no CODESYS. It analyses the live mutants (and stale
`equivalent` ones). Mutants in a METHOD or PROPERTY are skipped.

```powershell
uv run mt4plc verify plcverif                       # --mutants live is the default and only value
uv run mt4plc verify plcverif --nusmv-timeout 60 --emit-plan
uv run mt4plc verify plcverif --target FB_Valve     # analyse against these targets only
```

- An `equivalent` outcome overrides the run verdict (the mutant is no longer scored as live) until
  the sources of its job change.
- With `--emit-plan`, the counterexamples of each target are written as a plan to
  `.mt4plc/plans/<fb>_plcverif_<short id>.csv` and recorded. Then `plan render <id>` and
  `run --plan <id>` try them against the mutants.
- On R1 (NuSMV timeout 60 s) the 55 live mutants gave 16 `equivalent` and 39 `counterexample`, as
  in the measurement campaign. R3 gives `parse_error` (PLCverif does not resolve `LIMIT`).

## Selection filters

`run`, `mutants list` and `report` take the same filters. They combine with AND; no filter selects
every mutant that is not excluded.

| Filter | Selects |
|---|---|
| `--target FB` (repeatable) | mutants owned by those targets, with verdicts in their scope |
| `--pou NAME` (repeatable) | mutants located in those POUs |
| `--mutant ID` (repeatable), `--mutants-from FILE` | exactly those mutants |
| `--status S` (repeatable) | `never-run`, `live`, `dead`, `compile_error`, `equivalent`, `excluded`, `obsolete`, `stale` |
| `--operator OP` (repeatable) | `AOR`, `ROR`, `LCR` |

## Commands and options

| Command | Options |
|---|---|
| `init` | |
| `check` | `--no-baseline`, `--timeout SECONDS` |
| `mutants generate` | `--target FB` |
| `mutants list` | filters, `--with-source` |
| `mutants exclude ID` | `--reason TEXT` (required) |
| `plan import FILE` | `--origin llm:<model>[:<prompt>] \| plcverif[:<job>] \| human` (default `human`) |
| `plan merge FILE FILE...` | `-o/--output FILE` (required) |
| `plan render PLAN` | plan file, or the id (prefix) of an imported plan |
| `run` | filters, `--dry-run`, `--plan PLAN`, `--timeout SECONDS` |
| `verify plcverif` | `--mutants live`, `--nusmv-timeout SECONDS` (default 60), `--emit-plan`, `--target FB` |
| `report` | filters, `--html`, `--scores current\|last-known` |

Every command (after its name) takes `--config FILE` (default `mt4plc.toml`), `--json` (stdout
carries only one JSON document: the result or `{"error": {"message", "exit_code"}}`) and
`--json-events` (stdout carries progress events as JSON lines, then a `result` or `error` line).
Example: `uv run mt4plc mutants generate --json-events`

```
{"event": "stage_started", "stage": "generate"}
{"event": "stage_finished", "stage": "generate", "ok": true, "elapsed_s": 0.24}
{"event": "result", "result": {"added": 0, "total": 29, "per_target": {"FB_Valve": 25, "FB_Pump": 12}}}
```

## Exit codes

| Code | Meaning | Examples |
|---|---|---|
| 0 | ok | also: `run` with an empty selection |
| 2 | usage or config error | bad option; invalid `mt4plc.toml`; unknown object; no session (`run mt4plc init first`); no valid check (`run mt4plc check first`); missing CODESYS setting |
| 3 | invalid baseline | the unmutated tests fail in `check` or in a run |
| 4 | tool failure | c4-cli / CODESYS / PLCverif failed or missing; PLC runtime fault in a run; the project is busy (`.mt4plc/run.lock`); an unexpected error (traceback on stderr) |
| 5 | not supported yet | `platform = "matiec"`; a project with GVLs, structs, enums or unions (CODESYS 3.5 build), or objects of unknown kind |

## Where things are written

| Where | What |
|---|---|
| stdout | results and reports (`report --html > report.html`) |
| stderr | progress and error messages |
| `.mt4plc/` next to `mt4plc.toml` | `session.json` (the history), `session.lock`, `run.lock`, `rendered/` (rendered plans), `plans/` (plans from `--emit-plan`), `work/r<NNNN>/` (logs and xUnit report of each run), `work/v<NNNN>/` (PLCverif jobs) |
| `%LOCALAPPDATA%\mt4plc\w\` | CODESYS build folders (short paths); emptied when reused, never deleted |
| `%LOCALAPPDATA%\mt4plc\codesys.lock` | the machine-wide CODESYS lock: one CODESYS job at a time |

mt4plc never writes into the project's sources (the `.fbsdev` folder); every build works on a copy.
Delete `.mt4plc/` to start over. Add `.mt4plc/` to your project's `.gitignore`.

## Known limitations (release 1)

- One mutant that faults or hangs the PLC fails the whole run; exclude it (no bisection, no
  batches).
- Helper mutants reach only direct calls from the FB under test.
- No GVLs or DUTs other than aliases in the CODESYS 3.5 build; no ACTIONs; no `VAR_IN_OUT` in the
  FB under test.
- PLCverif skips METHOD and PROPERTY mutants and cannot resolve standard functions such as `LIMIT`.

Open items and planned work are tracked as [GitHub issues](https://github.com/ftsrg/mt4plc/issues).
Comments in the code that refer to `TODO.md` or `docs/phase-reports/` point to the
[`development-history`](https://github.com/ftsrg/mt4plc/tree/development-history) branch.

## Development

Rules for contributors and agents: [`AGENTS.md`](AGENTS.md). Setup:

nox and pre-commit are not project dependencies; install them as uv tools:

```powershell
uv sync
uv tool install nox
uv tool install pre-commit
pre-commit install    # hooks: detect-secrets, .env guard, ruff, mypy, pragma check, unit tests
```

| Command | Does |
|---|---|
| `nox -s tests` | all non-integration tests with branch coverage (at least 90 % overall, 95 % per pure package), import-linter, the pragma check |
| `nox -s mutate -- <package> ...` | mutmut 3 in WSL (`Ubuntu-24.04`) on a clone of the committed HEAD; at least 85 % per package; no package: all |
| `nox -s gates` | `tests`, a full mutation run, the ANTLR sync check; must pass before a phase is done |
| `uv run pytest -m codesys` / `-m plcverif` | integration tests against the real tools |

The packages of `nox -s mutate` are `config`, `model`, `analysis`, `mutation`, `plans`, `app`,
`report`, `plcverif`, `core` (the top-level modules) and `platforms`.

- **The CODESYS lock.** One CODESYS job runs at a time on a machine. mt4plc takes the
  machine-wide lock itself. During development, wrap every command that starts CODESYS, c4-cli or
  the virtual PLC (including `pytest -m codesys`) in
  `python tools/codesys_lock.py run --label '<what>' -- <command>`;
  `python tools/codesys_lock.py status` shows the holder.
- Never build inside `tests/fixtures/`; copy to `build/` first. `tests/test_fixtures_clean.py`
  fails on build leftovers.
- mutmut needs WSL with Ubuntu 24.04, Python 3.12 and uv; `nox -s mutate` starts it from Windows.
- Never commit `.env`, credentials or personal paths.

## Licence

mt4plc is licensed under the [Apache License 2.0](LICENSE). Copyright 2026 Contributors to the
mt4plc project. [`NOTICE`](NOTICE) lists the contributors and the third-party material: the ST
grammar is adapted from [jc211/Siemens-SCL-Antlr-Grammar](https://github.com/jc211/Siemens-SCL-Antlr-Grammar),
and the reference fixtures contain third-party PLC code under its own licence
([`tests/fixtures/reference/NOTICE.md`](tests/fixtures/reference/NOTICE.md)).

CODESYS is a trademark of CODESYS GmbH; mt4plc is not affiliated with it and ships no CODESYS
software, libraries or device descriptions.

## Citing mt4plc

If you use mt4plc in your research, please cite it. GitHub's "Cite this repository" button reads
[`CITATION.cff`](CITATION.cff); in BibTeX:

```bibtex
@software{mt4plc,
  author  = {Serban, Andrada A.},
  title   = {mt4plc: Mutation Testing for {PLC} Programs},
  year    = {2026},
  url     = {https://github.com/ftsrg/mt4plc},
  license = {Apache-2.0}
}
```

A paper about mt4plc will be added here once it is published.

## Acknowledgements

This work was supervised by Zoltán Micskei (Budapest University of Technology and Economics).

This research was supported by the University Research Scholarship Programme (EKÖP26-2-BME),
funded by the Ministry of Culture and Innovation and the National Research, Development and
Innovation Fund of Hungary.

mt4plc was developed with the help of AI coding agents (Claude Code), under the author's
direction and review. The full development history, with the agent setup, the specification and
the phase reports, is on the
[`development-history`](https://github.com/ftsrg/mt4plc/tree/development-history) branch.

## Contact

Andrada A. Serban, <serban.andrada@edu.bme.hu>. Bugs and feature requests:
[GitHub issues](https://github.com/ftsrg/mt4plc/issues).
