# Phase 6: reports, verdicts scoped per target, `run --plan`

This work ran on branch `phase-6-reports`, created from `main` at 5cc00b1. It carries out plan §5
row 6 (reports) and the author's answers on shared POUs (2026-12-10: `--target` with scoped
verdicts, one hash over a PLCverif job's sources) and on `run --plan` (2026-12-11). **No CODESYS
runs were made**: everything runs on the fake platform or on recorded outputs. `nox -s mutate` was
not run (that is the triager's step). No file was copied from the old repo or the campaign, so
there are no new contracts; every new module has its tests here (plan §6.0).

## What was done

1. **Session schema 2** (`model/session.py`), with a migration from schema 1 (see "Schema change").
2. **Verdicts scoped per target** (`model/status.py`, `app/mutants.verdicts`). Each target that owns
   a mutant's POU has its own verdict; the overall verdict combines them (rule below, provisional).
   `--target` selects the scope for `run`, `verify plcverif`, `mutants list` and `report`
   (`--status` filters by the verdict in that scope). `mutants list --json` rows gain `by_target`.
3. **Staleness of analyses** (`app/jobs.py`, `plcverif/sources.source_set_hash`). An analysis result
   records its target and `sources_hash`, one hash over everything its PLCverif job was given (the
   target's original and mutant, every dependency with its file name, the renamed names). The
   status derivation builds the same job from the current sources and compares; a job that can no
   longer be built, or a schema 1 analysis, is stale.
4. **`verify plcverif --target FB`** (repeatable). It analyses the mutants that are live in the scope
   of the selected targets. Each mutant is analysed against one owner: the phase 5 owner rule (the
   target whose FB is the POU, else the first, in config order, that reaches it) applied to the
   selected owners in whose own scope the mutant is live. So a shared helper found equivalent for
   one target stays live overall while another target's tests see it live, and the next `verify`
   analyses it against that target.
5. **`run --plan <id|path>`** (author 2026-12-11). The plan is found as `plan render` finds it (file
   path, or id / id prefix of an imported plan; the lookup is now `app/plans.find_plan`). The plan's
   target is evaluated with the tests rendered from the plan, for this run only. Without `--target`
   only that target runs; with `--target` it must be among them, the others keep their tests. The
   plan's tests are checked first (`Runner.check` with the rendered suite, baseline on), in
   `app/run.check_override`; the record is cached in `session.plan_checks` per (sources, config,
   plan). Not compiling: exit 4; baseline failing: exit 3; neither is reused. The run records
   `plans` (target -> plan id, for every rendered suite) and `override` (the plan id). The "not
   available yet" message is gone. `app/check.py` and `Runner.check` are not changed.
6. **Reports** (`report/model.py`, `report/render.py`, `report/html.py`, `app/reporting.py`),
   schema `mt4plc.report/1` (`docs/schemas/report-1.schema.json`):
   - scores per project (each mutant's verdict in the report's scope) and per target (that target's
     own verdicts on the mutants it owns);
   - **tests and plans**: the score of every test FB and plan that evaluated a selected target,
     `run --plan` ones included, marked `configured` for the target's current tests; this is where
     plans are compared;
   - **line scores**: per source line, also per operator, with the line's text;
   - **kill matrix**: test x mutant (killed / evaluated by the test's FB and survived / not
     evaluated);
   - runs the verdicts come from, with their age; latest PLCverif analysis per mutant and target,
     and the outcome counts;
   - every mutant with its scope verdict, its per-target verdicts, plan cases, original and mutated
     line.
   Renderers: JSON (`report --json`), console text, and **HTML** (`report --html`, provisional: to
   stdout; one self-contained ASCII page, inline CSS, `<details>` per line, no scripts).
7. **Reference reports R1-R6** (`tests/unit/app/test_reference_reports.py`), from recorded data, no
   CODESYS (see "Reference reports").
8. **TODO.md**: the `run --plan` decision and the provisional overall rule under "Decided"
   (2026-12-11); the phase 3 `run --plan` item, the phase 5 shared-POU and staleness items and
   "Shared POUs across targets" checked off; a "Phase 6" block with the new questions.

## Schema change: `mt4plc.session/2`

| Where | Schema 1 | Schema 2 |
|---|---|---|
| run result | `status`, `evaluated_by`, `killing_tests` | the same, plus `by_target`: `[{target, status, test_fb, killing_tests}]` |
| run | `targets` (target -> test FB) | plus `plans` (target -> plan id) and `override` (plan id of `run --plan`, else null) |
| analysis result | `pou_hash` | `target`, `sources_hash` (`pou_hash` is dropped) |
| session | | `plan_checks` (checks of `run --plan` suites) |

**Migration (provisional, TODO.md "Phase 6"):** a schema 1 file is read and written back as schema 2
the next time the session is saved. Each run result is split per target: one part per evaluating
test FB, mapped to its target through the run's `targets`; a part is dead if one of the result's
killing tests is qualified by its test FB, else live; a compile error stays a compile error for
every part. A test FB no recorded target names gets target `null` (counts for every target).
Schema 1 analyses get target `null` and no sources hash: they count for every target and are
always stale. The other choice, refusing old sessions, was not taken (most reversible: nothing is
lost, and the migration is one function).

## Status rules (`model/status.py` docstring; provisional where marked)

- **A target's verdict**: its part of the latest run that evaluated the mutant with that target's
  tests, `run --plan` runs left out (provisional); overridden by an `equivalent` outcome of the
  latest analysis against that target; else `never-run`.
- **Overall** (provisional, TODO.md "Decided" 2026-12-11): dead if any target is dead; else live
  if any is live; else compile_error if any; else equivalent if all are; else never-run. A dead
  verdict is stale only if every dead target verdict is stale; any other if any is stale.
- Exclusion overrides all; obsolete overrides exclusion. Scope: the configured owners (filtered by
  `--target`); a mutant no configured target owns is judged by the targets in its history.
- Stale run verdict: the mutated POU, the target FB or the evaluating test FB changed, or the
  target is now evaluated by another test FB (not for `run --plan` verdicts).

## Interfaces changed

| Interface | Change |
|---|---|
| `model.session` | `SCHEMA = "mt4plc.session/2"`; `TargetResult`; `MutantResult.by_target`, `for_target`; `split_by_target`, `qualified_by`; `RunRecord.plans`, `override`, `tests_of`, `overridden`; `AnalysisResult.target`, `sources_hash`, `is_for` (no `pou_hash`); `Session.plan_checks`, `with_plan_check` |
| `model.status` | `derive(session, mutant, current, targets, *, obsolete)` with `Current(hashes, test_fbs, sources_hash)`; `target_verdict`, `combine`, `verdict_of_tests`, `recorded_tests`, `history_targets`, `analysis_id`; `Verdict` gains `target`, `plan`, `analysis`, `targets` |
| `plcverif.sources` | `source_set_hash(SourceSet)` |
| `app.jobs` (new) | `resolver`, `comparison`, `JOB_ERRORS`, `JobHashes` (moved out of `app/verify.py`) |
| `app.mutants` | `current_state`; `verdicts(ws, session, targets=(), current=None)`; `source_lines` public; `MutantRow.to_json` adds `by_target` |
| `app.plans` | `find_plan(ws, session, plan) -> (TestPlan, path, Target)` |
| `app.run` | `RunOutcome.override`; `check_override`; `run(..., plan=...)` works |
| `app.verify` | `verify_plcverif(..., targets=())` |
| `report` | `REPORT_SCHEMA = "mt4plc.report/1"`; `Report` gains `generated_at`, `scope`, `tests`, `runs`, `lines`, `sources`, `kill_matrix`, `plcverif`; `MutantEntry` gains `analyses`, `source`, `mutated`; `TestsEntry`, `RunInfo`, `AnalysisInfo`, `LineScore`, `SourceView`, `KillMatrix`; `report_to_html`, `target_verdict_to_json` |
| CLI | `report --html` works; `run --plan PLAN` help; `verify plcverif --target FB` |

`Runner.check`, `app/check.py` and the platforms are not changed (phase 4b works there).

## Tests changed (expected values changed by the new rules)

| Test | Change | Why |
|---|---|---|
| `test_usecases.py::test_rechecking_one_target_keeps_the_other_verdicts` | Fn_Scale's mutants after `run --target FB_Conveyor`: overall **dead** (was live); live in FB_Conveyor's scope, from r0002 | scoped verdicts (author 2026-12-10): FB_Pump's kill from r0001 stands |
| `test_usecases.py::test_report_scores` | FB_Conveyor: 4 dead, 2 live, 2 compile_error (was score 1.0) | a target is scored on its own verdicts; TS_Conveyor does not kill Fn_Scale's mutants |
| `test_usecases.py` two `run --plan` "not available" tests | removed | replaced by `test_run_plan.py` |
| `test_usecases.py`, `test_workspace.py` | schema string `/2`, `plan_checks` key | schema 2 |
| `test_verify.py` | `pou_hash` -> `target`, `sources_hash`; monkeypatches point at `app.jobs` | analyses record the job hash; the job builder moved |
| `test_cli.py` | the two "later phases" cases replaced by real `run --plan`, `report --html`, `verify --target` tests; report header has `targets: all` | features done |
| `test_json_shapes.py` | `by_target` in mutant rows, `override` in run outcomes | new keys |
| `tests/unit/report/test_report.py` | rewritten for report /1 | new model |
| `tests/support.mark_live` | its run result has one part with target `null` (counts for every target) | schema 2 results |
| `e2e/test_pipeline.py` | FB_Conveyor's score 4/6 (was 1.0); time fields masked; an HTML snapshot | as above |

New test files: `tests/unit/app/test_jobs.py`, `test_run_plan.py`, `test_verify_scope.py`,
`test_reporting.py`, `test_reference_reports.py`, `tests/unit/plcverif/test_source_set_hash.py`,
`tests/unit/report/test_report_schema.py` (a small JSON Schema validator: no new dependency).
Expected values are worked out by hand from the fake platform's kill rule, the fixtures'
`expected.toml` and the recorded outputs; the plan id `sha256:807e84cf...` is the one the accepted
e2e snapshot recorded for the same plan text.

## Reference reports (no CODESYS)

The phase 4 acceptance sessions were not kept, so each reference session is built from recorded
data in `tests/unit/app/test_reference_reports.py`:

- the mutants are mt4plc's own (`mutants generate`), after a passed check record of the current
  sources that stands in for `mt4plc check`;
- R1-R5: one run with the campaign's verdict per mutant (`expected.toml` status; the campaign kept
  no killing-test names) and the campaign's exclusions (R4: 4, R5: 8, with their reasons);
- R1: one PLCverif analysis with the campaign's outcomes (16 `equivalent`, the other 39 live a
  `counterexample`), each with its job's sources hash now;
