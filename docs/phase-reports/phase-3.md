# Phase 3: plans and the CoUnit renderer

Branch `phase-3-plans` (from `main` at `b962654`). Model: Claude Sonnet 5.5. `nox -s gates` and
`nox -s mutate` were **not** run (the orchestrator runs the mutation gate); `nox -s tests` passes.

## What was built

| Area | Where |
|---|---|
| Plan value quirks: quoted values, `n(x)` repetition in arrays, arrays, scientific notation without a decimal point | `src/mt4plc/plans/values.py` (new) |
| Plan reader/writer (headerless Koziolek CSV; the fifth and later fields are the value; BOM; `line N:` errors) | `src/mt4plc/plans/plan.py`, `plans/errors.py` |
| `plan merge`: by test case, origin = ids of the merged plans, plan id = hash of the normalized rows | `plans/plan.py` `merge`, `parse_origin`, `origin_text` |
| `plan import / merge / render` use cases and CLI (`merge FILE FILE...` takes two or more) | `app/plans.py`, `cli/main.py` |
| The `codesys` renderer: suite `TS_<fb>_<short id>`, one `Test<N>` method per plan case, manifest | `platforms/codesys/renderer.py` (glue, new), `platforms/codesys/counit.py` (copied) |
| `CODESYS.renderer` wired in | `platforms/codesys/__init__.py` (one import, stub class removed) |
| Contract for the copied module | `docs/contracts/counit.md` |
| R1 render-and-build helper | `tools/smoke/build_rendered.py` |

Plan format and `TestPlan` API are documented in the module docstring of `plans/plan.py` (phase 5
builds plans from counterexamples with it). Values are normalized when a `PlanRow` is built, so the
plan id does not depend on spelling (`1e+38` and `1.0E+38`, `[3(0)]` and `[0,0,0]`, `"TRUE"` and `TRUE`).

### Output of a rendered plan

```
<app>/TS_<fb>_<short id>.fb.st               FUNCTION_BLOCK ... EXTENDS CoUnit.FB_TestSuite, VAR_INPUT sut : <fb>
<app>/TS_<fb>_<short id>.fb.st^/TestN.meth.st  one per plan case
```

`<app>` is the project's application folder (`Application.iecapp^`). The files are keyed relative
to the project root, as `RenderedTests.files` says. The use case stores them under
`.mt4plc/rendered/<plan hex>/files/` with `manifest.json` (schema `mt4plc.manifest/1`: plan id,
renderer `codesys/counit@1`, test FB, semantics, `testN` -> `["TS_..._<id>.TestN"]`, files). Files are
LF only (see "Open questions").

**The rendered suites equal the campaign's recorded ones.** For each of R1–R5 the methods rendered
from the fixture plan are byte-identical (CRLF aside) to the campaign's `<FB>_Tests` methods in the
fixture project, and the suite FB is identical apart from its name
(`tests/unit/platforms/codesys/test_renderer.py::test_the_rendered_suite_equals_the_campaigns_recorded_one`).

## Copied files (plan §9.0) and every change

| New file | Copied from (pin `1549d9883f1b672dcda50ec08de90fb1a4de16c1`) | Contract |
|---|---|---|
| `src/mt4plc/platforms/codesys/counit.py` | campaign `src/codesys/c4_builder.py`: `sanitize_iec_identifier`, `sanitize_test_method_name`, `infer_type`, `format_iec_literal`, `generate_test_method_st`, and the suite FB text from `generate_v4_test_project` | `docs/contracts/counit.md` |

No credentials or personal paths were copied (the campaign class's default
`<USERPROFILE>\c4-ws` is in `__init__`, which was not copied).

Changes, all in `counit.py`:

| Change | Reason | In §9.0's list? |
|---|---|---|
| Static methods became module functions; type annotations (`dict[str, ...]`, `type` aliases); ruff formatting (line wrapping, one nested `if` merged with `and`, `hashlib` imported at the top) | imports and names; mypy strict; ruff `SIM102` | yes (names/imports) |
| The suite FB text was extracted from `generate_v4_test_project` into `suite_fb_st(...)`; the string and the `fb_vars` loop are unchanged | the original is one long method that also writes files and copies templates; only the text belongs to rendering | yes (adapter) |
| `extract_pou_interfaces` (regex over the FB text) is **not** copied; `renderer.py` builds `var_types` / `in_out_vars` from `Project.interface()` | adapter to the `Project` protocol | yes |
| `parse_csv_multistate` is **not** copied; `renderer.py` groups the rows of a `TestPlan` into the same `{test: {state: {'i'/'o': [(var, value)]}}}` | adapter to the new plan types; the quirks it handled are in `plans/` | yes |
| **`for missing_var in in_out_vars - provided_in_out` became `sorted(...)`** (two places) | the original iterates a `set` of strings: the rendered text (and so the rendered-tests hash, which feeds staleness) changed from run to run with the hash seed. No recorded fixture has an in-out variable, so the output of all R1–R5 suites is unchanged | **no: a behaviour fix beyond §9.0, for review** |
| Method names: the campaign used `test_name[0].upper() + test_name[1:]` (R1–R5) or `m_<md5>` (when it appended tests). `renderer.method_names` uses `Test<N>` as the first, falls back to the campaign's `sanitize_test_method_name` for long or clashing names, and prefixes `Test_` to names that do not start with `test` | method names must be valid, distinct IEC identifiers whatever an LLM calls its cases (`login`, `a-b`, `Test1`/`TEST1`) | glue, new code; recorded in `TODO.md` as provisional |

