# Gate clean-up after checkpoint 3 (work package B)

Branch `cleanup-checkpoint3`, from main `bdec3aa`. Author's decisions of 2026-12-10 (TODO.md).
No CODESYS run was made. The mutation gate was not run (as instructed); equivalence arguments
were checked with a static comparison of mutmut's mutant lists before and after each edit (no
tests run), under WSL.

## 1. counit P1-P6 (commit bbd127f)

| # | Treatment |
|---|---|
| P1 `encode("utf-8")` | pragma, row 50 |
| P3 default of `target_type or ""` | pragma on `no_type = ""` (own statement), row 51 (narrowed after the first commit: it hides only `"XXXX"`; `or` -> `and` stays in the run) |
| P4 hex pattern | pragma, row 52 |
| P2 dead `isdigit` branch in `infer_type` | simplification of the copy |
| P5 `elif val_str.startswith('"')` | simplification |
| P6 `state_suffix = f"_{state_name}" if state_name != "none" else ""` | simplification (both places) |

Noted in `counit.py`'s docstring ("Changes after checkpoint 3") and in `docs/contracts/counit.md`
("Checkpoint 3 clean-up": no behaviour change, no new clauses).

## 2. Gate covers the top-level modules

`core` entry (`textfile.py`, `errors.py`) in `noxfile.py`, `tools/gates.py`, `tools/mutate_wsl.sh`
and the coverage gate; `tests/tools/test_gates.py` extended. Survivors found by reasoning:
`ENCODING_SIG = "utf-8-sig"` added to `textfile.py` with a test in `tests/unit/test_textfile.py`.
The mutation gate was not run.

## 3. Equivalent mutants in the copied modules

