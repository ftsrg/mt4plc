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
| 2 | R2 with its rendered suite | `uv run python tools/smoke/build_rendered.py R2_gen_bit` | 37.7 s under the lock | OK: `Build complete -- 0 errors, 0 warnings : Ready for download` |
| 3 | R3 with its rendered suite | `uv run python tools/smoke/build_rendered.py R3_ft_avg` | 36.0 s under the lock | OK: `Build complete -- 0 errors, 0 warnings : Ready for download` |
| 4 | R4 with its rendered suite | `uv run python tools/smoke/build_rendered.py R4_gen_sin` | 36.1 s under the lock | OK: `Build complete -- 0 errors, 0 warnings : Ready for download` |
| 5 | R5 with its rendered suite | `uv run python tools/smoke/build_rendered.py R5_dec_to_hex` | 36.3 s under the lock | OK: `Build complete -- 0 errors, 0 warnings : Ready for download` |

This build also shows that c4-cli accepts the LF-only rendered files.

### R2–R5: run by the orchestrator

The author approved the R2–R5 batch in their own checkpoint 2 answers (TODO.md, Decided
2026-12-07). The builder did not take the relayed approval, so the orchestrator ran the four builds
from this worktree at 754ef47, one at a time under the lock (rows 2–5 above, labels
`phase3 <fixture> render build (author-approved batch, checkpoint 2)`), 2026-12-07 23:40–23:42.
All four end `RESULT: OK` with 0 errors and 0 warnings. Together with R1, **every campaign plan
R1–R5 renders into a suite that builds in c4-cli** (phase 3's done criterion), and c4-cli accepts
the LF-only rendered files on all five.

## Open questions (all in `TODO.md`, Phase 3)

- Merge: where the merged plan's origin is recorded (provisional: printed, accepted by `plan import
  --origin merge:<ids>`).
- Merge: different cases with the same name are renamed `<stem><n>` (provisional).
- Test method names (`TestN`, `Test_` prefix, hash fallback) (provisional).
- Line endings of rendered files: LF (the R1–R5 builds accept it; still provisional for the author).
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

## Triage

Mutation gate and triage by the triager (Claude Opus 5.5). First `nox -s gates` run on 16dc2b3
(mutmut capped at 2 workers, `MT4PLC_MUTATE_JOBS=2`; the WSL clone took 3056e7b, which adds only
contract text): tests (1115 passed, 1 skipped, 1 xfailed), coverage, import contracts and ANTLR sync
passed. Mutation: config, model, analysis, mutation, app and report at 100 %; **plans 97.02 %**
(killed 483, timeout 5, survived 15) and **platforms 98.54 %** (killed 1397, timeout 19, survived 21).
The gate (85 %) passed, but every one of the 36 survivors was triaged:

| Where | Survivors | Outcome |
|---|---|---|
| `plans/values.py`, `plans/plan.py` | 15 | 11 killed by new tests, 4 removed by simplifying the code (`_split` 4, 6, 18; `_elements` 16) |
| `platforms/codesys/renderer.py` | 1 | killed by a stricter test |
| `platforms/codesys/counit.py` (copied) | 20 | 8 need clean-room tests (contract clauses added); 12 equivalent: exclusion or simplification **proposed** to the author, the copied file is not changed |

No pragma, exclusion, threshold or snapshot was added or changed.

### Killed by a new test (non-copied code)

Expected values from the `values.py` docstring rules (wrappers, top-level commas, `$'` escapes,
`n(x)` repetition), the `PlanRow` rule "`fb.var`, both parts non-empty" (phase 3 interfaces above),
`_fresh_case`'s docstring, or by hand.

