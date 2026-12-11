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