Not taken from `c4_builder.py`, because it is not CoUnit rendering: the project/template/library
handling (`generate_v4_test_project`'s file work, `ensure_libraries_json`, `update_plc_prg`,
`register_in_workspace`, `resolve_libraries`, `restore_libraries`, `compile_bootapp`,
`clone_with_extra_tests`, `append_test_methods`, `augment_v4_test_project`) and the SUT text
adaptation (`adapt_st_for_codesys`: `DIV(a, b)` and positional timer calls, `split_st_declarations`,
`INCLUDE_SYMBOLS`). Those belong to the runner/materializer/harness (phase 4); `adapt_st_for_codesys`
is the code that rewrote R5's `DIV(a, b)` into `((a) / (b))` (fixtures `SOURCE.md`).

The copied module has **no tests of its own from me**: the clean-room-tester writes them from
`docs/contracts/counit.md`. The tests I wrote for the glue (`renderer.py`) do exercise `counit.py`
through R1–R5 and hand-derived in-out/array cases.

## Interfaces changed (for the orchestrator and phases 4–6)

- `platforms/base.py` is **unchanged** (no protocol change). `Platform`, `TestRenderer`, `RenderedTests`
  are used as phase 1 defined them.
- `platforms/codesys/__init__.py`: `CounitRenderer` now comes from `renderer.py` (the phase 1 stub
  class and its two type-only imports are gone; the module docstring's first paragraph changed).
  **Phase 4 will touch the same file** (`CodesysRunner`): the merge conflict, if any, is in the
  import block and the docstring.
- `plans.merge(first, second, *more)`: n-ary; merges by test case; the result's origin is
  `{"source": "merge", "plans": "<id>,<id>"}` (was: whole-row dedup, origin `human`).
- `app.plan_merge(paths: Sequence[Path], output)` (was `first, second, output`); CLI
  `plan merge FILE FILE... -o OUT`; its text output has a second line
  `import it with --origin merge:<ids>`, its JSON has `cases` and `origin`.
- `plans.parse_origin` accepts `merge:<sha256:..>,<sha256:..>`; new `plans.origin_text` (inverse).
- `PlanRow` validates and normalizes in its constructor (strip, direction `i`/`o`, `fb.var` with both
  parts non-empty, non-empty case and value, normalized value). `read_csv` takes five or more fields
  (the value is the rest, joined with commas) and no longer rejects six.
- New exports of `mt4plc.plans`: `normalize_value`, `array_elements`, `origin_text`.
- `tests/contract/test_platform_contract.py`: the `RENDERER_NOT_YET` xfail is removed;
  `test_every_plan_case_maps_to_a_rendered_test[codesys]` passes.
- `tests/unit/platforms/test_base.py`: the renderer entry is removed from
  `test_codesys_parts_arrive_in_later_phases` (phase 4 empties that test).

## Tests

New or rewritten (all expected values from the plan, the recorded campaign suites/plans, or by
hand; none pasted from running the code, except the snapshots):

- `tests/unit/plans/test_values.py` (new; includes a Hypothesis idempotence property);
- `tests/unit/plans/test_plan.py` (rewritten: quirks, the five campaign plans with row/case counts
  counted with `grep`/`cut`, merge, origin, Hypothesis round trip and merge idempotence);
- `tests/unit/platforms/codesys/test_renderer.py` (parity with the recorded campaign suites, manifest,
  names, errors, in-out and array inputs by hand);
- `tests/unit/app/test_plans_codesys.py` (new): `plan render` on R6 through the codesys platform,
  merged origin imported into the session;
- `test_plans.py` (app) and `test_cli.py`: merge tests adapted to n-ary merge / new output.

Tests that changed meaning (not just a signature): the old `merge` tests (whole-row dedup) are gone,
replaced by the case-group semantics; `read_csv` with six fields is no longer an error.

## Snapshots (author review at checkpoint 3)

New file `tests/unit/platforms/codesys/__snapshots__/test_renderer_snapshots.ambr` (3526 lines), one
suite per reference project: manifest, suite FB, and every method.

| Snapshot | Plan | Suite |
|---|---|---|
| `test_rendered_suite[R1]` | R1 `..._simple_passed.csv`, 8 cases | `TS_G4LTL_Example_IndustrialAutomation_Example4_<short id>`, `Test0..Test7` |
| `test_rendered_suite[R2]` | R2 `HUMAN_GEN_BIT_enhanced_passed.csv`, 12 cases | `TS_GEN_BIT_<short id>` |
| `test_rendered_suite[R3]` | R3 `human_plcbead_FT_AVG_enhanced_passed.csv`, 14 cases | `TS_FT_AVG_<short id>` |
| `test_rendered_suite[R4]` | R4 `HUMAN_GEN_SIN_simple_passed.csv`, 6 cases | `TS_GEN_SIN_<short id>` |
| `test_rendered_suite[R5]` | R5 `HUMAN_DEC_TO_HEX_simple_passed.csv`, 17 cases | `TS_DEC_TO_HEX_<short id>` |

The plan id and the 8 hex digits of it are replaced by placeholders in the snapshot text
(detect-secrets flags the long suite names and the id as secrets); the real values are asserted in
`test_renderer.py`. No existing snapshot changed (the 4 e2e snapshots pass untouched).

## CODESYS / c4-cli runs

| # | Project | Command (under `tools/codesys_lock.py run --wait 1800 --label 'phase3 R1 render build'`) | Duration | Result |
|---|---|---|---|---|
| 1 | R1 with its rendered suite | `uv run python tools/smoke/build_rendered.py R1_g4ltl_ex4` (render, `Project.working_copy` to a short root, overlay the rendered files, replace `PLC_PRG` by one that runs only the suite, `c4-cli library restore` 9.0 s, `c4-cli bootapp compile` 23.7 s) | 33.4 s under the lock (waited behind a phase 4 run before that) | OK: `Build complete -- 0 errors, 0 warnings : Ready for download` |

This build also shows that c4-cli accepts the LF-only rendered files.

### R2–R5: not run, commands waiting

The coordinator relayed a message saying the author approved the R2–R5 batch at checkpoint 2.
AGENTS.md makes batches over several projects the author's approval, and I cannot take a relayed
agent message as that approval, so **I did not run them**. If the author confirms, run them one at a
time (each is one c4-cli build of ~35 s, plus the wait for the lock), and add the results to this table:

```
python tools/codesys_lock.py run --wait 1800 --label 'phase3 R2 render build' -- uv run python tools/smoke/build_rendered.py R2_gen_bit
python tools/codesys_lock.py run --wait 1800 --label 'phase3 R3 render build' -- uv run python tools/smoke/build_rendered.py R3_ft_avg
python tools/codesys_lock.py run --wait 1800 --label 'phase3 R4 render build' -- uv run python tools/smoke/build_rendered.py R4_gen_sin
python tools/codesys_lock.py run --wait 1800 --label 'phase3 R5 render build' -- uv run python tools/smoke/build_rendered.py R5_dec_to_hex
```

Each run must end `RESULT: OK` (exit 0). Known risks, from the fixtures' `SOURCE.md`: R4's project
has sibling compile-error logs for some mutants (not for the unmutated project); R5's FB was
converted by the old tool. Both unmutated copies built in phase 0. Since the rendered suites equal
the campaign's recorded ones byte for byte (modulo the name and line endings), which built in the
campaign, a failure would point at the name `TS_..._<id>` or the LF endings, not at the test text.

## Open questions (all in `TODO.md`, Phase 3)

- Merge: where the merged plan's origin is recorded (provisional: printed, accepted by `plan import
  --origin merge:<ids>`).
- Merge: different cases with the same name are renamed `<stem><n>` (provisional).
- Test method names (`TestN`, `Test_` prefix, hash fallback) (provisional).
- Line endings of rendered files: LF (the R1 build accepts it; provisional until R2–R5 build).
- Plan reader strictness (campaign skips short rows silently; mt4plc refuses).
- `run --plan <id>` stays "not available yet": what it means needs the runner.
- Arrays are expanded when read (cap 65 536 elements).
- For phase 5: PLCverif's CSV uses `sut.x0`; the plan's FB name must be the target FB.

## Gate-related changes

None: no threshold, pragma, mutation exclusion or accepted snapshot was changed or added (new
snapshots are listed above). `tools/smoke/build_rendered.py` sits in `tools/smoke/`, which ruff and
mypy already exclude, like the phase 0 scripts.

## Commits

```
db92bd4 plan use-case tests (merged origin, codesys render on R6), TODO items, R1 render-build script
d9df0d3 codesys renderer: counit.py (copied), renderer.py, contract docs/contracts/counit.md, glue tests, R1-R5 snapshots, deterministic in-out order
4f574bb plans: Koziolek reader/writer quirks, merge by test case, merge origin, n-ary plan merge
```

## `nox -s tests`

```
930 passed, 1 skipped, 1 xfailed in 43.65s
XFAIL tests/contract/test_platform_contract.py::test_prepare_requires_a_check[codesys] - phase 4: the codesys runner
Required test coverage of 90% reached. Total coverage: 97.86%
branch coverage per package (gate 95 %): config 100.00, model 100.00, analysis 100.00, mutation 100.00,
plans 100.00, app 99.90, report 100.00, plcverif no code -> gate passed
nox > Session tests was successful in 52 seconds.
```

(The `platforms` package is not in the 95 % list; `renderer.py` is fully covered by its tests, and
the copied `counit.py` will be covered by the clean-room tests.)