| Mutants | Test |
|---|---|
| `_unwrap`: `len(text) >= 2` -> `> 2`, `>= 3` | `normalize_value('""') == ""`, and `PlanRow(..., '""')` fails with `FB_A.x: the value is empty` |
| `_unwrap`: `startswith("'[") and endswith("]'")` -> `... or endswith(...)` | `1]'` and `'[1` are kept as written (half a wrapper is no wrapper) |
| `_split`: `index += 1` after `$` -> `+= 2` | `array_elements("['$'', 1]") == ["'$''", "1"]`, also `['$$', 1]` |
| `_split`: `"'\""`, `"[("`, `"])"` -> `"XX...XX"` (3) | `array_elements("[X, Y]") == ["X", "Y"]` and `normalize_value("[X, Y]") == "[X,Y]"` |
| `_split`: `depth += 1` -> `depth = 1` | `array_elements("[[[1], 2], 3]") == ["[[1],2]", "3"]` (two levels deep) |
| `_elements`: `count * len(body)` -> `count / len(body)` | `normalize_value("[5(), 1]") == "[1]"`, `array_elements("[3()]") == []` (a repetition of nothing; the mutant divides by zero) |
| `PlanRow.__post_init__`: `partition(".")` -> `rpartition` | `.x`, `.x.y`, `FB_A.`, `FB_A`, `""` are refused (`.x.y` has an empty FB part before the first dot; `rpartition` would accept it) |
| `_fresh_case`: `rstrip("0123456789")` -> `rstrip("XX0123456789XX")` | merging two different `caseX` cases gives `caseX`, `caseX0` (1b496f4: the test was meant for 644f35a but its insertion did not apply; the second gate run showed it) |
| `renderer.render`: the `TypeError` message -> `"XX...XX"` | the existing test's `match=` is anchored (`^...$`); it was a substring search |

### Removed by simplifying the code (equivalent mutants whose logic was redundant)

Both in `plans/values.py` (new code, not copied). No behaviour change.

- `_split`: `quote = ""` -> `None` (twice) and `start = 0` -> `None` were equivalent (`quote` was only
  tested for truthiness; `text[None:i]` is `text[0:i]`). `_split` now records the cutting commas in
  `cuts = [-1]` and slices `text[start + 1 : end]` over `itertools.pairwise([*cuts, len(text)])`;
  the quote state is `str | None`, tested with `is not None`, so the swapped empty value now changes
  the result.
- `_elements`: the size check before the extend was `count * len(body) + len(found) > MAX`, which is
  exactly the condition of the check after the extend (`len(found) > MAX`, same message), so
  `+ len(found)` -> `- len(found)` (and `*` -> `/` for non-empty bodies) only changed how much memory
  was allocated before the same error. The early check is now `count * len(body) > MAX`: it still
  refuses a huge repetition before allocating (at most `MAX` new elements are built before the check
  that counts the total), and raises in exactly the same cases.

### Copied code (`counit.py`): contract clauses that need clean-room tests

The copied module's own tests come from the clean-room tester (§6.0). For the 8 killable survivors
`docs/contracts/counit.md` now states the behaviour the mutant changes (clauses E12–E16, checked
against the code):

| Mutant(s) | Contract clause | Distinguishing input (from the clause) |
|---|---|---|
| `format_iec_literal` 8, 9: `"STRING"` in the string-type list -> `"XXSTRINGXX"` / `"string"` | E12 | `format_iec_literal("' 5 '", "STRING") == "' 5 '"` |
| `format_iec_literal` 14, 19: `startswith(q) and endswith(q)` -> `or` in "wrapped" (rule 1) | E13 | `"12`, `'12`, `12"` with no type stay as they are |
| `format_iec_literal` 49: `inner.lstrip("-")` -> `lstrip("XX-XX")` | E14 | `'X12'` with no type stays `'X12'` |
| `format_iec_literal` 84, 89: `and` -> `or` in rule 4's "wrapped" | E15 | `'abc` -> `''abc'`, `"abc` -> `'"abc'` for `STRING` |
| `_state_order` 17: names without digits sort as `0` -> `1` | E16 | states `init`, `state0` keep that order; `state1`, `init` become `init`, `state1` |