- R6: the recorded xUnit report of the first real R6 run
  (`tests/fixtures/codesys_outputs/counit_r6_run_all.xml`) evaluated by `codesys/outcomes.evaluate`,
  plus B9's compile error; then the expected.toml scenario "recheck --target FB_Valve" as a second
  run of TS_Valve alone, evaluated from the same report.

Checked against `expected.toml`: R1 26 dead / 55 live (32.1 %), with the analysis 26 / 39 / 16
equivalent (40.0 %); R2 24/1 (96.0 %); R3 10/13 (43.48 %); R4 16/9, 4 excluded (64.0 %); R5 10/1,
8 excluded (90.91 %); R6 22 dead, 6 live, 1 compile_error, each target's own counts and every
killing test in the kill matrix. Scenario: C3 (`m_0a43bd53`) stays dead overall (r0001, killed by
`TS_Pump.Test_LowDemand`) and is live in FB_Valve's scope (r0002); every other FB_Valve verdict is
as in the first run. R1: editing the target makes all 81 verdicts stale, equivalents included.

## Snapshots for review

All new or changed; please open the HTML files in a browser.

| Snapshot | Content |
|---|---|
| `tests/e2e/__snapshots__/test_pipeline.ambr` `test_pipeline_without_a_plan[json]`, `[text]` | report /1 of the sample project (changed: new keys, per-target scores, line scores, tests and plans, run ages; time fields masked) |
| `tests/e2e/__snapshots__/test_pipeline.ambr` `test_pipeline_with_a_plan[json]`, `[text]` | the same with FB_Conveyor's plan |
| `tests/e2e/__snapshots__/test_pipeline/test_pipeline_without_a_plan[html].html` | **new**: the HTML report of the sample project |
| `tests/unit/app/__snapshots__/test_reference_reports.ambr` | **new**: console reports of R1-R5 (campaign), R1 with PLCverif, R6, R6 FB_Valve scope after the recheck |
| `tests/unit/app/__snapshots__/test_reference_reports/test_r1_report_with_the_plcverif_analysis[html].html` | **new**: HTML report of R1 with the PLCverif outcomes |
| `tests/unit/app/__snapshots__/test_reference_reports/test_r6_report[html].html` | **new**: HTML report of R6 (shared helper Fn_Clamp, METHOD and PROPERTY, a compile error) |

