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