The clean-room tester's 11 gaps are answered in the same file (E1–E11, 3056e7b). Some of those
answers are campaign quirks; see "Quirks for checkpoint 3" below.

### Copied code (`counit.py`): equivalent mutants, proposed to the author (not applied)

§9.0 does not allow pragmas or simplifications in copied code, and the triage rules say "propose it
in the report instead". These 12 stay as survivors (the gate passes with them: platforms 98.5 %).
For each, the author can choose an exclusion (pragma + row in `docs/mutation-exclusions.md`) or the
simplification, as an approved change to the copy.

| # | Mutant(s) | Why no input can tell it apart | Proposal |
|---|---|---|---|
| P1 | `sanitize_test_method_name` 5: `encode("utf-8")` -> `"UTF-8"` | codec names are case-insensitive (`codecs.lookup`), as exclusions 3–5 | exclusion (pragma on the line) |
| P2 | `infer_type` 57, 58, 59: `lstrip("-")` -> `lstrip(None)`, `rstrip("-")`, `lstrip("XX-XX")` | the `if ...isdigit(): return "INT"` is followed by `return "INT"`: both branches return the same value, so the condition is dead | simplification: delete the two lines (dead branch; the contract's last two rows of the `infer_type` table become one, "anything else: `INT`") |
| P3 | `format_iec_literal` 5: `(target_type or "")` -> `or "XXXX"` | `target_upper` is only compared with `STRING`, `WSTRING`, `TIME` and the prefix `ARRAY`; `""` and `"XXXX"` match none of them | exclusion (any default that matches none is the same) |
| P4 | `format_iec_literal` 61, 62: the hex class `[0-9a-fA-F]` -> `[0-9a-fa-f]`, and `0x(...)` -> `0X([0-9A-FA-F]+)` | the pattern is compiled with `re.IGNORECASE`, so both spellings match the same texts and the replacement keeps the matched digits (`\1`) | exclusion (or simplification: `r"0x([0-9a-f]+)"` with `IGNORECASE` leaves one equivalent spelling mutant) |
| P5 | `format_iec_literal` 95: `elif startswith('"') and endswith('"')` -> `or` | the `elif` is reached only when the value is wrapped in `'...'` or `"..."` (the `if` above). A `'...'` value neither starts nor ends with `"`; a `"..."` value does both. `and` and `or` agree on both | simplification: `elif val_str.startswith('"'):` |
| P6 | `generate_test_method_st` 32, 33 and `suite_fb_st` 7, 8: `"----"` -> `"XX----XX"`, `""` -> `"XXXX"` in the no-suffix list | the suffix is only ever used inside `sanitize_iec_identifier(f"{var}_{test}{suffix}")`. For `----` the suffix `_----` becomes `_` (non-identifier characters to `_`, runs collapsed) and the trailing `_` is stripped; for `""` the suffix `_` is stripped the same way. With or without the suffix the identifier is the same, so only `none` in that list has an effect | simplification: `state_suffix = f"_{state_name}" if state_name != "none" else ""` in both places |

## Quirks for checkpoint 3

Behaviour of the copied `counit.py` that looks like a campaign accident, documented in
`docs/contracts/counit.md` as **quirk (kept, copy-first)**. None is reached by R1–R5 (their builds and
recorded suites are unchanged); each would need an approved change to the copy (§9.0) to fix:

1. **E3**: `infer_type("DWORD#16#00000001")` is `INT` (typed literals are not recognized). Only used for
   outputs without a declared type.
2. **E4**: input path with a declared `STRING(80)`: no string formatting (`'5'` is assigned as `5`,
   `"abc"` stays double-quoted, `abc` is not quoted). The output path cuts the type at `(` and formats
   it as `STRING`.
3. **E5**: `0x..` is rewritten to `16#..` inside string values and without a word boundary
   (`'0x10'` -> `'16#10'`, `100x1F` -> `1016#1F`).
4. **E6**: quotes are removed before hex is rewritten, so `"0x1F"` for a `DWORD` keeps its quotes
   (`"16#1F"`).
5. **E9**: an in-out array input without a declared type is declared `INT` in the suite
   (`a_T1_s1 : INT := [1,2];`).
6. **E11**: a lone `'` is written as an unterminated string; a lone `"` for `STRING` becomes `''`.
7. **E15**: rule 4 wraps in `'...'` without escaping inner quotes (`'abc` -> `''abc'`).
8. **E8** (minor): a variable set twice in one state with different values gives two suite
   declarations of the same name (duplicates are removed only for identical lines).

## Final gates

**Superseded** by "Final gates after the review fixes" at the end of this report (d3f81b8).
The run below is the one before the clean-room counit tests and the review fixes.

`MT4PLC_MUTATE_JOBS=2 WSLENV=MT4PLC_MUTATE_JOBS uv run nox -s gates` on 1b496f4, exit 0 (23 minutes;
mutmut with 2 workers because phases 4 and 5 were building in parallel).

```
1134 passed, 1 skipped, 1 xfailed in 47.85s
XFAIL tests/contract/test_platform_contract.py::test_prepare_requires_a_check[codesys] - phase 4: the codesys runner
Required test coverage of 90% reached. Total coverage: 99.35%
import-linter: Contracts: 3 kept, 0 broken.

branch coverage per package (gate 95 %)
ok    config     100.00 %
ok    model      100.00 %
ok    analysis   100.00 %
ok    mutation   100.00 %
ok    plans      100.00 %
ok    app         99.90 %
ok    report     100.00 %
ok    plcverif   no code
gate passed
ANTLR sync check OK (8 files, ANTLR 4.13.2)

mutation score per package (gate 85 %)           (rerun of 4 suspicious mutants once, as designed)
ok    config     100.00 % (killed 375)
ok    model      100.00 % (killed 1221)
ok    analysis   100.00 % (killed 68, timeout 1)
ok    mutation   100.00 % (killed 135)
ok    plans      100.00 % (killed 495, timeout 5)
ok    app        100.00 % (killed 1502)
ok    report     100.00 % (killed 185)
ok    plcverif   no mutants
ok    platforms   98.61 % (killed 1398, survived 20, timeout 19)
      survivors: all 20 in platforms/codesys/counit.py (copied):
      sanitize_test_method_name 5; infer_type 57, 58, 59; format_iec_literal 5, 8, 9, 14, 19, 49,
      61, 62, 84, 89, 95; _state_order 17; generate_test_method_st 32, 33; suite_fb_st 7, 8
gate passed
```

- Survivors: 20, all in the copied `counit.py`: 8 wait for the clean-room tester (contract clauses
  E12–E16), 12 are equivalent and wait for the author's choice (P1–P6 above). Every survivor in
  non-copied code (16) is gone.
- Mutation exclusions: 12 rows, unchanged. New pragmas: none. Thresholds: unchanged. Snapshots:
  none added or changed by the triage.
- Test count: 1115 -> 1134 passed (19 new tests and cases in `tests/unit/plans/test_values.py`,
  `test_plan.py`; one `match=` anchored in `test_renderer.py`).
- `counit.py`: unchanged by the triage (still the copy plus the changes listed under "Copied files").
- CODESYS runs during the triage: none.
- Commits of the triage: 3056e7b (contract E1–E11, the clean-room tester's gaps), 644f35a (plans
  tests and the two `values.py` simplifications, renderer test), 3cda3ce (contract E12–E16), 1b496f4
  (the `_fresh_case` test), and this report.
- Review points for checkpoint 3: the quirks list above (E3–E6, E8, E9, E11, E15); proposals P1–P6
  for the copied module (exclusion or approved simplification); the `_elements` size check now
  counts only the repetition before allocating (same errors, a bound of `MAX` new elements before the
  total is checked).

## Review fixes

Three findings of the phase 3 review, fixed after the triage. Tests: hand-derived values (§6.0); no
change to `counit.py` or `test_counit.py`. Gates (`nox -s gates`, `nox -s mutate`) were not run (WSL
is in use by phase 5); `nox -s tests` and pre-commit pass.

1. **Rendered tests were cached on the plan id only (MEDIUM).** `Workspace.render` now renders on
   every call and rewrites the store when the result differs (`stored_form` normalizes the manifest's
   file list so the comparison is exact). `check`/`run` (through `test_ref`) and `rendered_hash`
   therefore follow an interface change. Tests: `test_workspace.py::test_a_changed_interface_renders_the_plan_again`,
   `test_an_unchanged_rendering_does_not_rewrite_the_store`; `test_plans_codesys.py::test_a_changed_interface_renders_the_plan_again`
   (R6 copy, `VAR_IN_OUT Buf : INT` added: `sut();` becomes `sut(BUF := ...)`). I did not use the
   `Ramp : TIME` -> `INT` repro for the R6 test: the expected INT rendering of `T#10ms` is not in the
   contract. TODO: "Rendered tests: when they are rendered again" (provisional).
2. **Rendered store beyond MAX_PATH (MEDIUM).** New `textfile.long_path` / `extended_path` (the
   `\\?\` form, also for UNC; the same rule as `codesys/project.py`, which stays as it is because
   non-codesys code may not import it). Every read and write in the store uses it. `save_rendered`
   writes into `.<id>.new` and moves it into place with `os.replace`; on a failure the staging folder
   is removed, so no half-written store remains, and `all_rendered` skips hidden folders. Tests:
   `test_textfile.py` (prefix once, UNC, deep file), `test_workspace.py::test_the_store_works_below_a_folder_that_makes_paths_longer_than_260`,
   `test_a_failed_save_leaves_no_half_written_store`, `test_a_leftover_staging_folder_is_not_a_rendered_plan`,
   `test_plans_codesys.py::test_render_below_a_folder_that_pushes_the_store_past_260_characters` (R6,
   longest file over 260 characters; both long-path tests fail with the prefix disabled, checked by
   hand). Layout unchanged (TODO: "Rendered store: path length", provisional).
3. **Merge renamed cases that clash with nothing (LOW).** `merge` reserves all input case names
   before renaming. Tests: `test_plan.py::test_a_renamed_case_never_takes_the_name_of_a_later_kept_case`
   (`test1` / `test1, test0` gives `test1, test2, test0`), `test_a_unique_case_of_a_later_plan_is_not_renamed`
   (`test0`, `test0`, `test1` gives `test0, test2, test1`). The existing rename test is unchanged.
4. **Merge into a missing folder** now raises `UsageError("cannot write <path>: <reason>")`, exit 2.
   Tests: `test_plans.py::test_merge_into_a_missing_folder_is_a_usage_error`,
   `test_cli.py::test_plan_merge_into_a_missing_folder_exits_2`.

## Final gates after the review fixes

`MT4PLC_MUTATE_JOBS=2 WSLENV=MT4PLC_MUTATE_JOBS uv run nox -s gates` on **d3f81b8**, exit 0
(25 minutes). This run covers the clean-room counit tests (4bd4619) and the review fixes (bb9cd2d,
c5d2823, a039761).

```
1282 passed, 1 skipped, 1 xfailed in 68.58s
XFAIL tests/contract/test_platform_contract.py::test_prepare_requires_a_check[codesys] - phase 4: the codesys runner
Required test coverage of 90% reached. Total coverage: 99.36%
import-linter: Contracts: 3 kept, 0 broken.

branch coverage per package (gate 95 %)
ok    config     100.00 %
ok    model      100.00 %
ok    analysis   100.00 %
ok    mutation   100.00 %
ok    plans      100.00 %
ok    app         99.90 %
ok    report     100.00 %
ok    plcverif   no code
gate passed
ANTLR sync check OK (8 files, ANTLR 4.13.2)

mutation score per package (gate 85 %)           (rerun of 1 suspicious mutant once, as designed)
ok    config     100.00 % (killed 375)
ok    model      100.00 % (killed 1221)
ok    analysis   100.00 % (killed 68, timeout 1)
ok    mutation   100.00 % (killed 135)
ok    plans      100.00 % (killed 497, timeout 5)
ok    app        100.00 % (killed 1545)
ok    report     100.00 % (killed 185)
ok    plcverif   no mutants
ok    platforms   99.16 % (killed 1406, survived 12, timeout 19)
      survivors: the 12 equivalent mutants of the copied counit.py, proposals P1-P6 (Triage):
      sanitize_test_method_name 5; infer_type 57, 58, 59; format_iec_literal 5, 61, 62, 95;
      generate_test_method_st 32, 33; suite_fb_st 7, 8
gate passed
```

### Triage of this round

The run on a039761, before the fixes below, passed too. It had 5 new survivors, all in
`app/workspace.py`, in the rendered store of review fix 2:

| Mutant | Why it survived | Test (`tests/unit/app/test_workspace.py`) |
|---|---|---|
| `load_rendered` 1: `shown = None` | the message was only searched for "is not a valid rendered plan" | `test_an_invalid_store_is_reported_with_its_plain_path`: a broken manifest gives `<rendered_dir>/manifest.json is not a valid rendered plan: ...`, the plain path without the `\\?\` prefix (docstring of `long_path`: "keep the plain path for anything shown to the user") |
| `save_rendered` 8: `rmtree(None, ignore_errors=True)` before writing | the stale staging folder of the existing test held only a manifest, which the save overwrites anyway. Under Linux `rmtree(None, ignore_errors=True)` does nothing; under Windows it raises `TypeError` | `test_a_leftover_staging_folder_is_not_a_rendered_plan` also leaves `files/stale.st` in the staging folder; after the save the store holds only `a.st` |
| `save_rendered` 53, 55, 56: the clean-up `rmtree(staging, ignore_errors=...)` -> `None`, dropped, `False` | no test failed before the staging folder existed. Without `ignore_errors` the clean-up raises `FileNotFoundError`, which replaces the real error | `test_a_save_that_fails_before_any_folder_exists_raises_its_own_error`: `Path.mkdir` raises `ENOSPC`; the save raises that `OSError` (`errno.ENOSPC`, "no space left") and leaves no store |

Each test was checked by hand against its mutant (applied locally, the test fails), then by the
gate run above. The clean-room tests (4bd4619) killed the 8 counit survivors of the first triage
(E12–E16); no counit survivor is new. No new contract clause was needed.

**Outside the gate: `textfile.py`.** `long_path` / `extended_path` are in `src/mt4plc/textfile.py`,
a top-level module. `nox -s mutate` mutates only `mt4plc.<package>.*` for the §6.3 packages, so the
gate never mutates it. I ran `mutmut run "mt4plc.textfile.*"` by hand in the WSL clone (a039761,
2 workers): **14 of 14 killed** (`extended_path` 8, `long_path` 6). The scope gap is a new `TODO.md`
item ("Mutation gate scope: top-level modules", recommendation: add them to the gate). It waits for
the author, since it is a gate change.

Stale incremental stats did not mark any changed code as untested in this round: every new mutant
was decided (killed or survived), so the stats file was not moved aside.

- Gate changes: none. No threshold, pragma, exclusion or snapshot was added or changed. The
  `encoding=ENCODING  # pragma: no mutate` line in `save_rendered` moved with review fix 2 (into the
  staging write). It keeps its reason and is still exclusion row 8.
- Test count: 1134 -> 1280 (clean-room counit tests and review-fix tests) -> 1282 (2 new triage
  tests, one test extended).
- CODESYS runs in this round: none.
- Commits: 3f66e15 (workspace tests), d3f81b8 (TODO item), and this report update.