## Provisional decisions (TODO.md "Phase 6" and "Decided")

1. Old sessions are **migrated** to schema 2, not refused.
2. The **overall verdict** rule over several targets (Decided 2026-12-11, provisional).
3. `run --plan` verdicts are **not the target's own** verdicts; they are compared in the report.
4. `run --plan` target rule (only the plan's target without `--target`; usage error if `--target`
   leaves it out); the override check is cached in `plan_checks`.
5. `report --html` writes to stdout; `--json` wins over `--html`.
6. A target's report score uses its own verdicts; the project score, line scores and the kill
   matrix use the combined verdict in scope.
7. Report run ages are coarse in text and HTML (`<1 min`, `12 min`, `5 h`, `3 d`).

## Open questions (TODO.md "Phase 6")

- A stale `equivalent` verdict cannot be refreshed: `verify` takes live mutants only, and the stale
  equivalent is not live. Recommendation: verify also takes stale equivalents in scope.
- `split_by_target` records a `dead` result without killing tests as live per target (no runner
  does that today).
- On codesys, `run --plan`'s check of a new plan is one more CODESYS job (not phase 4b's
  one-harness `check`); `app/run.check_override` is the one place to adapt after the 4b merge.

## Gates

No threshold, pragma, exclusion row or accepted snapshot was loosened. Two `# pragma: allowlist
secret - plan id` comments mark plan-id hex strings in `tests/unit/report/test_report.py` for
detect-secrets (false positives, not credentials).

