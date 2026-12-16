# mt4plc architecture

How mt4plc is built, as of release 1. The spec is [`mt4plc_refactor_plan.md`](../mt4plc_refactor_plan.md)
(the plan); the decisions behind the design are the [ADRs](adr/README.md); the behaviour of each
copied module is in its contract in [`docs/contracts/`](contracts/). This page links to those
instead of repeating them.

## 1. Packages

All code is under `src/mt4plc/`.

| Package | Holds | Pure? |
|---|---|---|
| `model/` | `SourceRef`, `PouSource`, `PouInterface`, `Mutant`, `MutantStatus`, the session records and their JSON form (`session.py`), status derivation (`status.py`) | yes |
| `analysis/` | the ST grammar (`grammar/st.g4`), the committed ANTLR parser (`generated/`), the candidate finder | yes |
| `mutation/` | operator tables, the engine (`generate`), deterministic ids, `apply` / `undo` | yes |
| `plans/` | `TestPlan`, the Koziolek CSV reader/writer, value normalization, `merge`, origins, `Manifest` | yes |
| `config/` | `mt4plc.toml` schema, loading and validation, platform dispatch (incl. the `PLANNED` rejection), the `.env` reader and `redact` | yes, except reading files |
| `platforms/base.py` | the extension point: `Platform`, `Project`, `TestRenderer`, `Runner`, `RunPlan`, `PreparedRun`, `RunResult`, `PLATFORMS`, `PLANNED` | yes |
| `platforms/codesys/` | the release 1 platform: project reader, CoUnit renderer, runner, the copied tool-facing modules | no |
| `plcverif/` | the PLCverif comparison harness, STEP 7 adaptation, CLI wrapper, report reader, outcome classifier, counterexample plans | mostly (the CLI call is not) |
| `report/` | the typed report model and its renderers (console text, JSON, HTML) | yes |
| `app/` | the use cases (`init`, `check`, `mutants`, `plan`, `run`, `verify`, `report`), the workspace (`.mt4plc/`), events, the run lock, selection | no |
| `cli/` | argument parsing and printing only | no |
| top level | `errors.py` (errors and exit codes), `textfile.py` (encoding, long paths), `sysinfo.py` (OS calls) | |

The test-only `fake` platform is `tests/platforms/fake.py`; it is never registered.

## 2. Dependency rules

Enforced by import-linter (`[tool.importlinter]` in [`pyproject.toml`](../pyproject.toml); run by
`nox -s tests` as `lint-imports`):

| Contract | Rule |
|---|---|
| Nothing outside `platforms/codesys/` imports from it | `analysis`, `app`, `cli`, `config`, `errors`, `model`, `mutation`, `plans`, `plcverif`, `report`, `sysinfo` and `platforms.base` may not import `mt4plc.platforms.codesys`. The registry names it as the string `"mt4plc.platforms.codesys:CODESYS"` and imports it on first use. |
| `app/` does not import `cli/` | all behaviour is in `app/`; `cli/` is one front end of it (plan §3.8). |
| `model/` is the pure bottom layer | `model` imports no other mt4plc package. |

The imports as built (runtime and type-only) form these layers; only the three rules above are
enforced:

```
cli ──► app ──► report, plcverif, platforms.base, config, plans, mutation, analysis, model
                       │
platforms/codesys ─────┴──► platforms.base, config, plans, model     (nobody imports codesys)
mutation ──► analysis ──► model          plans: no mt4plc imports     model: none
```

## 3. Data flow: from config to report

```
mt4plc.toml ─► config.load_config ─► Config (platform, targets, mutation, [codesys] settings)
                                         │
                   platform.open_project ▼
                                      Project ──────────────────────────────┐
                                         │                                   │
 init    validate objects (rules 2, 3, 6) ─► .mt4plc/session.json (empty)    │
 check   Runner.check(all suites) ─► CheckRecord (source hash, inventory) ──►│ session.checks
 mutants generate   Project.read ─► analysis.find_candidates ─► mutation.generate ─► session.mutants
 run     Selection ─► RunPlan ─► Runner.prepare (gate, compile_error) ─► Runner.execute
                    ─► RunResult ─► split per target ─► session.runs
 verify  plcverif source set per (mutant, target) ─► PLCverif + NuSMV ─► outcome ─► session.analyses
                    └─► counterexamples ─► TestPlan (--emit-plan: .mt4plc/plans/*.csv)
 report  session + current hashes ─► model.status.derive ─► report.build_report ─► text | JSON | HTML
```

- Every use case opens a `Workspace` (`app/workspace.py`): config, platform, project, session and
  the `.mt4plc/` folder. It never writes into the user's sources; builds use working copies.
