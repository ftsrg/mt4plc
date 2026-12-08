# Phase 5: PLCverif

This phase ran on branch `phase-5-plcverif`, created from `main` at b962654. The work follows plan
§5 row 5, together with §3.1, §3.4–§3.6, §4, §6 and §9.0/§9.3.

PLCverif does not use CODESYS, so this phase made no CODESYS runs.

The step "emit plan → `plan render` → `run`" was **skipped**: it needs phase 3's renderer and phase 4's
CODESYS runner, and both are merged on other branches. The emitted plans were written, and were
checked for row count and origin, but they were not rendered or run.

## What was built

1. **Copied modules (§9.0)**, all in `src/mt4plc/plcverif/`.
   - `cli.py`, `results.py` and `harness.py` come from the old repo at
     `89cd9615bd03d8f68a01dd395bf5f2516e4be6e4`.
   - `outcomes.py` comes from the campaign at `1549d9883f1b672dcda50ec08de90fb1a4de16c1`.
   - Each module has a contract in `docs/contracts/`. I did not write tests for these modules; that
     is the clean-room tester's job.

2. **New glue code.** I wrote the tests for all of it myself.

   - **`plcverif/sources.py`**: builds the source set for one mutant.
     - It contains the target FB and the target FB's mutant copy, named `<FB>_Mut_<id>`.
     - It contains every POU reachable from the target, under `dependencies/`.
     - For a helper mutant, it adds a renamed copy of each POU on a call path from the target to the
       mutated helper.
     - It adds the project's declarations that the sources reference.
     - It normalizes the texts as PLCverif needs: LF line endings, `BIT_OF_DWORD`/`SHR` rewrites, and
       initial values removed.
     - This also re-derives R3's helper mutants, which the old tool failed to build (decided
       2026-12-07).

   - **`plcverif/analyse.py`**: runs one analysis per mutant.
     - It writes the sources, runs PLCverif and parses the report.
     - It classifies the result with the copied `classify`, using the job folder's log and sources.
     - When the job times out, the outcome is `nusmv_timeout`.
     - Any other `PlcverifCliError` (PLCverif missing, or failing to start) stops the command.
     - Counterexamples are merged into a `TestPlan` with origin `plcverif`, one plan per target.
     - The real tool wrapper is `CliTool`; its single `run` line is marked `# pragma: no cover -
       runs the real tool (plan 6.2: excluded)`.

   - **`app/verify.py`**: implements `verify plcverif`.
     - It selects mutants by status, or `all`. Excluded and obsolete mutants are always skipped.
     - Each mutant is analysed against its first owning target.
     - Job folders go to `.mt4plc/work/v<NNNN>/<mutant id>/`, with a `summary.json`.
     - It appends one `analyses` record to the session, with each POU's hash. An `equivalent` result
       overrides the run verdict; that logic was already in `model/status.py`.
     - With `--emit-plan`, it writes `.mt4plc/plans/<fb>_plcverif_<short>.csv` and records the plan
       the same way `plan import` does.
     - It holds the run lock while it works.
     - Tool paths come from `MT4PLC_PLCVERIF` / `MT4PLC_NUSMV`.

   - **`cli/main.py`**: adds `verify plcverif` with `--mutants`, `--nusmv-timeout` and `--emit-plan`,
     plus `--json` output.
     - A missing tool path exits with 4.
     - Bad options exit with 2.

   - **`config/env.py`**: looks up settings in this order: the environment, then the project
     folder's dotenv file, then the repo root's dotenv file.

3. **Fixtures.** `tests/fixtures/reference/copy_plcverif_logs.py` copied the campaign's per-mutant
   PLCverif outputs for R1, R2 and R3: CLI logs, reports, `.scl` sources, `tests.csv`, the old
   tool's `adapter_stdout.txt`, and `summary.json`.
   - That is 199 files.
   - The user profile prefix is replaced by `<USERPROFILE>`, and the script refuses any file that
     still contains the user or computer name.
   - The fixtures contain no credentials.
   - `SOURCE.md` (R1–R3) and `RECORDED_OUTPUTS.md` were updated.

## Copied files and changes beyond §9.0

| File | Source (pin) | Changes |
| --- | --- | --- |
| `plcverif/cli.py` | old `new-src/src/plcmutation/adapters/plcverif_cli.py` | The log is written as UTF-8 with LF. New `_text()` helper: on a timeout, `TimeoutExpired.stdout` is `bytes` on Windows, and the old code raised `TypeError` when it wrote the log, so it lost the timeout. This is a bug fix beyond §9.0; it is needed for the `nusmv_timeout` class. |
| `plcverif/results.py` | old `.../adapters/plcverif_results.py` | `write_csv` was removed because phase 3 owns CSV. `merge_csv_files` became the in-memory `merge_traces`, with the same merge rule and the same `mutants_a__b` naming; this is an adapter to the new types. Reads are UTF-8 via `ENCODING`. A loop variable was renamed to `_direction` (ruff). |
| `plcverif/harness.py` | old `.../adapters/verif_exporter.py` | `export_scl_batch` and `export_comparison` were removed: they belonged to the old XML model and are a dead branch. Files are written as UTF-8 with LF. |
| `plcverif/outcomes.py` | campaign `src/mutation/plcverif_outcomes.py` | `enrich_summary` and `comment_for` were removed (campaign-only). Type hints were added for mypy strict. Files are read inside `with` blocks. `summarize` accepts any iterable. The variable `l` was renamed to `line`, and ruff reformatted the file. The classification logic is unchanged. |

The copied code contained no credentials or personal paths.

## Interfaces changed (shared files; changes kept small)

- `platforms/base.py`: added `Project.declarations() -> tuple[str, ...]`. This is
  **provisional** and listed in `TODO.md`.
  - The codesys implementation returns the non-POU `*.st` / `*.alias` objects of the app folder.
  - The fake implementation returns `TYPE ... END_TYPE` blocks.
  - Tests were added for both.
- `model/session.py`: added `Session.with_analysis` (append), with a test.
- `app/__init__.py`: exports `verify_plcverif` and `VerifyOutcome`.
- `tests/unit/cli/test_cli.py`: the case `verify plcverif` → "phase 5" (exit 2) was removed from
  `test_later_phases_exit_2`, because the command now exists. New verify CLI tests were added.