## Commits

| Commit | What |
|---|---|
| d12b6b7 | schema 2 and migration, scoped verdicts, `run --plan`, `verify --target`, report /1 and HTML, with their tests and the e2e snapshots. One commit: the model, app and report changes depend on each other, and the pre-commit unit tests need them together |
| 5d3e4cb | `docs/schemas/report-1.schema.json` and its validator test |
| 362a7b8 | reference reports R1-R6 (snapshots) |
| 55c45ed | `app/reporting` edge-case tests |
| a2e8027 | TODO.md |
| (this) | this report |

## `nox -s tests`

Run on a2e8027 (the code is unchanged since), Windows, 2026-12-11:

```
Required test coverage of 90% reached. Total coverage: 99.22%
--------------------------- snapshot report summary ---------------------------
20 snapshots passed.
=========================== short test summary info ===========================
SKIPPED [1] tests\unit\app\test_runlock.py:289: an open file cannot be removed on Windows
SKIPPED [1] tests\unit\platforms\codesys\test_layout.py:879: elsewhere the path is returned as it is
SKIPPED [1] tests\unit\platforms\codesys\test_scriptengine_triage.py:549: the POSIX stand-in
SKIPPED [1] tests\unit\platforms\codesys\test_scriptengine_triage.py:554: the POSIX stand-in
========== 3720 passed, 4 skipped, 1 deselected in 281.52s (0:04:41) ==========
branch coverage per package (gate 95 %)
ok    config      99.52 %
ok    model       99.85 %
ok    analysis   100.00 %
ok    mutation   100.00 %
ok    plans      100.00 %
ok    app         99.86 %
ok    report      98.84 %
ok    plcverif   100.00 %
ok    core       100.00 %
gate passed
nox > Session tests was successful in 5 minutes.
```

Coverage lines of the changed files: `app/reporting.py` 99 %, `app/run.py` 99 %, `model/status.py`
99 %, `report/html.py` 98 %, `report/render.py` 99 %, all others of this phase 100 %.

## CODESYS runs

None (phase 6 runs no CODESYS).

## Code review (round 2, 2026-12-11)

Three findings, each fixed with a test that fails on the old code. This was checked by running the
new tests against the previous `app/run.py` and `app/reporting.py`: all 8 new test cases failed.

| Finding | Fix | Tests |
|---|---|---|
| `app/run.py`: `run --plan` ended in a bare `StopIteration` when several `--target` and the filters left no mutant of the plan's target (`--pou` of another target's POU, or `--status live` with the plan target's mutants all dead) | Nothing is run, exit 0, with the log line `no selected mutant is owned by <FB>, the target of the plan; nothing to run`, also under `--dry-run`. The other targets' mutants are not run either: the run exists for the plan. This uses the same exit as an empty selection. It is added to the provisional `run --plan` rule (TODO.md "Phase 6") and the module docstring | `test_run_plan.py::test_run_plan_without_a_mutant_of_the_plans_target_runs_nothing[False, True]`, `::test_run_plan_when_the_status_filter_leaves_no_mutant_of_the_plans_target` |
| `app/reporting.py` `_analyses`: a schema 1 analysis (target `None`) stayed listed after a later analysis against a target, so `outcome_counts` counted the mutant twice | A later analysis (in scope) drops the older target-less entry, as the docstring says | `test_reporting.py::test_a_schema_1_analysis_is_superseded_by_a_later_one_against_a_target` (a session written as schema 1 and migrated on read) |
| `app/reporting.py` `_sources`: lines were numbered with `str.splitlines()`, which also splits at FF, VT, FS/GS/RS, NEL, U+2028, U+2029 and a lone CR, while mutant lines count LF only | Split at `"\n"` and remove one trailing `"\r"`, as `model.source.line_at` does | `test_reporting.py::test_source_lines_are_numbered_as_mutant_lines_are[FF, U+2028, NEL, CR]` |

No snapshot changed: none of the recorded sources holds such a character, and no snapshot has a
schema 1 analysis.

