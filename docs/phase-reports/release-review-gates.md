# Release review: gates

Branch `release-review-gates`, from `main` at f2b6864. Triager: Claude Opus 5.5. No CODESYS run.

**The plan's full `nox -s gates` mutation run was not done** (author decision, 2026-12-13). The
author asked for a mutation run of only what changed since each package's last full run, with
cached WSL results reused. The release evidence per package is therefore the score of its last
full run, listed below.

**This is not the plan's full run.** The rerun list holds **1821 mutants**, all in `platforms`,
more than the limit set for this task (about 1500). The coordinator chose option 2 (below): the
1731 kills of 00b724e stand, because the mutants are the same code; only the **90 mutants that
survived at 00b724e** were rerun. Result: **55 killed, 35 survived**, every one of the 35 an
equivalent argued in an earlier report. New `platforms` figure: **97.04 %** by the requested
arithmetic, **98.13 %** per mutant (see "New `platforms` figure").

## Last full run per package

A "full run" here is a mutation run that decided every mutant of the package (`nox -s mutate` or
`nox -s gates` with the package named). The targeted runs of `checkpoint6-gates.md` and
`fix-drain-flake.md` are not full runs; they are subtracted below.

| Package | Last full run | Commit | Score | Counts |
|---|---|---|---:|---|
| `config` | phase 4, run 5 (`nox -s gates`) | 911fc8f | 100.00 % | killed 492 |
| `model` | phase 6, run 3 (`nox -s mutate -- model app report plcverif`) | 7fd435c | 99.88 % | killed 1654, survived 2 |
| `analysis` | phase 4, run 5 | 911fc8f | 100.00 % | killed 68, timeout 1 |
| `mutation` | phase 4, run 5 | 911fc8f | 100.00 % | killed 135 |
| `plans` | phase 4, run 5 | 911fc8f | 100.00 % | killed 497, timeout 5 |
| `app` | `mutate-app-after-phase6.md` | d377e3c | 100.00 % | killed 2457 |
| `report` | phase 6, run 3 | 7fd435c | 99.91 % | killed 1072, survived 1 |
| `plcverif` | phase 6, run 3 | 7fd435c | 99.83 % | killed 1695, survived 3, timeout 18 |
| `core` | phase 4b, round 2, run 2 | 00b724e | 100.00 % | killed 14 |
| `platforms` | phase 4b, round 2, run 2 | 00b724e | 96.42 % | killed 5895, survived 220, timeout 30 |

Notes:

- Phase 4 run 5 (911fc8f) is later than phase 5's last gates run (e6eed10), and its branch held
  phase 5. Phase 4 runs 6 and 7 did not finish (6) or ran `platforms` only (7).
- `plcverif` also ran at 00b724e (phase 4b, 99.82 %), on the 4b branch, where `sources.py` did not
  yet hold the phase 6 change. 7fd435c and 00b724e are on parallel branches; `main`'s `plcverif`
  sources equal 7fd435c's exactly (`git diff 7fd435c main -- src/mt4plc/plcverif` is empty), so
  7fd435c is the evidence.

## Changed functions since each last full run

Found with `git diff <run commit> main -- <package>` and a per-function comparison of the two
trees (function text, and AST without positions; script in the session scratchpad, not
committed). "Format" means the text changed but the AST did not.

### `config` (since 911fc8f)

| Function | Change | Covered by |
|---|---|---|
| `load.parse_config` | pragma comment removed (row 5) | checkpoint6-gates, f0b85a2 |

### `mutation` (since 911fc8f)

| Function | Change | Covered by |
|---|---|---|
| `ids.identity_key` | pragma comments removed (rows 1, 2) | checkpoint6-gates, f0b85a2 |
| `ids.mutant_id` | pragma comment removed (row 3) | checkpoint6-gates, f0b85a2 |

### `model` (since 7fd435c)

| Function | Change | Covered by |
|---|---|---|
| `source.sha256_text` | pragma comment removed (row 4) | checkpoint6-gates, f0b85a2 |

### `app` (since d377e3c)

| Function | Change | Covered by |
|---|---|---|
| `check.init` | pragma comment removed (row 10) | checkpoint6-gates, f0b85a2 |
| `workspace.Workspace.save_session` | pragma comments removed (rows 6, 7) | checkpoint6-gates, f0b85a2 |
| `workspace.Workspace.save_rendered` | pragma comment removed (row 8) | checkpoint6-gates, f0b85a2 |
| `verify._select`, `verify_plcverif`; new `_own`, `_is`, `_wanted`; `_live_for` removed | code (4027b22, f0b85a2) | checkpoint6-gates ran all of `app/verify.py` at f0b85a2 |

