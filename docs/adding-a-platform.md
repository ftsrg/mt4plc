# Adding a platform (the release 2 checklist)

How to add a platform to mt4plc, written for `matiec`, the first case (plan §5, release 2, row 8).
The extension point is described in [`architecture.md`](architecture.md) §6 and
[ADR 0002](adr/0002-platforms-extension-point.md).

**Done when** (plan §5, row 8): the platform passes `tests/contract/`; OSCAT GEN_BIT (R2) runs end
to end locally; and there is **no change outside `platforms/matiec/`, the registry and the docs**.
The last rule keeps the extension point honest. If the work seems to need a change in the core
(`config/`, `model/`, `app/`, `plans/`, ...), stop and add a `TODO.md` item instead
(see "Known gaps" below: two such changes are already visible).

## 0. Before writing code

- [ ] The open `TODO.md` item **"Release 2 (MatIEC)"** is answered by the author: config and
      validation rules for user-written test FBs (one or several, naming, how they are invoked);
      the MatIEC version and its build on WSL; the harness design (one build per mutant?); gcov in
      or out.
- [ ] The answers that shape the architecture become ADRs in [`docs/adr/`](adr/README.md).
- [ ] Read plan §1 (goal 1, the vocabulary box), §2.2 (the Koziolek pipeline), §3.2, §3.4, and
      the campaign's `matiec_verifier.py` at the pin in [`reference-pins.md`](reference-pins.md).
      Copy-first (plan §9.0) applies to its parser quirks, Koziolek runner, C runtime and gcov
      handling if the author lists them; each copied module gets a contract in
      [`docs/contracts/`](contracts/), and its tests come from a clean-room tester.

## 1. The package `src/mt4plc/platforms/matiec/`

Implement against [`src/mt4plc/platforms/base.py`](../src/mt4plc/platforms/base.py). Use the
`codesys` package and the test-only `fake` platform (`tests/platforms/fake.py`, several POUs per
file) as examples.

| What | Requirement |
|---|---|
| `__init__.py` | `MATIEC = Platform(name="matiec", settings=MatiecSettings, open_project=..., renderer=..., runner=..., validate_target=..., refuse_unsupported=...)`. The last two are optional (defaults: no extra rule, refuse nothing). |
| `MatiecSettings(PlatformSettings)` | a frozen dataclass: the fields of the `[matiec]` section, each `str`, `int`, `float` or `bool`. No tool paths and no credentials: those go into `.env` (plan §3.1). |
| `Project` | over plain `.st` files (OSCAT style), **several POUs per file**. `resolve`: exactly one POU, case-insensitive, `UnknownName` / `AmbiguousName`. `read`: the text of the file and the POU's body spans, absolute 1-based lines and columns in that file. `children`: `()` unless the format has separate parts. `interface`: kind, inputs, outputs, in-outs, locals. `declarations`: the `TYPE ... END_TYPE` (and global variable) texts that are not POUs. `working_copy`: a copy; never write the user's files. `source_hash`: one hash over everything that is compiled. |
| `TestRenderer` | a plan becomes **one test FB per plan case** (`FB_TEST_n`, Koziolek style). The runner program and `CONFIGURATION` are harness, not tests. Return `RenderedTests(files, manifest)`; the manifest maps every plan case to at least one test, names the renderer and its version (e.g. `matiec/koziolek@1`) and writes the rendering's semantics (cycle mapping, REAL comparison, elapsed time). |
| `Runner.check(suites, project, *, baseline, timeout_s)` | compile the unmodified project and, with `baseline`, run every suite's tests once. Return a `CheckRecord` with `ok`, `baseline_ok` (`None` without a baseline), inventory, versions, timings, messages. The use case adds the source hash, config hash and plan ids. |
| `Runner.prepare(run)` | call `require_check(run)` first. Build the run; a mutant that does not compile goes into `PreparedRun.compile_errors` (id to diagnostic), not into an exception. |
| `Runner.execute(prepared)` | `RunResult(baseline, results, timings_s)`: `baseline` maps each test FB to passed or not; `results` maps each mutant id (compile errors excluded) to `MutantResult(status, evaluated_by, killing_tests)`. Killing tests are qualified `<test FB>.<test>`; `run` splits results per target by that prefix. Honour `RunPlan.timeout_s` and `RunPlan.evaluators` (mutant id to the test FBs that evaluate it). |
| Errors | raise `ToolFailure` (exit 4) when a tool is missing or fails, `ConfigError` (exit 2) for a bad setting, `PlatformNotSupported` (exit 5) for a project the platform cannot handle yet. Never print; report progress through the use case's events if needed. |
| Tools | MatIEC (`iec2c`), gcc and the runtime run in a Linux or WSL toolchain (plan §5). Keep the subprocess calls in one thin wrapper module, like `codesys/backend.py`, so the decisions can be tested with a fake backend. |