| Commit | What |
|---|---|
| c61ad0e | `run --plan` with no mutant of the plan's target |
| ac38f30 | `_analyses` and `_sources` |
| (this) | this section |

### `nox -s tests` after the code review

Run on ac38f30, Windows, 2026-12-11:

```
Required test coverage of 90% reached. Total coverage: 99.22%
20 snapshots passed.
========== 3728 passed, 4 skipped, 1 deselected in 282.03s (0:04:42) ==========
branch coverage per package (gate 95 %)
ok    config      99.52 %
ok    model       99.85 %
ok    analysis   100.00 %
ok    mutation   100.00 %
ok    plans      100.00 %
ok    app         99.87 %
ok    report      98.84 %
ok    plcverif   100.00 %
ok    core       100.00 %
gate passed
nox > Session tests was successful in 5 minutes.
```

## Mutation gate (triager)

`nox -s mutate -- model app report plcverif` in WSL, one job (`MT4PLC_MUTATE_JOBS=1`), after the
phase 4b triager's run had ended (no mutmut or pytest process was alive in WSL when each run
started). The phase 6 diff touches `model`, `app`, `report` and `plcverif` (`sources.py`); `cli`
is not mutated (plan §6.3). Fresh clone `~/mt4plc-mutate/phase-6-reports` (no stale
`mutmut-stats.json`; run 3 reused run 2's cache, which mutmut 3.10 resets for the edited
functions and for the functions the changed test files cover). Logs: `build/mutate-phase6-run<n>.log`;
survivors and their diffs: `build/survivors-run<n>.txt`, `build/survivors-run<n>-diffs.txt`
(git-ignored). No CODESYS run.

### Runs

1. **a5ac8e6**: mutmut's stats run failed: `tests/unit/report/test_report_schema.py` reads
   `docs/schemas/report-1.schema.json`, which mutmut did not copy into `mutants/`. Fix
   **259d87f**: `also_copy = ["docs/schemas"]` in `[tool.mutmut]` (no test, threshold or
   selection changed).
2. **259d87f**: passed, 2 hours; 84 survivors.

   ```text
   ok    model       99.28 % (killed 1643, survived 12, timeout 1)
   ok    app         98.75 % (killed 2452, survived 31)
   ok    report      96.49 % (killed 1044, survived 38)
   ok    plcverif    99.83 % (killed 1695, survived 3, timeout 18)
   gate passed
   ```

3. **7fd435c**: passed, 1 hour.

   ```text
   mutation score per package (gate 85 %)
   ok    model       99.88 % (killed 1654, survived 2)
         survivor mt4plc.model.status.x_target_verdict__mutmut_54: survived
         survivor mt4plc.model.status.x_combine__mutmut_57: survived
   ok    app        100.00 % (killed 2488)
   ok    report      99.91 % (killed 1072, survived 1)
         survivor mt4plc.report.html.x_report_to_html__mutmut_35: survived
   ok    plcverif    99.83 % (killed 1695, survived 3, timeout 18)
         survivor mt4plc.plcverif.outcomes.x_classify__mutmut_75: survived
         survivor mt4plc.plcverif.harness.xǁVerifExporterǁexport_comparison_sources__mutmut_7: survived
         survivor mt4plc.plcverif.harness.xǁVerifExporterǁexport_comparison_sources__mutmut_14: survived
   gate passed
   ```

### Run 2's 84 survivors

The 3 `plcverif` survivors are phase 5b's survivors left on purpose (P8, P12; `phase-5b.md`), not
phase 6 code. Of the other 81, every expected value below is worked out by hand. Mutant numbers are
those of run 2.