Pragmas, each with a row in `docs/mutation-exclusions.md` (rows 50-80; the gaps 14-19 and 20-49 are
the other packages' ranges):

- 53, 54 `c4cli.py`; 55-59 `conversion.py`; 60-70 `harness.py` (71 is the robocopy block);
  72-75 `layout.py`; 76-79 `scriptengine.py`; 80 `lock.py`.
- Not a pragma, a module constant: every `encoding="utf-8"` / `"utf-8-sig"` / `.encode("utf-8")` in
  `harness.py`, `layout.py`, `materializer.py`, `c4cli.py`, `scriptengine.py` now uses
  `mt4plc.textfile.ENCODING` / `ENCODING_SIG` (mutmut does not mutate module level; precedent in
  `mutation-exclusions.md` "Not a pragma: the ENCODING constant"). **This deviates from "pragmas"**:
  a pragma on those lines would also have hidden `encoding=None` and the dropped argument, which
  H-T1 kills. Same values; `scriptengine.py`'s `"utf-8" in line` and the coding header text are left.
- `results.py`: the five `tag.rsplit("}", 1)[-1]` are one helper `_local_name` written
  `tag.rpartition("}")[2]`. A pragma on the `rsplit` form would have hidden killable mutants
  (`rsplit(None, 1)`, `[+1]`); with `rpartition` every mutant is killable by a namespaced or an
  un-namespaced tag and **no pragma or row is needed**. Behaviour is the same (a tag has at most
  one `}`, verified for ElementTree).

Simplifications of copied code (no behaviour change, existing tests pass):
- `harness.py` `_rename_in_bodies`: `in_section = True` (was `not stripped.startswith("END_VAR")`,
  always true there). Clause H-U7.
- `layout.py` `_infer_parent_object_name`: the trailing `if ...: continue` removed. Clause L-U3.

### Equivalents not pragma'd (survivors stay in the run)
- `harness._mutated_source` 26/27, `c4cli` `text`/`check`/66/68 and the `results` classname/detail/
  message defaults: I could not argue that no input distinguishes them, so no pragma and no row.

### Collateral (disclosed)
mutmut hides every mutant of a node that contains a pragma line. Where a killable sibling is hidden
the row says so under "Collateral" (e.g. `False -> True` next to a hidden `= None`, `re.search(None,
...)` and the dropped pattern argument next to the regex-case mutants, `lstrip(None)`,
`read1(None)`). Counts of mutants removed from the run (static, excluding encoding names):
layout 19, conversion 25, harness 128 (47 of them the robocopy block), c4cli 48 (41 are the deleted
classifier), scriptengine 46, lock 16, counit 43 (before this package's later edits).

## 4. Windows-only branches

Rows 71 (harness robocopy block, `# pragma: no mutate block`), 79 (scriptengine `taskkill`
block) and 80 (lock `msvcrt` calls): "runs only on Windows; mutmut runs in WSL", each naming the
Windows test that covers it (`test_robocopy_exit_codes` and the H-T15 tests; the `taskkill` tests in
`test_scriptengine.py`; `test_real_os_lock_excludes_a_second_holder`). Patching the module's `os`
for the tests of copied code is stated as clause H-U6 and in the reworded L-T2; I wrote no tests
for copied code.

## 5. c4-cli classifier deleted

`c4cli.classify_mutant_build_errors`, `_MUTANT_ID`, `_ERROR_MESSAGE` removed; the classifier tests
(`TestClassify`, the two Hypothesis tests, `TestClassifyDocumentedRules`, the `lines` helper and
unused imports) removed from `test_c4cli.py`; the contract section and interface line removed,
note added under "Checkpoint 3 clean-up" (clause group C-U: no clauses, the deletion is stated).

## 6. `MUT_RUNNER` FIND quirk

`harness.write_runner` emits `IF RIGHT(stResults.TestSuiteResults[i].Name, <n>) = '<instance>' THEN`
via `_suite_name_is` (`<n>` = len of the instance). Clause **H-U1**. Contract quirk paragraph and
example text updated. **The compiled effect is not verified** (needs R6 in phase 4b): TODO item added.

**Snapshot / pinned-text changes** (no `.ambr` snapshots exist for this): 
- `tests/unit/platforms/codesys/test_harness_triage.py`: 7 expected state-12 lines
  (`FIND(...) > 0` -> `RIGHT(..., n) = '...'`, n = 18 for `fbTestSuiteReal_T<k>`, 25 for
  `fbTestSuiteMutant_m_<2 chars>_T<k>`, 31 for `fbTestSuiteMutant_m_00000001_T1`).
- `tests/unit/platforms/codesys/test_harness.py`: `test_suites_are_matched_by_a_find_on_the_instance_name`
  renamed `..._by_the_end_of_their_name`; pattern now `RIGHT(..., <18|19|19>) = '...' THEN` for
  T1/T10/T11, and asserts there is no `FIND(`. Minimal edits to existing clean-room tests that
  pinned the removed text; I wrote no new tests for copied code.

## 7. Open points of the triage clauses

Written as found: H-U2 (`<body>`), H-U3 (path form of H-T14), H-U4 (repeated header in a comment),
H-U5 (renaming touches a comment line before the header), L-U2 (reason text for a non-int interval),
L-T2 example reworded (module `os` replaced by a SimpleNamespace), L-T3 line updated.

**L-T3 mixed paths: fixed**, as a change beyond §9.0: clause **L-U1**. `layout._validate_unique_object_files`
stores `source_file.relative_path` instead of `.path`, so both files are named relative to the project
root. Small, one line, existing tests (which only pinned the second path and the suffix of the first)
pass. The clean-room tester should tighten `assert_same_parent` to equality.

## Changes beyond §9.0 (list)
1. H-U1 `MUT_RUNNER` state 12 (harness).
2. L-U1 "same parent" message paths (layout).
3. Deletion of `classify_mutant_build_errors` (c4cli).
4. `_local_name` helper in `results.py` (no behaviour change).
5. Encoding constants in five copied modules (no behaviour change).
6. Simplifications: harness line 450, layout dead branch (no behaviour change); counit P2/P5/P6.

## Contract clauses added
- harness: H-U1 .. H-U7; layout: L-U1 .. L-U4; c4cli: note (C-U, no clauses); conversion V-U1,
  materializer M-U1, results R-U1, scriptengine S-U1 (all "no behaviour change"); counit: section
  without clauses.

## TODO.md
Checked off: top-level gate scope, classifier, open points in the triage clauses. Added: the
state-12 compile check. Not touched: "Gate scope questions" (plcservice, `ruff format`, `ToolBackend`
are other packages / later commits).

## Provisional / open
- Collateral hides (see rows); the author may prefer to leave those siblings visible.
- H-U1 compile check (TODO).
- `ruff format` of the copied modules: not done (own commit later).

## `nox -s tests`

(output below)

```
9 snapshots passed.
=========================== short test summary info ===========================
SKIPPED [1] tests\unit\app\test_runlock.py:289: an open file cannot be removed on Windows
SKIPPED [1] tests\unit\platforms\codesys\test_layout.py:879: elsewhere the path is returned as it is
SKIPPED [1] tests\unit\platforms\codesys\test_scriptengine_triage.py:549: the POSIX stand-in
SKIPPED [1] tests\unit\platforms\codesys\test_scriptengine_triage.py:554: the POSIX stand-in
========== 3362 passed, 4 skipped, 1 deselected in 527.30s (0:08:47) ==========
nox > python tools/gates.py coverage '<USERPROFILE>\Egyetem\mt4plc\.claude\worktrees\agent-abd59c5b61a3f86d4\build\coverage.json' --min 95 config model analysis mutation plans app report plcverif core
branch coverage per package (gate 95 %)
ok    config      99.52 %
ok    model      100.00 %
ok    analysis   100.00 %
ok    mutation   100.00 %
ok    plans      100.00 %
ok    app         99.92 %
ok    report     100.00 %
ok    plcverif   100.00 %
ok    core       100.00 %
gate passed
nox > Session tests was successful in 9 minutes.
exit=0
```

Run on Windows (9 minutes), after all edits of this package except this report.