Not needed on `matiec`: the virtual PLC, the CODESYS lock, the CoUnit harness. Mutants run as
ordinary native processes (plan §3.3b).

## 2. The registry

In `src/mt4plc/platforms/base.py`, one line each:

- [ ] add `"matiec": "mt4plc.platforms.matiec:MATIEC"` to the `PlatformRegistry` of `PLATFORMS`;
- [ ] remove `"matiec"` from `PLANNED`.

`config/load.py` then accepts `platform = "matiec"` and a `[matiec]` section, and refuses
`[codesys]` in a matiec project, with no change.

## 3. Import rule

- [ ] Add an import-linter contract "Nothing outside platforms/matiec/ imports from it" to
      `pyproject.toml`, like the codesys one; `mt4plc.platforms.codesys` and
      `mt4plc.platforms.matiec` must not import each other either.

## 4. Tests

- [ ] **Contract tests** (`tests/contract/test_platform_contract.py`). The platforms are listed
      explicitly there, not taken from `PLATFORMS`: add a `matiec` parameter to the `config` and
      `declared` fixtures and to `WITH_TOOLS` (with a marker for the real toolchain). The `config`
      fixture needs a matiec project with **two targets** (`test_one_check_covers_every_target`
      checks two suites) and no data types; `declared` needs one with a data type.
- [ ] **A fixture**: R2 (`HUMAN_GEN_BIT`, OSCAT) as plain `.st` files with an `mt4plc.toml`, and
      its `expected.toml` (25 mutants with `skip_division_mod = true`, 29 without; plan §5.0).
- [ ] **The release 1 rejection tests** go: `tests/unit/config/test_load.py` (the two
      `test_matiec_is_rejected_...` tests), `tests/unit/cli/test_cli.py`
      (`test_matiec_exits_5...`, `test_matiec_with_json`), `tests/unit/platforms/test_base.py`
      (`test_matiec_is_planned_with_the_plan_message`; `test_release_1_registry` lists only
      `codesys`), `tests/e2e/test_pipeline.py`
      (`test_python_m_mt4plc_matiec_exits_5`). Keep the `PLANNED` mechanism tested with a test-only
      entry.
- [ ] **Unit tests** for every new module under `tests/unit/platforms/matiec/`, with expected
      values from the contract, recorded tool outputs or hand calculation (plan §6.0). Recorded
      `iec2c`, gcc and runtime outputs go to a fixture folder, scrubbed of personal paths.
- [ ] **An end-to-end test** on R2: `init → check → mutants generate → run → report`, without a
      plan, and once with R2's CSV plan.
- [ ] **Integration tests** against the real toolchain carry a new marker, registered in
      `pyproject.toml` (`[tool.pytest.ini_options] markers`) and excluded from the default run.

## 5. Gates

- [ ] `nox -s tests` passes: coverage stays at least 90 % overall.
- [ ] `nox -s mutate -- platforms` passes at least 85 %. The `platforms` entry already covers
      `platforms/matiec/`. The subprocess wrapper may go into `[tool.mutmut] do_not_mutate` (plan
      §6.3); that is a gate change for the author to approve.
- [ ] No pragma, exclusion row, snapshot or threshold is loosened ([`AGENTS.md`](../AGENTS.md)).

## 6. Docs

- [ ] [`README.md`](../README.md): prerequisites for matiec, a config example, the walkthrough on R2.
- [ ] [`architecture.md`](architecture.md): the packages table, the platform section.
- [ ] [`.env.example`](../.env.example): the new tool path keys.
- [ ] ADRs for the matiec decisions (harness, test FB rules).
- [ ] A phase report in `docs/phase-reports/` that lists every file changed outside
      `platforms/matiec/`, with the reason.

## Known gaps (checked against release 1)

Two things the plan expects of release 2 do not fit the release 1 core as built. Both are in
`TODO.md` ("Phase 7"):

1. **One test FB per target.** `Target.test` is one string, and `TestRef.test_fb` and
   `Manifest.test_fb` name one test FB. The plan's matiec config (`test = ["FB_TEST_1",
   "FB_TEST_2"]`) and its renderer (one test FB per plan case) need several.
2. **Changes outside `platforms/matiec/`.** The contract tests list their platforms explicitly,
   the rejection tests above must go, and `pyproject.toml` needs an import-linter contract and a
   marker. "No change outside `platforms/matiec/`, the registry and the docs" has to be read as
   "no change to production code outside them", or those test and config files counted as allowed.