| Where | Mutants | What was done |
|---|---|---|
| `session.split_by_target`: the part of a result without evaluating test FBs | its `killing_tests` dropped | **Test** `test_split_by_target_without_evaluating_test_fbs_keeps_the_kills` |
| `session._analysis_from_json`: `sources_hash=None if v1 else ...` | always read | **Test**: `test_schema_1_ignores_schema_2_fields` now gives the schema 1 result a `sources_hash` and expects `None` (a schema 1 analysis is always stale) |
| `status.target_verdict`: `evaluated_by=() if part.test_fb is None else ...` | always `(part.test_fb,)` | **Test**: `test_results_without_a_target_are_read_when_nothing_else_names_one` expects `evaluated_by == ()` |
| `status.target_verdict`: `plan=None if part.target is None else ...` (54) | always `run.plans.get(part.target)` | **Equivalent, left** (below) |
| `status.combine`: `order.get(r, -1)` (57) | `-2` | **Equivalent, left** (below) |
| `status.history_targets` | `setdefault(None, ...)` (2), `and` -> `or`, `.lower()` (2) | **Tests** `test_history_targets_lists_each_target_once_in_first_seen_order` (two run targets, two analysis targets, an analysis of other mutants, a schema 1 analysis) and `test_history_targets_fold_names_with_upper_as_target_lookups_do` (`FB_Maß` / `FB_MASS`, see TODO.md) |
| `status.derive`: `run_order` dropped | `combine(verdicts, )` | **Test** `test_derive_names_the_latest_run_of_the_deciding_verdicts` (FB_A's kill in r1, FB_B's in r2: r2) |
| `status.recorded_tests` | `.lower()` | **Test** `test_recorded_tests_fold_target_names_with_upper` |
| `run._plan`: the early `_Planned(check, (), (), (), session, note)` | `check`, `plans`, `session` -> `None` (3) | Equivalent: never read when nothing is chosen. **Simplified**: the run --plan case empties `chosen` and `involved` and sets the note; one `return` |
| `run.check_override`: `session.with_plan_check(record)` | `with_plan_check(None)` | Equivalent: `run` only compared the returned session by identity. **Simplified**: it returns `(record, new)` |
| `run.check_override`: stage name, `baseline=True`, `started_at`, `source_hash` | `None`, dropped (3) | **Test** `test_the_check_of_a_plan_is_a_stage_with_the_baseline_and_is_recorded` (a runner whose default is no baseline, and whose record has another source hash) |
| `run._require_override_ok` | `"XX; XX"`, `"XXno detailsXX"`, `"NO DETAILS"` | **Test** `test_a_failed_plan_check_gives_its_messages[two messages, none]` |
| `run._override`: `', '.join(selection.targets)` | `'XX, XX'` | **Test** `test_run_plan_names_every_target_it_was_not_among` |
| `run.run`: `_nothing_run(..., override=override_id)` under the lock | `override=None` | **Test** `test_run_plan_when_the_selection_is_gone_under_the_run_lock` (every mutant excluded between the two selections) |
| `run._plan`, `verify._select`, `reporting.report`: `verdicts(...)` | `targets` dropped (2); `current` `None` / dropped (2) | The two `current` mutants were equivalent (`verdicts` computed the same `current_state` again). **Simplified**: `verdicts(ws, session, targets, current)` takes both explicitly; each caller computes `current_state` once. **Tests** for the scope: `test_status_selects_by_the_verdict_in_the_scope_of_the_targets` (`run --target FB_Conveyor --status live` selects Fn_Scale's mutants, dead overall) and `test_verify_target_takes_a_mutant_live_in_its_scope_though_dead_overall` |
| `jobs.JobHashes.__init__`: `self._declarations = ()` | `None` | Equivalent: overwritten before it is read. **Simplified**: one lazy `(resolver, declarations)` pair |
| `jobs.JobHashes.__call__` | `.lower()` in the cache key | **Test** `test_hashes_are_kept_per_target_name_folded_with_upper` |
| `reporting.report`, `reporting._tests`: the score mode | `None` (2) | **Test** `test_tests_scores_leave_stale_verdicts_out_in_current_mode` (FB_Pump changed after a run: TS_Pump's 6 verdicts are stale) |
| `reporting._tests`: `verdict_of_tests(..., tests, ...)` | `None` | **Test** `test_the_report_scores_a_plan_on_the_runs_of_the_plan` |
| `reporting._tests`: `plan is not None or tests.startswith("sha256:")` | `and`, `"XXsha256:XX"`, `"SHA256:"` | **Test** `test_a_plan_without_a_session_record_is_still_a_plan` |
| `reporting._analyses` | `break` (2), `key = None` (2), `.lower()`, `pop(None)` | **Tests** `test_the_latest_analysis_per_target_in_the_order_of_the_latest_analyses`, `test_analysis_targets_are_folded_with_upper` |
| `model.KillMatrix.cell` | `rpartition`, `.get(test_fb, None)`, `.get(test_fb)` | **Test** `test_kill_matrix_cell_takes_the_test_fb_before_the_first_dot` |
| `model.kill_matrix` | `and` -> `or`, `break` | **Test** `test_kill_matrix_columns_are_the_mutants_with_a_run_verdict_or_an_evaluator` |
| `model.line_scores`, `model.build_report`: the score mode per operator / per target | `None` (2) | **Tests**: `test_line_scores_group_the_mutants_of_a_line` checks the operators in current mode; `test_build_report_scores_targets_in_the_reports_mode` |
| `model.build_report`: `generated_at: str = ""` | `"XXXX"` | **Test** `test_build_report_without_a_time_has_an_empty_one` |
| `render.format_age`: `int(seconds // MINUTE)` (and `HOUR`, `DAY`) | `/` (3) | Equivalent: for an integer divisor `d` with `2**k <= d < 2**(k+1)`, a positive `s/d` is never rounded up across an integer (the gap below the next integer is at least `2**k / d > 1/2` of its spacing), so the truncated quotients agree. **Simplified**: `int(seconds) // MINUTE`; the `/` mutant now prints `12.0 min` and is killed by the existing cases |
| `render.describe_tests`, `render.report_to_text`: the `":"` and `", "` joins | `"XX:XX"`, `"XX, XX"` | **Tests**: `test_describe_tests` (two origin values), `test_report_text_names_every_target_of_the_scope` |
| `html._e`: `quote=True` | `None`, dropped, `False` | Dropped is equivalent (`html.escape` quotes by default). **Simplified**: `escape(str(text))`; the other two are gone with the argument |
| `html._sources`: `line.file == ... and (line.pou, line.child) == ...` | `or` | **Simplified**: one comparison of `(file, pou, child)`; its `!=` is killed by the snapshots |
| `html.report_to_html`: `.decode("ascii")` | `"ASCII"` | Equivalent (codec names are case-insensitive). **Simplified**: `.decode()`: the bytes are ASCII, UTF-8 decodes them alike |
| `html.report_to_html`: `encode("ascii", "xmlcharrefreplace")` | errors dropped, `"XX...XX"`, upper-case | **Test** `test_the_page_is_ascii_with_other_characters_as_references` (`'Größe'`) |
| `html._status`, `html._scores`, `html._analyses`, `html._header` | the stale class (3), the last-known note (3), the analyses' `", "` and `"*"`, the header's scope and runs (8) | **Tests** in the new `tests/unit/report/test_report_html.py` |

### Survivors left on purpose (equivalent, no pragma)

| Where | Mutant | Why no input can tell it apart | Why no pragma |
|---|---|---|---|
| `model/status.py` `target_verdict`, `plan=None if part.target is None else run.plans.get(part.target)` | `... if (part.target is None) and False else ...` | With `part.target is None`, `run.plans.get(None)` is `None`: a run's `plans` maps target FB names (strings, `_str_map` on read, `suite_plans` on write) to plan ids, so `None` is never a key. | The line also holds the killable `is not None` and `plan=None` mutants. |
| `model/status.py` `combine`, `order.get(r, -1)` | `-2` | The default ranks a run id that is not in `run_order`. Any negative value ranks it below every recorded run (indexes from 0) and equal to every other unknown one, so `max` picks the same run. (`derive` passes every run of the session, so it never happens there.) | The line also holds the `max`, `if runs` and `run_id` mutants, which tests kill. |
| `report/html.py` `report_to_html`, `page.encode("ascii", ...)` | `"ASCII"` | Codec names are case-insensitive (`codecs.lookup`), as exclusion rows 3-5. | The same call's error-handler mutants are killed by `test_the_page_is_ascii_with_other_characters_as_references`. |

Plus phase 5b's three in `plcverif` (P8, P12).

### Exclusions, pragmas, snapshots

No pragma and no `docs/mutation-exclusions.md` row was added or changed; no threshold changed. No
snapshot changed (the four simplifications of `report/` leave every HTML and text snapshot as it
was). `pyproject.toml` `[tool.mutmut]` gains `also_copy = ["docs/schemas"]` (run 1).

### For the author

- Five tests use the non-ASCII names `FB_Maß` / `FB_MASS` to kill `.upper()` -> `.lower()`
  mutants (TODO.md "Phase 6", "Case-folding tests with non-ASCII target names").
- `app.run.check_override` now returns `(record, new)`; `app.mutants.verdicts` takes `targets`
  and `current` explicitly. Phase 4b's merge touches `app/run.py` (TODO.md: `check_override` is
  where the codesys check of a plan is adapted).

### Commits (triager)

| Commit | What |
|---|---|
| 259d87f | mutmut copies `docs/schemas` |
| fbdc3d0 | tests for `model` |
| bcee8b3 | `app` simplifications |
| a01d6b9 | tests for `app` |
| e8f221d | `report` simplifications |
| 7fd435c | tests for `report` |
| (this) | TODO.md item and this section |

### `nox -s tests` after the triage

Run on 7fd435c, Windows, 2026-12-11:

```
Required test coverage of 90% reached. Total coverage: 99.31%
20 snapshots passed.
========== 3757 passed, 4 skipped, 1 deselected in 278.04s (0:04:38) ==========
branch coverage per package (gate 95 %)
ok    config      99.52 %
ok    model      100.00 %
ok    analysis   100.00 %
ok    mutation   100.00 %
ok    plans      100.00 %
ok    app         99.86 %
ok    report     100.00 %
ok    plcverif   100.00 %
ok    core       100.00 %
gate passed
nox > Session tests was successful in 5 minutes.
```

`nox -s gates` (every package, `platforms` included) was not run: the brief asked for the phase 6
packages, and a full `platforms` run takes about 3 hours on one job.

## Merge with main (phase 4b, 2026-12-12)

`git merge main` (main at 7c7e890, phase 4b merged) into `phase-6-reports` at 2afca87. No rebase.

### Conflicts and how they were resolved

| File | Phase 6 side | Phase 4b side | Resolution |
| --- | --- | --- | --- |
| `src/mt4plc/app/run.py` (imports) | `covers` from `app.check` | `require_timeout` from `app.check` | both imported |
| `src/mt4plc/app/run.py` (`run()`) | `run --plan` implemented | stub `run --plan is not available yet`, then `require_timeout(timeout_s)` | stub dropped, `require_timeout` kept as the first step |
| `src/mt4plc/app/verify.py` | `_select(..., resolver(ws.project), targets)` (`--target`, `app.jobs.resolver`) | `ws.platform.refuse_unsupported(ws.project)` first, then `_select(..., _resolver(...))` | `refuse_unsupported` first, then the phase 6 `_select` with `targets` |
| `src/mt4plc/cli/main.py` (`run` parser) | `--plan PLAN` with its help | `--timeout` with its help | the phase 6 `--plan` and the phase 4b `--timeout` |
| `TODO.md` ("Decided") | the 2026-12-11 `run --plan` and overall-verdict entries | the 2026-12-10/11 phase 4b answers | both texts, the phase 6 entries first |

Merged without conflict: `pyproject.toml`, `tests/unit/app/test_usecases.py`,
`tests/unit/app/test_verify.py`, `tests/unit/cli/test_cli.py` and the phase 4b files.

### Adaptation to phase 4b's `Runner.check`

`Runner.check` is now `check(suites, project, *, baseline, timeout_s)`: one harness for the given
suites, a baseline that faults on the PLC is `baseline_ok = False` (exit 3), and `timeout_s` bounds
the baseline run. `app/run.check_override` is the one caller to adapt:

- it calls `runner.check((suite,), ws.project, baseline=True, timeout_s=timeout_s)`: one harness
  holding the plan's suite only (provisional, new TODO.md item "`run --plan`: what the plan check
  builds": the other targets' configured suites are covered by the project's `check`, and the cache
  key (sources, config, plan) stays exact);