- `TODO.md`: added the phase 5 section.
- `.env.example`: unchanged. `MT4PLC_PLCVERIF` and `MT4PLC_NUSMV` were already there.

## PLCverif runs

The runs were made one at a time, never in parallel, with NuSMV timeout 60 s, using
`plcverif-clic.exe` and NuSMV from the paths in the environment.
- Mutants were generated without a CODESYS check, because phase 4 is not on this branch. A scratch
  driver called `app.init`, then `target_mutants` + `with_mutants`, then
  `verify_plcverif(mutants="all")`.
- Each run used a copy of the fixture in the scratchpad.

| # | Project | Mutants | Duration | Outcome counts | Plan |
| --- | --- | --- | --- | --- | --- |
| 1 | R1 (probe, 2 mutants) | 2 | 16.4 s | 2 counterexample | 1 case, 12 rows |
| 2 | R1 `G4LTL_Example4` | 81 | 388.8 s | 16 equivalent, 65 counterexample | 17 cases, 168 rows (written with `--emit-plan`) |
| 3 | R3 `FT_AVG` | 23 | 80.0 s | 23 parse_error | none |
| 4 | R1 mutant `0189c018` (the reviewer's, relative source paths) | 1 | 13.9 s | 1 counterexample (exit 0, `violated`) | none |

Run 4 was made by the phase 5 reviewer, not by the builder. It confirms that PLCverif accepts job
paths relative to the working directory.

### Comparison with the campaign (per mutant, matched by POU, line, column, original and replacement)

**R1.** The campaign analysed only its 55 *live* mutants (`expected.toml`: 16 equivalent,
39 counterexample).
- All 55 got the same outcome as in the campaign.
- The 26 campaign-*dead* mutants, which the campaign did not analyse, all came out
  `counterexample`. That is consistent with a test having killed each of them.
- So the run matches the target of about 16 equivalent / 39 counterexample exactly. The 65 total
  equals `expected.toml`'s `[plcverif.derived_after_plan] killed = 65`.

**R3.** The campaign had 3 `parse_error` and 10 `source_generation_error` (an old-tool bug).
- The 3 parse errors reproduce as `parse_error`.
- The 10 helper mutants (in DELAY and INC1) are now built correctly, but are re-derived as
  `parse_error`.
- The 10 dead mutants, which the campaign did not analyse, are also `parse_error`.
- **Cause.** Every source set contains `FT_AVG` and the `oscat_delay_buf` alias, and PLCverif's
  STEP 7 parser rejects both:
  - `TYPE oscat_delay_buf : ARRAY ...` gives `mismatched input 'ARRAY' expecting 'STRUCT'`.
  - The identifier `N` in `buff.N := LIMIT(0, N, 32);` gives `missing ';' at 'N'`, and line 33
    gives `no viable alternative at input ','`.
- These are the same messages as in the campaign's three logs. Which file PLCverif reports first
  varies from job to job.
- R3 cannot be analysed until the normalization handles these constructs (a TODO item).

**Error classes.** The real runs produced `equivalent`, `counterexample` and `parse_error`. The other
classes are exercised on recorded outputs:
- `nusmv_timeout`: R2's `fb465ed5` log.
- `other_error`: a missing report.
- `source_generation_error`: METHOD mutants, unbuildable sources, and a target without
  inputs/outputs.

## Clean-room tests: contract corrections

The clean-room tester's suites (d4389e1) had 5 failing tests out of 1261. The tester committed with
`SKIP=unit-tests` so the failures would be on record. I decided each case from the code and the
campaign history, and did not change the tester's files.

1. **R3 `summary.json` details** (`test_outcomes.py::test_recorded_r3_parse_errors_match_the_recorded_summary`).
   The fixture is the cause, not the contract. R3's `summary.json` was written on 2026-10-31 at
   21:07 by campaign commit `e979302`'s classifier. That classifier's rule 3 kept only the `Error:`
   messages and derived the construct only from `Line: <n>`. The pinned `1152c24` version
   (2026-11-01 01:43, "parse-error capture") added the `- ...` lines and the `(line:col)`
   fallback. The contract now says which `summary.json` fields can be compared with the classifier,
   and `R3_ft_avg/SOURCE.md` has a matching note.
2. **`parse_verification_result`** (`test_only_the_bold_text_of_the_next_cell_counts`). The contract
   was too broad. It now says the code's rule: the label cell holds only `Result:`, and the next
   cell must start with `<b>`. Real reports always have this shape, so this is not a bug.
3. **Short rows** (`test_kept_row_shorter_than_header`). The contract was wrong. It now gives the
   exact rule: a row needs only the columns it is read from (input rows the Beginning columns,
   kept output rows the End columns). It includes the 5-cell versus 6-cell example.

I also filled the tester's other gaps from the code, and checked each against it:
- **cli**: the binary check runs first; the output folder is created before arguments are checked;
  the exact `subprocess.run` arguments (no `cwd`, no shell); an existing log is overwritten.
- **results**: how cell text is read; the direction match ignores case; an empty value is kept as
  `""`; duplicate rows are not removed; the `<b>Result:</b>` label does not match.
- **harness**: which lines stay empty; whitespace and dotted names in the rewrites; a `;` inside an
  initial value; CR characters are kept.
- **outcomes**: `Error: ` must start the line; one `NumberFormatException` match per line; rules 7
  and 9 keep the last 300 characters (`"None"` when there is no error); `read_mutant_dir` with
  several logs is unspecified (glob order); `splitlines` line counting.

**Latent bug found in copied code (reported, not fixed; a fix would be a §9.0 change).**
`normalize_plcverif_source` rule 3 cuts an initial value at its first `;`, so
`s : STRING := 'a;b';` becomes `s : STRING;b';`, which is broken ST. None of R1–R3's PLCverif
sources trigger it. The contract now describes the behaviour as it is.

**Process note: the clean room was exposed briefly.** The first test run of `results.py` printed a
few lines of `results.py` in a pytest traceback, including the regex in
`parse_verification_result`. The clean-room tester says its inputs and expected values were
written before that. The test of the `Result:` shape (case 2) was then decided against the
corrected contract.

## Open questions (in `TODO.md`, phase 5 section)

- `Project.declarations` (provisional).
- Helper mutants are renamed transitively, while the CoUnit harness reaches only direct calls.
- POUs shared by several targets use the first owner.
- The `--mutants` choices.
- The run lock is held by verify.
- The emitted plan path, and the `write_plan` seam to phase 3's writer.
- `config/env.py` may overlap phase 4's dotenv reader.
- METHOD/PROPERTY mutants give `source_generation_error`.
- A helper's analysis does not go stale when the target changes.
- R3's STEP 7 parser limits.
- `plcverif/cli.py` should go on the mutmut `do_not_mutate` list (§6.3). This is left to the
  triager.

## Gate status

I did not run `nox -s gates` or `nox -s mutate`, as briefed.

`nox -s tests` ran all tests successfully (878 passed). The per-package coverage gate **fails for
`plcverif` (83.05 % < 95 %)**:

| File | Coverage | Covered by |
| --- | --- | --- |
| `sources.py`, `analyse.py`, `harness.py` | 100 % | my tests |
| `cli.py` (copied) | 20 % | clean-room tests, still to come |
| `outcomes.py` (copied) | 89 % | clean-room tests, still to come |
| `results.py` (copied) | 87 % | clean-room tests, still to come |

No gate was changed.

```
================= 878 passed, 1 skipped, 2 xfailed in 47.13s ==================
branch coverage per package (gate 95 %)
ok    config     100.00 %
ok    model      100.00 %
ok    analysis   100.00 %
ok    mutation   100.00 %
ok    plans      100.00 %
ok    app         99.92 %
ok    report     100.00 %
FAIL  plcverif    83.05 % < 95 %
gate FAILED
```

## Commits

The commits from 8849e37 to the report commit, in order: fixtures, the four copies, `Project.declarations`,
`config/env`, `session.with_analysis`, `plcverif/sources`, `plcverif/analyse`, `app/verify`, `cli`,
contracts, TODO, extra tests, this report.

## Triage

The triager (Claude Opus 5.5) ran the mutation gate and triaged the survivors. The first
`nox -s gates` run was on 6ed8ea1, with mutmut capped at 2 workers (`MT4PLC_MUTATE_JOBS=2`).
6ed8ea1 is 7fe9104 plus the harness contract text. It ran for 30 minutes and exited 0.
- Tests: 1336 passed, 1 skipped, 2 xfailed.
- Branch coverage: 100 % for `plcverif` (the clean-room suites closed the 83 % gap) and 99.92 % for
  `app`.
- Import contracts and the ANTLR sync check passed.
- Mutation: every package passed the 85 % gate, but there were **193 survivors**:

| Package | Score | Survivors |
|---|---|---|
| config | 96.64 % (killed 432) | 15, all in `config/env.py` |
| app | 97.35 % (killed 1839) | 50, all in `app/verify.py` |
| plcverif | 91.11 % (killed 1293, timeout 8) | 107 survived, plus 20 `no tests` (`CliTool.run`, `# pragma: no cover`) |
| platforms | 99.90 % (killed 943, timeout 20) | 1, in `CodesysProject.declarations` |
| model, analysis, mutation, plans, report | 100 % | 0 |

Every survivor was triaged:

| Where | Survivors | Outcome |
|---|---|---|
| `config/env.py` | 15 | 6 killed by new tests, 9 removed by simplifying the code |
| `platforms/codesys/project.py` `declarations` | 1 | killed by a new test |
| `plcverif/analyse.py` | 23 + 20 `no tests` | 24 killed by new tests (20 in `CliTool.run`), 19 removed by simplifying the code |
| `plcverif/sources.py` | 18 | 8 killed by new tests, 10 removed by simplifying the code |
| `app/verify.py` | 50 | 47 killed by new tests, 3 removed by simplifying the code |
| copied `plcverif/{cli,results,outcomes,harness}.py` | 66 | 40 need clean-room tests (contract clauses added); 26 are equivalent, and an exclusion or a simplification is **proposed** to the author. The copied files are unchanged. |

The re-derivation of each expected value is in the test's comment. The sources are the module
docstrings, the contracts, the fixture reports (`tests/fixtures/reference`), or hand calculation.
No expected value was taken from a run of the code. The spot checks applied each mutant by hand
and ran the new test against it.

### Killed by a new test (non-copied code)

| Mutants | Test |
|---|---|
| `env.parse_dotenv`: `continue` -> `break` after a non-matching line | `"not a line\nQ=1\n"` gives `{"Q": "1"}` |
| `env.parse_dotenv`: `"'\""` -> `"XX'\"XX"` | `R=XyX` stays `XyX` |
| `env.parse_dotenv`: `.rstrip()` -> `.lstrip()` | `S=value   # c` gives `value` |
| `env.parse_dotenv`: `split` -> `rsplit` | `T=a # b # c` gives `a` (the first ` #`) |
| `env.lookup`: `encoding=None`; `continue` -> `break` on a missing file | the dotenv file is read as UTF-8 under Windows defaults (`Prüfung`); without a project dotenv file, the repo root's file is still read |
| `CodesysProject.declarations`: `split("/")[:-1]` -> `[:+1]` | `Lib/Nested.fn.st^/Local.alias`: a `^` folder that is not the first folder still excludes the file |
| `CliTool.run` (20, previously `no tests`) | `PlcverifCli` replaced by a recorder. The job is the campaign's: binary, outer timeout = NuSMV timeout + 120 s (180), entry `aggr`, NuSMV binary, every keyword passed on. **The `# pragma: no cover` on `CliTool.run` is removed**: it is now covered. The subprocess call itself stays in `plcverif/cli.py`. |
| `analyse`: `failed_to_build(None, ...)` / `(..., None, ...)` in the no-interface branch | the whole `MutantAnalysis` is compared |
| `analyse`: the exit-code error text -> `None` | a failed run with a clean log gives `other_error`, `PLCverif exited with code 3`; with no log, `source_generation_error` with the same detail |
| `analyse`: the initial error `None` -> `""` (now no initial value) | an `Unknown` verdict with a clean log gives `other_error`, detail `"None"` (contract rule 9) |
| `analyse`: the report read with `encoding=None` | the report holds `U+00C1` (byte `0x81`, undefined in cp1252) under Windows defaults: still `equivalent` |
| `sources.write_source_set`: `parents` (3), `encoding` (2), `newline` (2), `rstrip` -> `lstrip` | a dependency `deep/er/X.scl` with `über` and leading and trailing blank lines, under Windows defaults: the exact bytes |
| `verify.EmittedPlan.to_json` keys (10) | `outcome.to_json()["plans"]` compared in full |
| `verify._analyse_one`: `declarations=` dropped; `target.fb` -> `None` on a build error | a spy on `comparison_set` gets the fake project's `TYPE` block; the targets of unbuildable mutants |
| `verify.write_plan`: `mkdir` (6), `encoding` (2), `newline` (2) | `write_plan` twice into a missing `a/b/` folder under Windows defaults: the exact UTF-8, LF bytes |
| `verify.verify_plcverif`: `<= 0` -> `<= 1` | `nusmv_timeout_s=1` is accepted |
| `run_lock("verify plcverif")` spelling (2) | the tool reads `run.lock` during a job: `command` is `verify plcverif` |
| `shutil.rmtree(None, ...)` | a stale `v0001/old/old.cli.log` is gone after the run |
| `stage(..., "plcverif")` (3) | the `stage_started` / `stage_finished` events name `plcverif`, and the mutant results come after the start |
| `runtime_s=None` / dropped (2) | the session's runtimes equal the outcome's, none `None` |
| keeping `rendered` on a re-emitted plan (6) | emit, set `rendered` in `session.json`, emit again: the same plan id keeps its rendering |
| summary items `"live"` (2), `"nusmv_timeout_s"` (2), `newline` (2), `indent` (3) | `summary.json` bytes: `[\n  {\n    "mutant": `, LF only, `status` and `nusmv_timeout_s` per item |
| `_plans`: `continue` -> `break` | FB_Conveyor (first in the config) has no counterexample, FB_Pump has one: FB_Pump's plan is still made |

### Removed by simplifying the code (equivalent mutants whose logic was redundant)

None of these simplifications changes behaviour. The new code's mutants are spot-checked as killed.

- `config/env.parse_dotenv`:
  - The check for blank and `#` lines is gone (mutants `and`, `rstrip`, `"XX#XX"`). The
    `KEY=VALUE` pattern needs an identifier first, so it already rejects those lines.
  - `raw.split(" #", 1)[0]` is now `raw.partition(" #")[0]` (mutants: maxsplit dropped, `2`).
- `config/env.lookup`: `get(name, "")` is now `get(name)` (4 mutants: `None` and a dropped
  default). The value is only tested for truth.
- `plcverif/analyse.failed_to_build` (11 mutants): without a run, the classifier needs only
  `error`.
  - `status` was not `equivalent`, `rows` was 0, and `returncode` was `None`. Each is the same
    as a missing key.
  - `scl_files=None` was the default.
  - The construct is always `""` when there is no log.
  - It now calls `classify({"error": error}, None)` and keeps the outcome and the detail.
- `plcverif/analyse.analyse` (8 mutants):
  - `status = "live"` was only compared with `"equivalent"`.
  - The return code never reached a classifier rule. A failed run always sets its error text,
    and the classifier reads the error first.
  - The item is now a dict: `status` is set only when the verdict is equivalent, `error` only
    when there is an error, and `rows` always.
- `plcverif/sources`:
  - `_code_parts` (`position = None`): now `re.split` with one capturing group.
  - `_reachable`: the second check, `hit[0].upper() not in pous`, was redundant (mutants
    `lower`, `hit[1]`). The identifiers looked up are already new and upper case, and the
    `Resolver` (now documented) returns the same name in its declared spelling.
  - `_on_paths_to` and `_declarations`: the `changed = False/True` fixpoint loops became
    worklists (mutants `None`, `False`, `pool =`).
- `app/verify`:
  - `_select` passed `mutant` and `owners` to `Selection.matches` with only a status filter set
    (mutants `None`). The status part of `matches` is now `Selection.matches_status` (moved, not
    changed), and `matches` ends with it.
  - The resolver cache was keyed by `name.upper()` (mutant `lower`). It is now keyed by the name
    as asked.

### Copied code: contract clauses that need clean-room tests

The copied modules' tests come from the clean-room tester (§6.0). For the 40 killable survivors,
the contracts now state the behaviour that each mutant changes. Each clause was checked against
the code.

| Module | Mutants | Contract clause |
|---|---|---|
| `results` | `_TableParser`: `"th"` -> `"XXthXX"` / `"TH"` in `handle_starttag` and `handle_endtag` (4) | RES-T1: `<th>` cells are read like `<td>` |
| `results` | header `len(row) >= 3` -> `> 3`, `>= 4` | RES-T2: a 3-cell header counts (gives "no states", not "missing its header") |
| `results` | row skip `len(row) < 3` -> `<= 3`, `< 4` | RES-T3: a 3-cell input row is read |
| `results` | repeated header `row[1]` -> `row[2]`, `"variable"` -> `"XXvariableXX"` / `"VARIABLE"` | RES-T4: a row with `Variable` in its second cell is skipped, even if its first cell starts with `INPUT` |
| `results` | `_row = None` -> `""` in `__init__` and after `</tr>` | RES-T5: a `<td>` outside a `<tr>` is ignored, without error |
| `results` | `parse_counterexample_file` default `sut_name` `"XXsutXX"` / `"SUT"` | RES-T6: the default is `sut` |
| `cli` | `run` does not pass `pattern_id`, `pattern_params` (2) | CLI-T1: every keyword reaches `build_command` |
| `cli` | timeout log: `mkdir(parents, exist_ok)` (6), `encoding` / `newline` (4) | CLI-T2: the timeout log creates its folders and is UTF-8 with LF |
| `cli` | `completed.stdout or ""` -> `"XXXX"` | CLI-T3: a `None` stdout/stderr is empty |
| `outcomes` | `" ".join(spec)` -> `"XX XX"` | OUT-T1: messages are joined by one space before `Line: <n>` (quirk) |
| `outcomes` | `txt + " " + error` -> `"XX XX"` | OUT-T2: the log and the error are joined by one space for rule 4 (quirk) |
| `outcomes` | `read_mutant_dir`: log `encoding=None` / dropped; `.scl` `encoding=None` / dropped, `errors=None` / dropped / `"XXreplaceXX"` / `"REPLACE"` (8) | OUT-T3: both are UTF-8 with replacement on any platform |
| `harness` | rule 3 `[A-Za-z_]` -> `[a-za-z_]` (no case flag on rule 3) | HAR-T1: `Speed : INT := 5;` is rewritten |
| `harness` | `_interface_variables`: `split(":=", 1)` -> `rsplit` | HAR-T2: the type ends at the first `:=` (`s : STRING := 'a:=b';` has type `STRING`) |

### Copied code: equivalent mutants, proposed to the author (not applied)

§9.0 allows no pragma or simplification in copied code. These 26 stay as survivors; the gate
passes with them (`plcverif` 95.24 %). For each, the author can choose an exclusion (a pragma plus
a row in `docs/mutation-exclusions.md`) or the simplification, as an approved change to the copy.

| # | Mutant(s) | Why no input can tell it apart | Proposal |
|---|---|---|---|
| P1 | `results.parse_verification_result`: the pattern spelled `result:` or `<TD ...RESULT:...<B>` (2) | the pattern is compiled with `re.IGNORECASE` | exclusion |
| P2 | `results.parse_counterexample_html`: `not beginnings or not endings or len(...) != len(...)` -> `not beginnings and not endings or ...` | when exactly one is empty, the lengths differ; when both are empty, both forms are true | simplification: `if not beginnings or len(beginnings) != len(endings):` |
| P3 | `results.parse_counterexample_html`: `rsplit(".", maxsplit=1)[-1]` -> no maxsplit, `maxsplit=2` (2) | the last segment is the same for every `maxsplit >= 1` and for `-1` | simplification: `variable.rpartition(".")[2]` |
| P4 | `results.parse_counterexample_file`: `pou_name=pou_name` -> `None` / dropped (2) | `pou_name` has no effect (contract: "accepted but has no effect") | simplification: do not pass it on (keep the parameter), or exclusion |
| P5 | `cli._text`: `decode("utf-8", ...)` -> `decode(errors=...)`, `"UTF-8"` (2) | `bytes.decode` defaults to UTF-8 whatever the locale; codec names are case-insensitive (exclusions 3 to 5) | simplification: `value.decode(errors="replace")`; its `errors` mutants stay killable by the contract's "with replacement". `_text` is the builder's own helper in the copied file. |
| P6 | `outcomes.classify`: `txt = cli_log_text or ""` -> `or "XXXX"` | none of the rules 3 to 6 matches `XXXX`, and the `cli_log_text is None` checks read the argument, not `txt` | exclusion |
| P7 | `outcomes.classify`: `detail = ""` -> `None`, `"XXXX"` (2) | `detail` is reassigned in rule 3 before it is returned, and every other return uses its own literal: a dead store | simplification: delete `detail = ""` |
| P8 | `outcomes.classify`: `" ".join(dash)` -> `"XX XX".join(dash)` | `\((\d+):\d+\)` has no space, so a match never spans a separator; the first match is the same | exclusion |
| P9 | `outcomes.classify`: `str(error or "")` -> `or "XXXX"` | the rule 4 pattern ends in `seconds`; `XXXX` can neither end nor complete a match | exclusion |
| P10 | `outcomes.classify`: `or [""]` -> `or ["XXXX"]` in rule 6 | rule 6 is reached only when the log contains `NumberFormatException`, so `findall` is never empty | simplification: `re.findall(...)[-1][:200]` |
| P11 | `outcomes.read_mutant_dir`: `encoding="UTF-8"` spelling for the log and the `.scl` files (2) | codec names are case-insensitive (exclusions 3 to 5) | exclusion |
| P12 | `harness`: `"INPUT"` / `"OUTPUT"` -> lower case in `export_comparison_sources` (2) | `_interface_variables` uses `(?is)`, so the section name matches in any case | exclusion |
| P13 | `harness.normalize_plcverif_source` rules 1 and 2: `[A-Za-z_]` -> `[a-za-z_]` / `[A-ZA-Z_]`, the name in lower case (4) | both are compiled with `re.IGNORECASE` | exclusion |
| P14 | `harness._interface_variables`: `split(":=", 1)` -> no maxsplit, `2` (2); `[A-Za-z_]` -> `[a-za-z_]` under `(?im)` (1) | `[0]` is the same for every `maxsplit`; the class is case-insensitive | exclusion, or simplification `partition(":=")[0]` (its `rpartition` mutant is killed by HAR-T2) |

**The builder's do-not-mutate idea for `plcverif/cli.py` (plan §6.3): not supported. Proposal:
do not add it.**
- `cli.py` has 15 survivors. 13 are killable without PLCverif: CLI-T1 to CLI-T3, with
  `subprocess.run` replaced, as the contract already describes.
- The other 2 are the `_text` spellings (P5).
- `plcverif/cli.py` has 100 % branch coverage from the clean-room tests, so nothing in it needs
  the real tool except the `subprocess.run` call. A do-not-mutate entry would drop about 100
  mutants that the tests kill today.
- This gate change was not applied.

### Gate changes for the author

- **Proposal, applied already: `docs/mutation-exclusions.md` row 13.** The builder put
  `# pragma: no mutate - json.dumps escapes non-ASCII: text is ASCII` on the `encoding=ENCODING`
  line of the `summary.json` write in `app/verify.py`, without a row in the exclusions file. The
  triager added row 13 (8c56292).
  - **Reason:** `json.dumps` with its default `ensure_ascii=True` writes only ASCII, even when
    the classifier details hold non-ASCII text. Every encoding Python can choose is an ASCII
    superset, so `encoding=None` and a dropped argument write the same bytes. This is the
    argument of rows 7 to 9.
  - The `newline="\n"` argument on the next line stays mutated and is tested
    (`test_the_summary_file`).
  - **The author decides whether the pragma and row 13 stay.** If they do not, the alternative
    is to drop the pragma and kill the two mutants with a test that makes the encoding matter.
    No such test is possible while the text is ASCII.
- **Tightening, applied: the `# pragma: no cover` on `plcverif/analyse.py` `CliTool.run` is
  removed.** The method is tested with `PlcverifCli` replaced.
- No threshold, snapshot or fixture was changed. No new pragma was added.

### Quirks recorded in the contracts (kept, copy-first)

- `plcverif.harness.md` rule 3, written down at the coordinator's request (6ed8ea1):
  - **(a)** A whitespace-only type or value counts as not empty: `x :  := 5;` gives `x :  ;`,
    `x : INT := ;` gives `x : INT;`. Only truly empty parts are refused: `x : INT :=;` and
    `x ::= 5;` are unchanged.
  - **(b)** The whitespace around `:=` may span line breaks, and the declaration is then joined
    into one line:
    - `x : INT :=\n5;` gives `x : INT;`, and `x : INT\n:= 5;` gives `x : INT;`;
    - in CRLF text, `\r\n` inside the declaration goes;
    - unchanged: `x : INT :=\n;` and `x :\n:= 5;`.
  - **(c)** A value is cut at its first `;`: `s : STRING := 'a;b';` gives `s : STRING;b';`. This
    is the latent bug that was already reported; it is now marked as a quirk.
- `plcverif.outcomes.md`:
  - OUT-T1: a `Line: <n>` number can come from two `Error:` messages joined by a space.
  - OUT-T2: the job-timeout message can be split between the log and the error.

### mutmut stale statistics (tooling note)

- The final gate run (below) left 3 survivors in the new `Selection.matches_status`
  (`stale_ok = None`, `or`, `not in`).
- `tests/unit/app/test_selection.py::test_status_filter` kills all three. I checked this by
  applying each mutant by hand.
- mutmut's incremental statistics had mapped the new method only to the tests that had changed
  (`test_verify.py`). They did not include the unchanged tests that reach it through
  `Selection.matches`.
- I moved the clone's stale `mutants/mutmut-stats.json` aside, so that mutmut collected fresh
  statistics, and reran `nox -s mutate -- app` (result below). No gate setting was touched.
- Recommendation (TODO candidate): `tools/mutate_wsl.sh` could drop the stats file when a
  function is new, or on every full run. As it stands, a method extracted from a tested one can
  look untested.

## Final gates

`uv run nox -s gates` on 00c809d (mutmut capped at 2 workers) exited 0 after 31 minutes:

```
1361 passed, 1 skipped, 2 xfailed in 68.20s      (the 2 xfails are the phase 3 / 4 contract marks)
Required test coverage of 90% reached. Total coverage: 99.42%

branch coverage per package (gate 95 %)
ok    config     100.00 %
ok    model      100.00 %
ok    analysis   100.00 %
ok    mutation   100.00 %
ok    plans      100.00 %
ok    app         99.92 %
ok    report     100.00 %
ok    plcverif   100.00 %
gate passed
ANTLR sync check OK (8 files, ANTLR 4.13.2)

mutation score per package (gate 85 %)
ok    config     100.00 % (killed 429)
ok    model      100.00 % (killed 1225)
ok    analysis   100.00 % (killed 68, timeout 1)
ok    mutation   100.00 % (killed 135)
ok    plans      100.00 % (killed 209)
ok    app         99.84 % (killed 1880, survived 3)   (stale mutmut statistics, see the Triage section)
ok    report     100.00 % (killed 185)
ok    plcverif    95.24 % (killed 1316, survived 66, timeout 6)
ok    platforms  100.00 % (killed 944, timeout 20)
gate passed
```

After fresh mutmut statistics (the stale `mutmut-stats.json` moved aside in the WSL clone),
`uv run nox -s mutate -- app` on 00c809d exited 0 after 6 minutes:

```
mutation score per package (gate 85 %)
ok    app        100.00 % (killed 1883)
gate passed
```

- Survivors left: 66, all in the copied `plcverif` modules (`cli` 15, `results` 22, `outcomes`
  18, `harness` 11).
  - 40 need the clean-room tests of the contract clauses RES-T1..6, CLI-T1..3, OUT-T1..3 and
    HAR-T1..2.
  - 26 are equivalent, proposals P1–P14 above.
  - Once the clean-room tests are in, `plcverif` should be at about 98 % (26 survivors out of
    about 1390 mutants).
- Mutation exclusions: 12 -> 13 rows. Row 13 is a proposal for the author (see "Gate changes for
  the author").
- Pragmas: none new. One `# pragma: no cover` was removed (`CliTool.run`).
- No threshold or snapshot was changed.
- Tests: 1336 -> 1361 passed (25 new tests and cases).
- Triage commits:
  - 6ed8ea1: harness quirks in the contract.
  - 5d57bc4: `config/env`.
  - 37d4023: codesys `declarations`.
  - c200106: `plcverif/analyse`.
  - 6ea59b3: `plcverif/sources`.
  - 960cbed: `app/verify` and `Selection.matches_status`.
  - 8c56292: exclusion row 13.
  - dfe8ad1, 00c809d: contract clauses.
  - This report.
- Review points for the checkpoint:
  - row 13;
  - P1–P14;
  - the do-not-mutate proposal (not supported);
  - the harness and outcomes quirks;
  - `Selection.matches_status`, a new public method in shared `app/selection.py`;
  - the `Resolver` note in `sources.py`: the declared name equals the asked identifier except
    for case. `_reachable` now relies on it.

## Review fixes

A read-only review of 35a6576 found four problems, all in code that was not copied. The builder
fixed them and wrote the tests (§6.0, expected values worked out by hand). The four copied
modules and the clean-room tester's test files are unchanged.

1. **HIGH: a target spelled in another case lost every result** (`app/verify.py` `_plans`,
   `plan_of`, `_plan_record`). A result names its target as the project spells it
   (`FB_Conveyor`), and the config may spell it differently (`fb_conveyor`). With `--emit-plan`
   this raised `KeyError` after every job had run, saved no analysis, and exited 4. Without
   `--emit-plan`, the counterexamples were dropped silently.
   - **Fix:** plans are grouped and keyed by the upper-case FB name. The written plan keeps the
     config spelling in its file name.
   - **Test:** `test_a_target_spelt_in_another_case_keeps_its_plan`. It uses the two-target sample
     with `fb = "fb_conveyor"` and `--emit-plan`. It expects 1 plan with 1 case and 12 rows, the
     path `.mt4plc/plans/fb_conveyor_plcverif_<short>.csv`, 12 analyses saved, and the 7
     counterexamples linked to the plan.
2. **MEDIUM: a false `equivalent` for a mutant PLCverif never saw.** The setup was a POU that
   the chosen target does not reach, for example a helper shared by A (listed first) and B that
   only B calls. The comparison was then the target against an unchanged copy of itself,
   PLCverif proved it `satisfied`, and that overrode a CoUnit kill.
   - **Fixes:**
     - `comparison_set` raises `SourceSetError` ("`<POU>` is not reached from the body of
       `<FB>`: PLCverif cannot judge mutant `<id>` on `<FB>`") whenever the mutated POU is not
       reachable. The mutant gets `source_generation_error` and never a verdict.
     - A new `reaches()` function supports the owner choice.
     - `_owner` picks the target whose FB is the POU, else the first owner whose FB reaches the
       POU, else the first owner (which is then refused).
     - Judging a shared helper on a single owner stays **provisional**, because it is the most
       reversible option. The TODO item now records the consequence and the options.
   - **Tests:**
     - `test_sources.py::test_a_mutant_in_a_pou_the_target_does_not_reach_is_refused` (this
       replaces the test that asserted the old behaviour), and `test_reaches`.
     - `test_verify.py::test_a_shared_helper_is_judged_on_an_owner_that_calls_it`: FB_Conveyor
       no longer calls Fn_Scale, so its mutants are judged on FB_Pump.
     - `test_verify.py::test_a_helper_no_owner_reaches_gets_no_verdict`: a single target,
       Fn_Scale is not called, so the result is `source_generation_error`, the status stays
       `never-run`, and no job is run.
3. **LOW: the dotenv parser misread two forms** (`config/env.py`).
   - **Fixes:**
     - A quoted value followed by `# comment` now loses its quotes and the comment. The parser
       takes the shortest quoted part that leaves only blanks or a comment after it.
     - A leading UTF-8 BOM is ignored.
     - No escape is decoded, unlike python-dotenv: a backslash in double quotes stays as
       written, which keeps Windows paths intact. This difference is documented in the module.
   - **Tests:** six new `parse_dotenv` cases, and
     `test_lookup_reads_a_file_with_a_byte_order_mark` (BOM, CRLF, quoted value, comment).
   - **Merge note:** phase 4 has its own `config/env.py`. The TODO item lists what this one
     handles.
4. **LOW: an error mid-run discarded the finished analyses.**
   - **Fixes:**
     - `Project.declarations()` is read once, before the first job. An unreadable declaration
       (`ConfigError`) therefore stops the command before any result exists.
     - A PLCverif that is missing or does not start (a non-timeout `PlcverifCliError`) stops the
       loop. The analyses already finished are saved, together with `summary.json`. The command
       then raises `ToolFailure` (exit 4): "PLCverif failed on mutant `<id>`: ...; the `<n>`
       mutants analysed before it are saved as `v<NNNN>`". If it fails on the first mutant, the
       message ends "nothing was analysed" and no empty analysis is recorded.
   - **Tests:**
     - `test_a_tool_failure_mid_run_keeps_the_finished_analyses`: fails on the 3rd job, leaving
       2 saved results and the exact message.
     - `test_a_tool_failure_on_the_first_mutant_saves_nothing`.
     - `test_declarations_are_read_before_any_job`.

**Also done:**
- **Contract test:** `tests/contract/test_platform_contract.py` now covers
  `Project.declarations()` on every platform.
  - On a project with a data type (fake: a `types.st` holding `TYPE T_Buffer`; codesys: R3's
    `oscat_delay_buf` alias), the declarations are those types, never a POU, and the same each
    time.
  - On the fake sample and R6, which have no data types, the result is `()`.
- **Staleness is not changed.** An analysis still records only the mutated POU's hash. Recording
  a hash of the whole source set needs a new session field and a `derive` that recomputes it, so
  it is not a small change. The TODO item now also covers target-FB mutants, which do not go
  stale when a called helper or a used TYPE changes.
- **Run log:** the reviewer's PLCverif run (run 4) is added.

**Commits:**
- e6924fd plcverif/sources
- ce5ddea app/verify
- 6f6bd20 config/env
- d2b042d contract test
- ea544d0 TODO
- this report

One pre-commit run of the unit-test hook failed once on a Hypothesis deadline in the tester's
`test_harness.py::test_harness_structure_invariant`: 400 ms against a 200 ms deadline, under load
from phase 3's WSL mutation run. The retry passed and nothing was skipped. The test is the
tester's, and I did not change it.

**Not rerun after these fixes:** `nox -s gates` and `nox -s mutate`, as asked (phase 3 was using
WSL). The mutation scores in "Final gates" are from before the fixes. The new code in
`app/verify.py`, `plcverif/sources.py` and `config/env.py` needs a mutation rerun.

`uv run nox -s tests` after the fixes (exit 0):

```
=========== 1419 passed, 1 skipped, 2 xfailed in 119.93s (0:01:59) ============
branch coverage per package (gate 95 %)
ok    config     100.00 %
ok    model      100.00 %
ok    analysis   100.00 %
ok    mutation   100.00 %
ok    plans      100.00 %
ok    app         99.92 %
ok    report     100.00 %
ok    plcverif   100.00 %
gate passed
```

## Merge with main (phase 3)

`git merge main` (no rebase) brought in `main` at 509beae (phase 3: plans, the Koziolek
reader and writer, `plan merge` by test case, the CoUnit renderer). The merge commit is 8ec106f.

**There were no textual conflicts.** Git merged `plans/plan.py`, `plans/__init__.py`, `cli/main.py`,
`TODO.md` and `tests/contract/test_platform_contract.py` on its own. Phase 5 never changed
`plans/`, `model/session.py` or `textfile.py`, and phase 3 made no change to
`docs/mutation-exclusions.md` or `app/__init__.py` on this side. Git committed the merge without
the trailer, so I amended the merge commit's message only; both parents are kept.

What I checked and changed after the merge:
- **The `--emit-plan` seam.** Phase 3 kept `plans.write_csv` / `plans.read_csv` as the plan's CSV
  writer and reader, so `app.verify.write_plan` already writes with phase 3's writer. No code
  change was needed.
  - A new test, `test_an_emitted_plan_reads_back_imports_and_renders`, checks the round trip:
    the emitted file read back with `read_csv` gives the same plan id, the plan's target is
    `FB_Conveyor` and every variable starts with `FB_Conveyor.`.
  - `plan import --origin plcverif:v0001` records it under the same id, path and target, and
    `plan render` renders it (fake platform).
- **The FB name.** Emitted plans already use the target FB's name, not `sut`. Phase 3's TODO item
  is ticked with this evidence.
  - Phase 3's checks of a plan's FB against `target.fb` all ignore case
    (`app/workspace.py`, `platforms/codesys/renderer.py`, `plans.merge`). So the case-mismatch
    fix in "Review fixes" also holds for rendering.
- **`docs/mutation-exclusions.md`.** Row 13 had a blank line in front of it, so it was not part of
  the table; the line is removed. It is marked as a proposal for the author. Phase 3 added no
  rows, so nothing was renumbered.

`uv run nox -s tests` on the merged code (exit 0):

```
============ 1897 passed, 1 skipped, 1 xfailed in 97.34s (0:01:37) ============
branch coverage per package (gate 95 %)
ok    config     100.00 %
ok    model      100.00 %
ok    analysis   100.00 %
ok    mutation   100.00 %
ok    plans      100.00 %
ok    app         99.92 %
ok    report     100.00 %
ok    plcverif   100.00 %
gate passed
```

The one remaining xfail is the phase 4 contract mark (`test_prepare_requires_a_check[codesys]`).
Phase 3's renderer xfail is gone.

## Final gates after the review fixes and the merge

The triager (Claude Opus 5.5) ran `MT4PLC_MUTATE_JOBS=2 WSLENV=MT4PLC_MUTATE_JOBS uv run nox -s gates` once on e6eed10. That commit
holds the clean-room tests for the triage clauses (35a6576), the builder's review fixes, and the
merge of `main` with phase 3. Before the run, the clone's `mutants/mutmut-stats.json` was moved
aside, so that mutmut collected fresh statistics. The run exited 0 after 41 minutes:

```
1897 passed, 1 skipped, 1 xfailed in 110.15s
Required test coverage of 90% reached. Total coverage: 99.49%

branch coverage per package (gate 95 %)
ok    config     100.00 %
ok    model      100.00 %
ok    analysis   100.00 %
ok    mutation   100.00 %
ok    plans      100.00 %
ok    app         99.92 %
ok    report     100.00 %
ok    plcverif   100.00 %
gate passed
ANTLR sync check OK (8 files, ANTLR 4.13.2)

mutate: rerunning 3 suspicious mutants once
mutation score per package (gate 85 %)
ok    config     100.00 % (killed 422)
ok    model      100.00 % (killed 1225)
ok    analysis   100.00 % (killed 68, timeout 1)
ok    mutation   100.00 % (killed 135)
ok    plans      100.00 % (killed 498, timeout 4)
ok    app         99.90 % (killed 1958, survived 2)
ok    report     100.00 % (killed 185)
ok    plcverif    98.14 % (killed 1364, survived 26, timeout 7)
ok    platforms   99.18 % (killed 1437, survived 12, timeout 20)
gate passed
```

### Survivors (40)

- **`app/verify._owner` (2, new code, review fix).** The first loop's `target.fb.upper()` was
  mutated to `lower()`, and `pou.upper()` to `pou.lower()`. Either way that loop never matches,
  and the second loop then picks the first owner that reaches the POU.
  - **Killed by a new test** (bca02dd,
    `test_a_target_fb_is_judged_on_its_own_target_before_an_owner_that_reaches_it`).
    FB_Conveyor (first in the config) lists FB_Pump as a helper and reaches it. FB_Pump's own
    mutants are still judged on the target spelt `fb_pump`.
  - The expected values come from `_owner`'s docstring.
  - Rerun: `uv run nox -s mutate -- app` on bca02dd exited 0, with
    `ok app 100.00 % (killed 1960)`.
- **Copied `plcverif` (26).** These are exactly the 26 equivalent mutants of proposals P1–P14
  above:

  | Module | Equivalent mutants |
  |---|---|
  | `results` | 7 |
  | `cli._text` | 2 |
  | `outcomes` | 8 |
  | `harness` | 9 |

  They stay as proposals for the author. **All 40 killable survivors of the first triage are now
  killed** by the clean-room tests of RES-T1..6, CLI-T1..3, OUT-T1..3 and HAR-T1..2. None of the
  40 is in the list.
- **Copied `platforms/codesys/counit.py` (12).** These are phase 3's equivalent mutants P1–P6
  (`sanitize_test_method_name` 5, `infer_type` 57–59, `format_iec_literal` 5, 61, 62, 95,
  `generate_test_method_st` 32, 33, `suite_fb_st` 7, 8). They are unchanged and stay as the
  author's proposals.
- No other new survivor. The merge's new mutants (plans, renderer, `textfile.long_path`) are all
  killed or timed out.
- mutmut reran the 3 suspicious mutants once, as designed, and none of them survived.

### Changes

- **Gate changes:** none. Row 13 of `docs/mutation-exclusions.md` remains a proposal for the
  author.
- No new pragma, exclusion, threshold or snapshot.
- No new contract clause: nothing new survives in the copied code.
- Commits: bca02dd (the `_owner` test) and this section.