- Every command that changes the session does one read-change-write under `.mt4plc/session.lock`.
  `check`, `run` and `verify` also hold `.mt4plc/run.lock` while they work.
- Plans (optional) enter through `plan import`, a target's `plan = ...`, `run --plan` or
  `verify --emit-plan`; `Workspace.render` renders them with the platform's renderer into
  `.mt4plc/rendered/<plan hex>/` ([ADR 0015](adr/0015-test-plans-are-optional.md)).

### `.mt4plc/` (next to the config file; git-ignored)

| Path | What |
|---|---|
| `session.json` | the session |
| `session.lock` | held during one read-change-write of the session |
| `run.lock` | held by `check`, `run`, `verify` (pid, command, start time, host) |
| `rendered/<plan hex>/manifest.json`, `files/...` | rendered plans |
| `plans/<fb>_plcverif_<short id>.csv` | plans written by `verify plcverif --emit-plan` |
| `work/r<NNNN>/` | logs and xUnit report of run `rNNNN` |
| `work/v<NNNN>/` | PLCverif analysis `vNNNN`: one folder per mutant, `summary.json` |

The codesys platform builds in short folders under `%LOCALAPPDATA%\mt4plc\w\`
([ADR 0013](adr/0013-codesys-execution-environment.md)).

## 4. The session

`.mt4plc/session.json`, schema `mt4plc.session/2` (`model/session.py`). Append-only:

| Key | Holds |
|---|---|
| `platform`, `config_hash` | the platform, and the hash of the config at the last save |
| `checks` | one record per `check`: source hash, config hash, plan ids, `ok`, `baseline_ok`, inventory, versions, timings, messages |
| `plans` | imported and rendered plans: id, path, target, origin, renderer and manifest path |
| `mutants` | every generated mutant: id, POU, ref (file, child), line, col, operator, original, replacement, `file_hash`, optional exclusion |
| `runs` | one record per run: selection, targets and their test FBs, plans, `override`, source / POU / test-FB hashes, baseline per test FB, timings, results per mutant with `by_target` |
| `analyses` | one record per `verify`: tool, NuSMV timeout, results per mutant with target, outcome and `sources_hash` |
| `plan_checks` | checks of plans used by `run --plan` |

- **Status is derived**, never stored (`model/status.py`): per target, the latest run that
  evaluated the mutant with that target's tests, overridden by an `equivalent` analysis against
  that target; the targets are then combined (dead if any is dead, else live if any is live,
  ...); an exclusion overrides that, and `obsolete` overrides the exclusion
  ([ADR 0006](adr/0006-append-only-session.md), [ADR 0007](adr/0007-targets-selection-and-scoped-verdicts.md)).
- **Staleness**: a run verdict is stale when the mutated POU, the target FB or the evaluating test
  FB has another hash now. An `equivalent` verdict records one `sources_hash` over its PLCverif
  job's sources; `app/jobs.py` builds the job again from the current sources and compares
  ([ADR 0008](adr/0008-staleness-by-recorded-hashes.md)).
- **Migration**: a `mt4plc.session/1` file is read, migrated (run results split per target by the
  test FB that qualifies each killing test; analyses get no target and no hash, so they are stale),
  and written as `/2` at the next save.
- **Statuses**: `never-run`, `live`, `dead`, `compile_error`, `equivalent`, `excluded`,
  `obsolete`; `stale` is a flag on top. Scores are `dead / (dead + live)`.

## 5. Mutants and ids

- Candidates: the operator tokens of the ANTLR parse trees of each body span a platform returns
  from `Project.read` (`analysis/candidates.py`, [ADR 0004](adr/0004-candidates-from-the-antlr-parse-tree.md)).
- Operators: AOR, ROR, LCR, the old tool's sets (`mutation/operators.py`). `skip_division_mod`
  drops replacements by `/` and `MOD`.
- Ids: `m_` + 8 hex digits of the SHA-256 of `(pou, file, child, line, col, operator, original,
  replacement)` (`mutation/ids.py`, [ADR 0005](adr/0005-deterministic-mutant-ids.md)).
  Regenerating gives the same ids; a collision is refused.
- `apply` changes exactly one token at the recorded position; `undo` gives the text back.

## 6. The platform extension point

`platforms/base.py` ([ADR 0002](adr/0002-platforms-extension-point.md)):

| Member | Contract |
|---|---|
| `Platform.name`, `settings` | the name used in `[project] platform`, and the frozen dataclass of its `[<name>]` section (fields of type `str`, `int`, `float`, `bool`) |
| `Platform.open_project(path, settings)` | a `Project` for the `[project] path` |
| `Project.resolve(name)` | exactly-one, case-insensitive lookup; `UnknownName` / `AmbiguousName` |
| `Project.read(ref)` | text and body spans, absolute 1-based positions |
| `Project.children(ref)` | the separate parts of a POU (METHODs, PROPERTYs); mutated with it |
| `Project.interface(ref)` | kind, inputs, outputs, in-outs, `extends`, locals |
| `Project.declarations()` | texts of data types and global variables (for PLCverif) |
| `Project.working_copy(dest)` | a copy; the user's sources are never written |
| `Project.source_hash()` | one hash of the whole project |
| `TestRenderer.render(plan, target, project)` | `RenderedTests`: files plus a `Manifest` mapping each plan case to tests |
| `Runner.check(suites, project, *, baseline, timeout_s)` | compile and run every suite's unmutated tests once; a `CheckRecord` |
| `Runner.prepare(run)` | build the run; mutants that do not compile are reported in `compile_errors`; refuses without a valid check (`require_check`) |
| `Runner.execute(prepared)` | baseline per test FB, a `MutantResult` per mutant with its killing tests |
| `Platform.validate_target` | the platform's own config rule (default: none) |
| `Platform.refuse_unsupported` | refuse a project the platform reads but cannot verify yet (default: none) |

The contract tests in `tests/contract/test_platform_contract.py` check name resolution, the
position round-trip through `apply` and the working copy, declarations, the plan-case-to-test
mapping, one check covering every target, and `prepare` refusing without a check. How to add a
platform: [`adding-a-platform.md`](adding-a-platform.md).

## 7. The `codesys` platform

| Module | Role | Copied? (contract) |
|---|---|---|
| `__init__.py` | `CODESYS = Platform(...)`, `CodesysSettings(gateway, device)` | new |
| `project.py`, `source.py` | the `Project` for a `.fbsdev` folder: object allow-list, POUs, children, interfaces, source hash ([ADR 0012](adr/0012-codesys-project-objects-allow-list.md)) | new |
| `renderer.py` | plan to CoUnit suite `TS_<fb>_<short id>` | new, on `counit.py` |
| `counit.py` | CoUnit text of grouped test data | copied ([counit.md](contracts/counit.md)) |
| `runner.py` | `check`, `prepare`, `execute`: the glue, decisions only | new |
| `backend.py`, `tools.py` | the real tool steps; tool paths and login from `.env` | new (`backend.py` not mutated) |
| `lock.py` | the machine-wide CODESYS lock | new |
| `outcomes.py` | xUnit report to per-test verdicts; c4-cli diagnostics to mutants | new |
| `layout.py` | reads the project as the copied modules need it | copied ([codesys-layout.md](contracts/codesys-layout.md)) |
| `conversion.py` | splits CODESYS 4 sources for the 3.5 Script Engine | copied ([codesys-conversion.md](contracts/codesys-conversion.md)) |
| `materializer.py` | creates and builds the 3.5 project in one Script Engine pass | copied ([codesys-materializer.md](contracts/codesys-materializer.md)) |
| `scriptengine.py`, `templates/` | writes and runs Script Engine jobs | copied ([codesys-scriptengine.md](contracts/codesys-scriptengine.md)) |
| `c4cli.py` | runs c4-cli | copied ([codesys-c4cli.md](contracts/codesys-c4cli.md)) |
| `harness.py` | the CoUnit harness and `MUT_RUNNER` | copied ([codesys-harness.md](contracts/codesys-harness.md)) |
| `results.py` | parses the xUnit report | copied ([codesys-results.md](contracts/codesys-results.md)) |
| `plcservice.py` | restarts the virtual PLC | copied ([codesys-plcservice.md](contracts/codesys-plcservice.md)) |

**`check`**: copy the project to a work folder, restore libraries, compile with c4-cli
(*compile*); materialize and build it in CODESYS 3.5, take the object inventory (*build*); then,
unless `--no-baseline`, generate one harness with every target's baseline suite, gate and build it
(*harness*), restart the virtual PLC (*restart*) and run it (*baseline*). Compile and build are
reused within a process for the same source hash.

**`run`**: copy, add the harness of every selected target with its mutants, run the c4-cli gate;
mutants it names become `compile_error` and the harness is generated again without them, until it
compiles (*prepare*). Materialize and build, restart the PLC, run `MUT_RUNNER` for `--timeout`
seconds, upload and parse the xUnit report (*execute*).

**The CoUnit harness** ([ADR 0011](adr/0011-counit-harness-and-mut-runner.md)): per target an
interface of the FB under test, a wrapper of the real FB, one copy `<FB>_Mut_<id>` per mutant,
helper copies `<helper>_HMut_<id>`, and a shadow suite that calls the FB through the interface.
One `MUT_RUNNER` program runs the baseline suite of every target (`fbTestSuiteReal_T<k>`) and one
suite per (mutant, evaluating target) (`fbTestSuiteMutant_<id>_T<k>`). A mutant is dead when a
test of a suite that evaluates it fails; the killing tests are named `<TestFB>.<test>`.

## 8. The PLCverif path

[ADR 0017](adr/0017-plcverif-equivalence-path.md). `app/verify.py` selects the mutants that are
live (or a stale `equivalent`) in scope and picks one owner target for each. `app/jobs.py` and
`plcverif/sources.py` build the job's source set through the `Project` protocol: the target FB, a
renamed mutant copy (and copies of every POU on the call path to a mutated helper), the POUs it
reaches, and the declarations it uses. `plcverif/step7.py` adapts the texts for PLCverif's STEP 7
parser. `plcverif/harness.py` (copied) writes the comparison FB, `plcverif/cli.py` (copied) runs
`plcverif-clic` with NuSMV, `plcverif/results.py` (copied) reads the verdict and the
counterexample, and `plcverif/outcomes.py` (copied from the campaign) classifies the result.
Counterexamples of a target become one `TestPlan` (`plcverif/analyse.py`). Contracts:
[plcverif.harness.md](contracts/plcverif.harness.md), [plcverif.cli.md](contracts/plcverif.cli.md),
[plcverif.results.md](contracts/plcverif.results.md), [plcverif.outcomes.md](contracts/plcverif.outcomes.md).

The PLCverif path is platform-neutral: it uses only the `Project` protocol, the mutation engine
and plans.

## 9. Reports

`app/reporting.py` builds a typed `Report` (`report/model.py`) from the session, the derived
verdicts and the current sources. It holds the project and per-target scores, the score of every
test FB and plan that evaluated a target, line scores (also per operator), the kill matrix, the
runs the verdicts come from with their age, PLCverif outcomes, and every mutant with its original
and mutated line. Renderers:

| Output | Renderer | Command |
|---|---|---|
| console text | `report/render.py` `report_to_text` | `mt4plc report` |
| JSON, schema `mt4plc.report/1` ([schema](schemas/report-1.schema.json)) | `report/render.py` `report_to_json` | `mt4plc report --json` |
| one self-contained ASCII HTML page | `report/html.py` `report_to_html` | `mt4plc report --html > report.html` |

`--scores current` (default) leaves stale verdicts out of the score; `--scores last-known` scores
them.

## 10. Errors and exit codes

`errors.py`: every error that ends a command is an `Mt4plcError` with an exit code. The CLI prints
`mt4plc: error: <message>` on stderr (and `{"error": {"message", "exit_code"}}` under `--json`).

| Exit | Error class | Meaning |
|---|---|---|
| 0 | | ok |
| 2 | `UsageError`, `ConfigError`, `CheckRequired`; argparse errors | usage or config error; a required earlier step is missing |
| 3 | `BaselineFailed` | the unmutated tests failed |
| 4 | `ToolFailure`; any unexpected exception | an external tool failed or is missing; a busy run lock; a bug (traceback on stderr) |
| 5 | `PlatformNotSupported` | `platform = "matiec"`; a project with objects the platform does not support |

## 11. Seams for a later web UI (plan §3.8)

[ADR 0018](adr/0018-seams-for-a-web-ui.md). Release 1 keeps four seams:

1. **Use cases in `app/`.** Each takes the config path and `Services` (`platforms`, `on_event`,
   `now`, `pid`, `host`, `is_alive`) and returns an object with `to_json()`; the CLI only parses
   and prints. `app/__init__.py` lists the public use cases.
2. **Events.** `app/events.py`: `stage_started`, `stage_finished` (with `ok`, `elapsed_s`),
   `mutant_result`, `log`. `--json-events` streams them as JSON lines.
3. **Run lock.** `.mt4plc/run.lock` (`app/runlock.py`): one long command per project; a stale lock
   of a dead process on the same host is replaced.
4. **Report model and schema.** A UI can consume exactly what `report --json` prints.

## 12. Tests and gates

| Layer | Where |
|---|---|
| unit, property-based (Hypothesis), snapshot (syrupy) | `tests/unit/` |
| contract tests for every platform | `tests/contract/` |
| end to end on the `fake` platform, with and without a plan | `tests/e2e/` |
| integration with the real tools | markers `codesys`, `plcverif` (not run by default) |
| fixtures: reference projects R1-R6, SampleObjects, recorded tool outputs | `tests/fixtures/` |

Gates (`noxfile.py`): `nox -s tests` (tests, branch coverage at least 90 % overall and 95 % per pure
package, import-linter, the pragma check), `nox -s mutate` (mutmut in WSL, at least 85 % per
package; [ADR 0019](adr/0019-mutmut-in-wsl.md)), `nox -s gates` (both, plus the ANTLR sync check).
Tests of copied modules are written from the contracts by a clean-room tester (plan §6.0).