- `timeout_s` is a required keyword, and `run` passes its `--timeout` (none: `None`, the platform's
  default);
- a faulting plan baseline goes through the existing `_require_override_ok`: `BaselineFailed`
  (exit 3) with the runner's message, nothing recorded as a run, the failed check kept and not reused.

The triager's `(record, new)` return and `verdicts` without defaults were kept as they are.

### Tests

- `tests/unit/app/test_run_plan.py`: the two fake runners (`_with_check`, the stage test) moved to
  the new signature; `_with_runner` helper; `_AskedRunner` records (baseline, (target, test FB) per
  suite, timeout), with defaults (no baseline, 99 s) that differ from what `run --plan` must pass.
- New `test_the_plan_check_is_one_harness_of_the_plans_suite_with_the_run_timeout`: `run --plan
  --timeout 12.5` with FB_Conveyor and FB_Pump asks one check of `((FB_Conveyor, TS_FB_Conveyor_807e84cf),)`
  with the baseline and 12.5 s; the run then evaluates both targets (FB_Pump with `TS_Pump`).
  Fails on the pre-adaptation code (old signature; the timeout was not passed).
- `test_the_check_of_a_plan_is_a_stage_with_the_baseline_and_is_recorded` now also asserts the
  timeout `None` without `--timeout` (not the fake's 99.0).
- New `test_a_plan_baseline_that_faults_on_the_plc_is_a_failed_baseline`: a runner fault message
  in a failed plan baseline gives `BaselineFailed`, exit 3, with that message, and no run.

Expected values worked out by hand from the selection and the fake runner; none taken from a run.

### Snapshots

No snapshot changed (20 passed, none updated).

### `nox -s tests` after the merge

Run on the merge, Windows, 2026-12-12 (no CODESYS, no mutate):

```
Required test coverage of 90% reached. Total coverage: 99.42%
20 snapshots passed.
========== 4115 passed, 4 skipped, 2 deselected in 326.76s (0:05:26) ==========
branch coverage per package (gate 95 %)
ok    config      99.52 %
ok    model      100.00 %
ok    analysis   100.00 %
ok    mutation   100.00 %
ok    plans      100.00 %
ok    app         99.86 %
ok    report     100.00 %
ok    plcverif   100.00 %
ok    core       100.00 %
gate passed
nox > Session tests was successful in 6 minutes.
```

No CODESYS runs.