`app` has not changed since f0b85a2.

### `analysis`, `plans`, `report`, `plcverif`, `core`

No source change since the last full run. **Rerun list empty.**

### `platforms` (since 00b724e)

Three commits touch it: 6ca19d7 (`ruff format` of the 8 copied CODESYS modules, "formatting
only"), d36684e (pragmas of rows 53-55 removed) and c393bf3 (the `_Drain` fix).

| Module | Function | Change | Covered by |
|---|---|---|---|
| `harness` | `_copy_library_cache` | format; pragma block removed (row 53) | checkpoint6-gates, f0b85a2 |
| `scriptengine` | `_kill_tree` | pragma block removed (row 54) | checkpoint6-gates, f0b85a2 |
| `lock` | `_try_lock`, `_unlock` | pragma comments removed (row 55) | checkpoint6-gates, f0b85a2 |
| `materializer` | `Codesys4Materializer._read_reusable_manifest` | format | checkpoint6-gates, f0b85a2 |
| `scriptengine` | `_Drain.__init__`, `_Drain._read`, `_Drain.collect` | code (c393bf3) | fix-drain-flake, 8d49c67 |
| `scriptengine` | `Codesys35Adapter._run_script` | unchanged (run there anyway) | fix-drain-flake, 8d49c67 |
| `c4cli` | `Codesys4Cli.compile` | format | **not covered** |
| `conversion` | `_declaration_end`, `convert_source_file` | format | **not covered** |
| `harness` | `_children_for`, `_find_source`, `_ignore_generated_directories`, `_interface_variables`, `_mutated_source`, `_rename_pou_declaration`, `_rename_variable_references`, `_write_interface_from_pou`, `_write_pou_copy`, `generate_native_artifacts`, `write_runner` | format | **not covered** |
| `layout` | `_device_metadata`, `_infer_folder_path`, `_resolve_project_root`, `_task_groups`, `discover_codesys4_project` | format | **not covered** |
| `materializer` | `Codesys4Materializer._source_hash`, `.materialize`, `.prepare` | format | **not covered** |
| `plcservice` | `PlcService._command`, `.get_codesys_service_status`, `.restart_codesys_control_service` | format | **not covered** |
| `results` | `CoUnitResultParser.parse_xunit_report`, `.parse_xunit_statuses` | format | **not covered** |

The module docstrings of `harness` and `scriptengine` changed too; mutmut does not mutate
module-level code.

## Rerun list

Only `platforms` has a rerun list: the 27 functions that `ruff format` changed and no later
targeted run covered. Mutant counts are from mutmut's generation at `main`'s sources (the
`~/mt4plc-mutate/fix-drain-flake` cache, made at 8d49c67, whose `src/` and `tests/` equal
`main`'s). All 1821 are `not checked` in that cache. The last column is the result of the same
function's mutants at 00b724e (`~/mt4plc-mutate/phase-4b-codesys`, results of 2026-12-12 08:36,
mutants generated at 1094d96, whose `src/` equals 00b724e's).

| Module | Function | Mutants | At 00b724e |
|---|---|---:|---|
| `c4cli` | `Codesys4Cli.compile` | 141 | 129 killed, 12 survived |
| `conversion` | `_declaration_end` | 11 | 10 killed, 1 survived |
| `conversion` | `convert_source_file` | 190 | 188 killed, 2 survived |
| `harness` | `_children_for` | 1 | 1 killed |
| `harness` | `_find_source` | 8 | 8 killed |
| `harness` | `_ignore_generated_directories` | 1 | 1 killed |
| `harness` | `_interface_variables` | 27 | 24 killed, 3 survived |
| `harness` | `_mutated_source` | 85 | 82 killed, 3 survived |
| `harness` | `_rename_pou_declaration` | 14 | 14 killed |
| `harness` | `_rename_variable_references` | 24 | 24 killed |
| `harness` | `_write_interface_from_pou` | 99 | 84 killed, 15 survived |
| `harness` | `_write_pou_copy` | 140 | 143 then: 139 killed, 4 survived |
| `harness` | `generate_native_artifacts` | 280 | 274 killed, 6 survived |
| `harness` | `write_runner` | 110 | 108 killed, 2 survived |
| `layout` | `_device_metadata` | 49 | 48 killed, 1 survived |
| `layout` | `_infer_folder_path` | 10 | 10 killed |
| `layout` | `_resolve_project_root` | 13 | 13 killed |
| `layout` | `_task_groups` | 156 | 153 killed, 3 survived |
| `layout` | `discover_codesys4_project` | 74 | 73 killed, 1 survived |
| `materializer` | `Codesys4Materializer._source_hash` | 24 | 24 killed |
| `materializer` | `Codesys4Materializer.materialize` | 95 | 91 killed, 4 survived |
| `materializer` | `Codesys4Materializer.prepare` | 58 | 58 killed |
| `plcservice` | `PlcService._command` | 17 | 6 killed, 11 survived |
| `plcservice` | `PlcService.get_codesys_service_status` | 34 | 26 killed, 8 survived |
| `plcservice` | `PlcService.restart_codesys_control_service` | 100 | 87 killed, 13 survived |
| `results` | `CoUnitResultParser.parse_xunit_report` | 3 | 3 killed |
| `results` | `CoUnitResultParser.parse_xunit_statuses` | 57 | 56 killed, 1 survived |
| | **Total** | **1821** | **1731 killed, 90 survived** (of the 1821 matching ones) |

The globs, one per row, are of the form
`mt4plc.platforms.codesys.harness.x__write_pou_copy__mutmut_*` and
`mt4plc.platforms.codesys.c4cli.xǁCodesys4Cliǁcompile__mutmut_*`.

### The mutants are the same code as at 00b724e

I compared the generated mutant functions of the two caches (AST of each `__mutmut_<n>` function,
positions ignored):

- 26 of the 27 functions: the same number of mutants, and mutant `n` is the same code in both.
- `_write_pou_copy`: 143 mutants then, 140 now. Each of the 140 is the same code as one of the old
  ones. The 3 old ones with no counterpart (105, 106, 107) were killed. `ruff format` joined the
  implicit concatenation `"METHOD Call\nVAR_INPUT\nEND_VAR\n\n" f"{call_body or ''}\nEND_METHOD\n"`
  into one f-string (the same value), so the mutants of the separate plain literal are gone and
  mutmut numbers the rest from there on differently.

So the 1821 mutants were all decided at 00b724e: 1731 killed, 90 survived. What changed since is
the test suite. Under `tests/unit/platforms/`, no test function was removed since 00b724e; the
checkpoint 3 clean-room tests (`test_*_triage_checkpoint3.py`) and `test_plcservice.py` only
added tests. The lines removed are timeouts in `scriptengine` tests, outside these functions.
The 2 tests dropped at checkpoint 6 for `platforms` (S-U6 item 6 and M-U2's read half) were
added after 00b724e and dropped again; their functions were rerun at f0b85a2 and 8d49c67.

## Decision taken: option 2

Three options were put to the coordinator: run all 1821; keep the 1731 kills of 00b724e and rerun
only the 90 survivors; or run nothing more. The coordinator chose **option 2** (2026-12-13): the
author's decision was "changed only", and the comparison above shows the 1821 mutants are the
same code as at 00b724e, so their 1731 kills stand. Since then, tests were only added, or changed
in modules that later runs covered. The kills are not rechecked against today's tests; that is
the weak point of this option, and why it is not a full run.

## Rerun of the 90 (2026-12-13)

How it was run, as `tools/mutate_wsl.sh` does, with the tree brought in by `tar` because the
worktree guard refuses `git fetch` in WSL:

1. `git archive` of fff0778 (this branch: `main` plus this report; `src/` and `tests/` equal
   `main`'s);
2. a new clone `~/mt4plc-mutate/release-review-gates`: `mutants/` copied from
   `~/mt4plc-mutate/fix-drain-flake`, then the tar extracted;
3. `uv sync --frozen --group mutation`; `tools/gates.py fresh-stats mutants` (4124 tests
   forgotten, so every test was traced again);
4. `prlimit --core=1:1 mutmut run --max-children 1` with the 90 names, exact (the old names mapped
   to today's by mutant code: the same numbers, except `_write_pou_copy` 115 and 118, now 112 and
   115);
5. `tools/gates.py suspicious` and one rerun of those once: it named the 17 known `_Drain` /
   `_run_script` suspicious mutants from the copied cache, which stayed suspicious;
6. `mutmut results --all true`.

No mutmut or pytest process was alive in WSL before the run. One job; 934 s in all (11:04 to
11:19). No CODESYS run.

### Result: 55 killed, 35 survived

| Module | Survived at 00b724e | Killed now | Still survive |
|---|---:|---:|---:|
| `c4cli` | 12 | 2 | 10 |
| `conversion` | 3 | 0 | 3 |
| `harness` | 33 | 21 | 12 |
| `layout` | 5 | 2 | 3 |
| `materializer` | 4 | 2 | 2 |
| `plcservice` | 32 | 28 | 4 |
| `results` | 1 | 0 | 1 |
| **Total** | **90** | **55** | **35** |

The 55 killed are the mutants of the clauses written for the clean-room tester since 00b724e:
H-U8, H-U9, H-U10 (`harness`), L-U5 (`layout`), C-U1 (`c4cli`), the write half of M-U2
(`materializer`; `cleanup-checkpoint3.md`), and P-V1, P-V2, P-V4, P-V5, P-V6 (`plcservice`;
`phase-4b.md`). Also killed: `restart_codesys_control_service` 16 and 61 (`"SC.EXE"`), which
phase 4b listed as equivalent; a later test pins the program name's spelling.

### The 35 survivors: all argued as equivalent before

No new survivor; each was argued in an earlier report (copied code: no pragma, no row, as
before). Diffs checked with `mutmut show`.

| Mutants | Change | Argument |
|---|---|---|
| `conversion.convert_source_file` 38, 63; `_declaration_end` 8 | pattern lower-cased | `(?i)`: case does not matter. `cleanup-checkpoint3.md`, "Survivors left on purpose" (`conversion`) |
| `c4cli.compile` 36, 43, 49 | `text=None`/dropped/`False` | `encoding` is given, so the pipes are text anyway. `cleanup-checkpoint3.md`, "Copied code, equivalent" |
| `c4cli.compile` 40, 47 | `check=None`/dropped | the default is `False`. Same place |
| `c4cli.compile` 64, 66 | `"\n"` also when one stream is empty | only an empty line at one end; the patterns match whole non-empty lines. Same place |
| `c4cli.compile` 101, 102 | `Build complete` pattern lower/upper-cased | the call passes `re.IGNORECASE`. `cleanup-checkpoint3.md`, "Survivors left on purpose" (`c4cli`) |
| `c4cli.compile` 103 | `has_error = None` | only tested for truth. Same place |
| `harness.generate_native_artifacts` 219, 220 | shadow-suite header pattern lower/upper-cased | the call passes `re.IGNORECASE`. Same place (`harness`) |
| `harness._interface_variables` 7 | pattern lower-cased | `(?i)`. Same place |
| `harness._interface_variables` 13, 16 | `split(":=")`, `split(":=", 2)` | element 0 is the same for any maxsplit. Same place |
| `harness._mutated_source` 34 | `found = None` | only tested for truth. Same place |
| `harness._write_interface_from_pou` 33, 36, 47, 50; `_write_pou_copy` 112, 115 (115, 118 at 00b724e) | `encoding=None`/dropped | fixed ASCII text; every encoding Python picks is an ASCII superset. `cleanup-checkpoint3.md`, "Copied code, equivalent" |
| `layout.discover_codesys4_project` 6 | `rglob(None)` | adds the root, which the name filter drops. `cleanup-checkpoint3.md`, "Survivors left on purpose" (`layout`) |
| `layout._task_groups` 139, 141 | `watchdogEnable` default `None`/dropped | under `bool(...)`, the same as `False`. Same place |
| `materializer.materialize` 78, 81 | `encoding=None`/dropped | `json.dumps` output, which escapes non-ASCII. `cleanup-checkpoint3.md`, "Copied code, equivalent" |
| `results.parse_xunit_statuses` 20 | `classname` default `"XXXX"` | neither suite pattern matches it; the name is used for nothing else. Same place |
| `plcservice._command` 5, 10 | `check=None`/dropped | the default is `False`, tested only for truth. `phase-4b.md`, `plcservice.py` equivalents |
| `plcservice.get_codesys_service_status` 11 | `"SC.EXE"` | Windows looks up program names without regard to case. Same place |
| `plcservice.restart_codesys_control_service` 33 | `stopped = None` | read only as `not stopped`; still holds with P-4b4 (`phase-4b.md`, round 2) |

No new contract clause, no new pragma, no new exclusion row.

**Possible follow-up, not done:** `get_codesys_service_status` 11 is the same `"SC.EXE"` change
that a later test now kills in `restart_codesys_control_service` (16 and 61). If the clean-room
tests pin the spelling there, the same could be done for the status query; that is a choice for
the author (it pins text, not behaviour), so it stays a survivor left on purpose.

## New `platforms` figure

**This is not the plan's full run.** Two ways of counting, both from recorded results:

**As requested (00b724e plus today's rerun).** At 00b724e: 5895 killed + 30 timeout = 5925
detected of 6145. Today's rerun turns 55 survivors into kills:

- 5925 + 55 = 5980 detected of 6145 = **97.31 %**;
- the 17 suspicious `_Drain` / `_run_script` mutants were killed at 00b724e and are suspicious
  now (`fix-drain-flake.md`); `tools/gates.py` counts suspicious as undetected, so they belong in
  the count: 5980 - 17 = 5963 of 6145 = **97.04 %**.

**Per mutant (cross-check).** Today's mutant set (6218 `platforms` mutants at `main`), each with
its latest recorded result: 608 from today's clone (this rerun plus the targeted runs at f0b85a2
and 8d49c67 in its cache), 5593 from 00b724e (the same name, or for `_write_pou_copy` the same
code), and the 17 `_kill_tree` mutants that the removed row-54 pragma added, killed at f0b85a2
(`checkpoint6-gates.md`; their cache entries were reset by the later test changes, and
`_kill_tree` has not changed since):

- killed 6076, timeout 26, survived 99, suspicious 17;
- (6076 + 26) / 6218 = 6102 / 6218 = **98.13 %**.

It is higher than the requested arithmetic because the targeted runs also killed mutants that
survived at 00b724e (66 `_run_script` survivors, `fix-drain-flake.md`) and added killed mutants
(the removed pragmas). The 116 undetected: `scriptengine` 30 survived + 17 suspicious, `harness`
25, `c4cli` 10, `layout` 7, `results` 7, `conversion` 4, `counit` 4, `plcservice` 4,
`materializer` 3, `project` 2, `base`, `outcomes`, `runner` 1 each. Every one comes from a run
whose report triaged it (an argued equivalent, or a clause for the clean-room tester, such as
S-U11 and S-U12); outside the 90, I did not recheck which of those clauses have tests by now.

The release table uses the lower figure, **97.04 %**.

## Release table

| Package | Evidence | Score | Gate | Result |
|---|---|---:|---:|---|
| `config` | 911fc8f, full; changed function rerun at f0b85a2 | 100.00 % | 85 % | pass |
| `model` | 7fd435c, full; changed function rerun at f0b85a2 | 99.88 % | 85 % | pass |
| `analysis` | 911fc8f, full; unchanged since | 100.00 % | 85 % | pass |
| `mutation` | 911fc8f, full; changed functions rerun at f0b85a2 | 100.00 % | 85 % | pass |
| `plans` | 911fc8f, full; unchanged since | 100.00 % | 85 % | pass |
| `app` | d377e3c, full; changed functions rerun at f0b85a2 | 100.00 % | 85 % | pass |
| `report` | 7fd435c, full; unchanged since | 99.91 % | 85 % | pass |
| `plcverif` | 7fd435c, full; unchanged since | 99.83 % | 85 % | pass |
| `core` | 00b724e, full; unchanged since | 100.00 % | 85 % | pass |
| `platforms` | 00b724e, full (96.42 %); changed functions rerun at f0b85a2 and 8d49c67; of the 1821 format-only mutants, the 1731 kills kept (same code) and the 90 survivors rerun today (55 killed); 17 suspicious counted as undetected | 97.04 % | 85 % | pass |

The targeted reruns left survivors that are already triaged and listed in their reports
(checkpoint6-gates: 17; fix-drain-flake: 19 survived, 17 suspicious). The known open items stay
open: the 17 suspicious `_Drain` mutants and clauses S-U11 and S-U12 (`TODO.md`).

## ANTLR sync check

`python tools/antlr_sync.py` at f2b6864 (the step `nox -s gates` runs; Python 3.12):

```text
ANTLR sync check OK (8 files, ANTLR 4.13.2)
```

## `nox -s tests` on `main`

Run by the coordinator on `main` (log `build/release-review/nox-tests.log` in the main checkout,
not committed): **4192 passed, 4 skipped**, 2 deselected, 20 snapshots passed; total coverage
99.42 % (gate 90 %).

```text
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
```

## Gate changes

None. No threshold, pragma, exclusion row, snapshot or `do_not_mutate` entry was changed. No new
survivor, no new contract clause, no new `TODO.md` item. The 35 survivors of the rerun stay
survivors left on purpose, with the arguments cited above.

## For the author

1. This is not the plan's full run. The `platforms` figure keeps the 1731 kills of 00b724e
   without rechecking them, on the argument that the mutant code is the same (see "The mutants
   are the same code as at 00b724e").
2. `platforms`: 97.04 % (requested arithmetic) or 98.13 % (per mutant); gate 85 %.
3. `get_codesys_service_status` 11 (`"SC.EXE"`) could be killed like 16 and 61 by pinning the
   spelling; left as an equivalent.

## CODESYS runs

None.
