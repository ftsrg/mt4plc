# Phase 1: skeleton, extension point, test tooling

Branch `phase-1-skeleton` (worktree), from `main` at `62605fb`. Builder agent. No CODESYS, c4-cli or
PLC runs were made in this phase (none were needed): the CODESYS run log is empty.

## What was built

| Area | Where | Notes |
|---|---|---|
| Project setup | `pyproject.toml`, `uv.lock` | package `mt4plc`, src layout, `requires-python = ">=3.12,<3.13"`, console script `mt4plc = mt4plc.cli.main:entry`, hatchling |
| ANTLR | `src/mt4plc/analysis/grammar/st.g4`, `src/mt4plc/analysis/generated/`, `tools/antlr_sync.py` | grammar copied unchanged from the old repo (pin `89cd961`); parser generated with ANTLR 4.13.2; header is `# Generated from st.g4 by ANTLR 4.13.2` (no personal path); the sync check regenerates and compares |
| Layout (§3.7) | `src/mt4plc/{config,model,analysis,mutation,plans,platforms,app,report,plcverif,cli}` | `plcverif/` is an empty package for phase 5 |
| Extension point (§3.2) | `platforms/base.py`, `platforms/codesys/__init__.py` | protocols, `PLATFORMS` / `PLANNED`; CODESYS registered with its settings schema; its reader, renderer and runner raise `NotImplementedError` naming their phase |
| Model and session | `model/` | `SourceRef`, `PouSource`, `PouInterface`, `Mutant`, `MutantStatus`, session schema `mt4plc.session/1`, status derivation with `stale` |
| Config (§3.1) | `config/` | schema, rules 1 to 6 (rule 3's CODESYS part waits for phase 2, see open questions) |
| fake platform | `tests/platforms/fake.py` | in-memory multi-POU project, trivial renderer, rule-based runner; not in `PLATFORMS` |
| Contract tests | `tests/contract/test_platform_contract.py` | parametrised over `{**PLATFORMS, "fake": FAKE}`; CODESYS cases are strict xfails on `NotImplementedError` |
| import-linter | `pyproject.toml` | 3 contracts, all kept, no ignores |
| §3.8 seams | `app/events.py`, `app/runlock.py`, `cli/main.py` | `on_event` events, `--json`, `--json-events`, `.mt4plc/run.lock` |
| CLI (§3.6) | `cli/main.py` | every command of §3.6, exit codes 0/2/3/4/5 |
| Gates (§6.4) | `noxfile.py`, `tools/check_pragmas.py`, `tools/gates.py`, `tools/mutate_wsl.sh`, `.pre-commit-config.yaml` | sessions `tests`, `mutate`, `gates`; pre-commit adds ruff, mypy, pragma check, fast unit tests |

Pipeline: `init -> check -> mutants generate -> run -> report` runs end to end on `fake`, with and
without a plan (`tests/e2e/test_pipeline.py`, `tests/unit/app/`). `platform = "matiec"` gives exit
code 5 and exactly `MatIEC projects are not supported yet (planned for release 2).`, before any other
validation (`tests/unit/cli/test_cli.py`, `tests/unit/config/test_load.py`, and a subprocess test of
`python -m mt4plc` in `tests/e2e/`).

### Copied files (§9.0)

| File | Source | Changes |
|---|---|---|
| `src/mt4plc/analysis/grammar/st.g4` | old repo `89cd961`, `new-src/src/plcmutation/parser/grammar/st.g4` | none |

The generated parser is not copied: it is regenerated from the grammar with ANTLR 4.13.2. No module
on the copy list was copied in this phase, so no `docs/contracts/` file was due.

## Dependencies

Runtime:

| Package | Reason |
|---|---|
| `antlr4-python3-runtime==4.13.2` | runtime of the committed parser; pinned to the generator version |

Development (`dev` group, default):

| Package | Reason |
|---|---|
| `pytest` | test runner (§6) |
| `pytest-cov` | branch coverage and `--cov-fail-under` (§6.2) |
| `hypothesis` | property tests (positions, ids, apply/undo, plan CSV round trip) |
| `syrupy` | snapshot tests of the report output |
| `ruff` | lint and format (§6.4) |
| `mypy` | strict type checking (§6.4) |
| `import-linter` | layer contracts (§3.2) |

Mutation (`mutation` group, installed only in the WSL clone): `mutmut>=3.3,<4` (§6.3; needs `fork`).
Not added: `python-dotenv` (no `.env` setting is read yet; the CODESYS settings are `[codesys]` keys).

## Gates

### `nox -s tests`

Run 2026-12-07, branch head `8c4aeb0`, as part of `nox -s gates`.

```
nox > pytest --cov=mt4plc --cov-branch --cov-report=term-missing:skip-covered '--cov-report=json:<worktree>\build\coverage.json' --cov-fail-under=90
============================= test session starts =============================
platform win32 -- Python 3.12.14, pytest-9.2.0, pluggy-1.7.0
rootdir: <worktree>
configfile: pyproject.toml
testpaths: tests
plugins: hypothesis-6.170.32, cov-7.1.0, syrupy-7.0.4
collected 407 items

...........                                                              [ 55%]
......                                                                   [ 69%]

=============================== tests coverage ================================
______________ coverage: platform win32, python 3.12.14-final-0 _______________

Name                          Stmts   Miss Branch BrPart  Cover   Missing
-------------------------------------------------------------------------
src\mt4plc\__main__.py            2      2      0      0     0%   3-5
src\mt4plc\app\reporting.py      27      0     10      1    97%   37->35
src\mt4plc\app\workspace.py     159      0     28      1    99%   142->140
src\mt4plc\cli\main.py          217      1     32      1    99%   336->338, 352
src\mt4plc\sysinfo.py            30      9      8      3    68%   26, 30, 34-40
-------------------------------------------------------------------------
TOTAL                          1954     12    436      6    99%

37 files skipped due to complete coverage.
Coverage JSON written to file <worktree>\build\coverage.json
Required test coverage of 90% reached. Total coverage: 99.25%
--------------------------- snapshot report summary ---------------------------
4 snapshots passed.
=========================== short test summary info ===========================
XFAIL tests/contract/test_platform_contract.py::test_name_resolution[codesys] - phases 2 to 4
XFAIL tests/contract/test_platform_contract.py::test_position_round_trip[codesys] - phases 2 to 4
XFAIL tests/contract/test_platform_contract.py::test_every_plan_case_maps_to_a_rendered_test[codesys] - phases 2 to 4
XFAIL tests/contract/test_platform_contract.py::test_prepare_requires_a_check[codesys] - phases 2 to 4
======================= 403 passed, 4 xfailed in 21.61s =======================
nox > python tools/gates.py coverage '<worktree>\build\coverage.json' --min 95 config model analysis mutation plans app report plcverif
branch coverage per package (gate 95 %)
ok    config     100.00 %
ok    model      100.00 %
ok    analysis   100.00 %
ok    mutation   100.00 %
ok    plans      100.00 %
ok    app         99.76 %
ok    report     100.00 %
ok    plcverif   no code
gate passed
```

### `nox -s mutate` (full run)

Full run (all mutated packages) in WSL `Ubuntu-24.04`, clone at `8c4aeb0`, mutmut 3 per `uv.lock`. Result: **every package at or above 85 %**.

```
nox > wsl -d Ubuntu-24.04 -- bash <worktree>/tools/mutate_wsl.sh <repo>/.git phase-1-skeleton 85 config model analysis mutation plans app report plcverif platforms
mutate: 8c4aeb0 mutmut: pass --snapshot-warn-unused to its pytest runs in ~/mt4plc-mutate/phase-1-skeleton
mutation score per package (gate 85 %)
ok    config      95.81 % (killed 366, survived 15, suspicious 1)
ok    model       87.54 % (killed 1047, survived 149)
ok    analysis   100.00 % (killed 14, timeout 1)
ok    mutation    94.29 % (killed 132, survived 8)
ok    plans       97.22 % (killed 210, survived 6)
ok    app         85.64 % (killed 1145, survived 178, suspicious 14)
ok    report      99.45 % (killed 180, survived 1)
ok    plcverif   no mutants
ok    platforms   95.56 % (killed 43, survived 2)
gate passed
nox > Session gates was successful in 4 minutes.
```

Survivors (374, including `suspicious` and `no tests`), for the triager. None was marked equivalent and none was excluded. Two are equivalent by inspection, listed for the triager to decide: `platforms.base.xǁPlatformRegistryǁ__getitem____mutmut_4` (`partition` -> `rpartition` on `"module:attr"`, which has one colon) and `platforms.codesys.xǁCodesysRunnerǁcheck__mutmut_1` (default `baseline=False` on a stub that only raises). Most `model` survivors are in the `session_from_json` readers: the context string of a format error changed or replaced by `None` (for example `_str(obj, "source_hash", "check")` -> `_str(obj, "source_hash", None)`), which the tests do not pin for every field. Similar survivors in `app` and `config`: the lock command label (`run_lock("run")` -> `"XXrunXX"`), the `where` context of config messages, `mkdir(parents=None)` in the run lock. `app` is closest to the gate (85.64 %); its 14 `suspicious` mutants varied between runs (6 in the first full run).

<details><summary>All survivors</summary>

```
mt4plc.config.load.x_load_config__mutmut_3: survived
mt4plc.config.load.x_parse_config__mutmut_6: survived
mt4plc.config.load.x_parse_config__mutmut_26: survived
mt4plc.config.load.x_parse_config__mutmut_34: survived
mt4plc.config.load.x_parse_config__mutmut_49: survived
mt4plc.config.load.x_parse_config__mutmut_76: survived
mt4plc.config.load.x__targets__mutmut_20: survived
mt4plc.config.load.x__targets__mutmut_36: survived
mt4plc.config.load.x__targets__mutmut_45: survived
mt4plc.config.load.x__targets__mutmut_54: survived
mt4plc.config.load.x__check_names__mutmut_14: suspicious
mt4plc.config.load.x__mutation__mutmut_4: survived
mt4plc.config.load.x__mutation__mutmut_8: survived
mt4plc.config.load.x__mutation__mutmut_16: survived
mt4plc.config.load.x__mutation__mutmut_25: survived
mt4plc.config.load.x__required_str__mutmut_4: survived
mt4plc.model.session.xǁSessionǁwith_exclusion__mutmut_3: survived
mt4plc.model.session.x_session_from_json__mutmut_40: survived
mt4plc.model.session.x_session_from_json__mutmut_46: survived
mt4plc.model.session.x_session_from_json__mutmut_47: survived
mt4plc.model.session.x_session_from_json__mutmut_64: survived
mt4plc.model.session.x_session_from_json__mutmut_70: survived
mt4plc.model.session.x_session_from_json__mutmut_71: survived
mt4plc.model.session.x_session_from_json__mutmut_76: survived
mt4plc.model.session.x_session_from_json__mutmut_82: survived
mt4plc.model.session.x_session_from_json__mutmut_83: survived
mt4plc.model.session.x_session_from_json__mutmut_88: survived
mt4plc.model.session.x_session_from_json__mutmut_94: survived
mt4plc.model.session.x_session_from_json__mutmut_95: survived
mt4plc.model.session.x_session_from_json__mutmut_100: survived
mt4plc.model.session.x_session_from_json__mutmut_106: survived
mt4plc.model.session.x_session_from_json__mutmut_107: survived
mt4plc.model.session.x__check_from_json__mutmut_30: survived
mt4plc.model.session.x__check_from_json__mutmut_36: survived
mt4plc.model.session.x__check_from_json__mutmut_37: survived
mt4plc.model.session.x__check_from_json__mutmut_90: survived
mt4plc.model.session.x__check_from_json__mutmut_96: survived
mt4plc.model.session.x__check_from_json__mutmut_97: survived
mt4plc.model.session.x__check_from_json__mutmut_100: survived
mt4plc.model.session.x__check_from_json__mutmut_106: survived
mt4plc.model.session.x__check_from_json__mutmut_107: survived
mt4plc.model.session.x__check_from_json__mutmut_110: survived
mt4plc.model.session.x__check_from_json__mutmut_116: survived
mt4plc.model.session.x__check_from_json__mutmut_117: survived
mt4plc.model.session.x__check_from_json__mutmut_120: survived
mt4plc.model.session.x__check_from_json__mutmut_126: survived
mt4plc.model.session.x__check_from_json__mutmut_127: survived
mt4plc.model.session.x__plan_from_json__mutmut_3: survived
mt4plc.model.session.x__plan_from_json__mutmut_6: survived
mt4plc.model.session.x__plan_from_json__mutmut_7: survived
mt4plc.model.session.x__plan_from_json__mutmut_28: survived
mt4plc.model.session.x__plan_from_json__mutmut_34: survived
mt4plc.model.session.x__plan_from_json__mutmut_35: survived
mt4plc.model.session.x__plan_from_json__mutmut_58: survived
mt4plc.model.session.x__plan_from_json__mutmut_64: survived
mt4plc.model.session.x__plan_from_json__mutmut_65: survived
mt4plc.model.session.x__plan_from_json__mutmut_68: survived
mt4plc.model.session.x__plan_from_json__mutmut_74: survived
mt4plc.model.session.x__plan_from_json__mutmut_75: survived
mt4plc.model.session.x__plan_from_json__mutmut_78: survived
mt4plc.model.session.x__plan_from_json__mutmut_84: survived
mt4plc.model.session.x__plan_from_json__mutmut_85: survived
mt4plc.model.session.x__plan_from_json__mutmut_88: survived
mt4plc.model.session.x__plan_from_json__mutmut_94: survived
mt4plc.model.session.x__plan_from_json__mutmut_95: survived
mt4plc.model.session.x__mutant_from_json__mutmut_3: survived
mt4plc.model.session.x__mutant_from_json__mutmut_6: survived
mt4plc.model.session.x__mutant_from_json__mutmut_7: survived
mt4plc.model.session.x__mutant_from_json__mutmut_26: survived
mt4plc.model.session.x__mutant_from_json__mutmut_29: survived
mt4plc.model.session.x__mutant_from_json__mutmut_30: survived
mt4plc.model.session.x__mutant_from_json__mutmut_38: survived
mt4plc.model.session.x__mutant_from_json__mutmut_44: survived
mt4plc.model.session.x__mutant_from_json__mutmut_45: survived
mt4plc.model.session.x__mutant_from_json__mutmut_74: survived
mt4plc.model.session.x__mutant_from_json__mutmut_80: survived
mt4plc.model.session.x__mutant_from_json__mutmut_81: survived
mt4plc.model.session.x__mutant_from_json__mutmut_90: survived
mt4plc.model.session.x__mutant_from_json__mutmut_96: survived
mt4plc.model.session.x__mutant_from_json__mutmut_97: survived
mt4plc.model.session.x__mutant_from_json__mutmut_100: survived
mt4plc.model.session.x__mutant_from_json__mutmut_106: survived
mt4plc.model.session.x__mutant_from_json__mutmut_107: survived
mt4plc.model.session.x__mutant_from_json__mutmut_130: survived
mt4plc.model.session.x__mutant_from_json__mutmut_136: survived
mt4plc.model.session.x__mutant_from_json__mutmut_137: survived
mt4plc.model.session.x__mutant_from_json__mutmut_140: survived
mt4plc.model.session.x__mutant_from_json__mutmut_146: survived
mt4plc.model.session.x__mutant_from_json__mutmut_147: survived
mt4plc.model.session.x__mutant_from_json__mutmut_150: survived
mt4plc.model.session.x__mutant_from_json__mutmut_156: survived
mt4plc.model.session.x__mutant_from_json__mutmut_157: survived
mt4plc.model.session.x__mutant_from_json__mutmut_160: survived
mt4plc.model.session.x__mutant_from_json__mutmut_166: survived
mt4plc.model.session.x__mutant_from_json__mutmut_167: survived
mt4plc.model.session.x__run_from_json__mutmut_3: survived
mt4plc.model.session.x__run_from_json__mutmut_6: survived
mt4plc.model.session.x__run_from_json__mutmut_7: survived
mt4plc.model.session.x__run_from_json__mutmut_14: survived
mt4plc.model.session.x__run_from_json__mutmut_20: survived
mt4plc.model.session.x__run_from_json__mutmut_21: survived
mt4plc.model.session.x__run_from_json__mutmut_24: survived
mt4plc.model.session.x__run_from_json__mutmut_30: survived
mt4plc.model.session.x__run_from_json__mutmut_31: survived
mt4plc.model.session.x__run_from_json__mutmut_68: survived
mt4plc.model.session.x__run_from_json__mutmut_74: survived
mt4plc.model.session.x__run_from_json__mutmut_75: survived
mt4plc.model.session.x__run_from_json__mutmut_78: survived
mt4plc.model.session.x__run_from_json__mutmut_84: survived
mt4plc.model.session.x__run_from_json__mutmut_85: survived
mt4plc.model.session.x__run_from_json__mutmut_88: survived
mt4plc.model.session.x__run_from_json__mutmut_94: survived
mt4plc.model.session.x__run_from_json__mutmut_95: survived
mt4plc.model.session.x__run_from_json__mutmut_98: survived
mt4plc.model.session.x__run_from_json__mutmut_104: survived
mt4plc.model.session.x__run_from_json__mutmut_105: survived
mt4plc.model.session.x__run_from_json__mutmut_108: survived
mt4plc.model.session.x__run_from_json__mutmut_114: survived
mt4plc.model.session.x__run_from_json__mutmut_115: survived
mt4plc.model.session.x__run_from_json__mutmut_118: survived
mt4plc.model.session.x__run_from_json__mutmut_124: survived
mt4plc.model.session.x__run_from_json__mutmut_125: survived
mt4plc.model.session.x__run_from_json__mutmut_128: survived
mt4plc.model.session.x__run_from_json__mutmut_134: survived
mt4plc.model.session.x__run_from_json__mutmut_135: survived
mt4plc.model.session.x__result_from_json__mutmut_3: survived
mt4plc.model.session.x__result_from_json__mutmut_6: survived
mt4plc.model.session.x__result_from_json__mutmut_7: survived
mt4plc.model.session.x__result_from_json__mutmut_11: survived
mt4plc.model.session.x__result_from_json__mutmut_17: survived
mt4plc.model.session.x__result_from_json__mutmut_18: survived
mt4plc.model.session.x__result_from_json__mutmut_31: survived
mt4plc.model.session.x__result_from_json__mutmut_37: survived
mt4plc.model.session.x__result_from_json__mutmut_38: survived
mt4plc.model.session.x__result_from_json__mutmut_41: survived
mt4plc.model.session.x__result_from_json__mutmut_47: survived
mt4plc.model.session.x__result_from_json__mutmut_48: survived
mt4plc.model.session.x__analysis_from_json__mutmut_3: survived
mt4plc.model.session.x__analysis_from_json__mutmut_6: survived
mt4plc.model.session.x__analysis_from_json__mutmut_7: survived
mt4plc.model.session.x__analysis_from_json__mutmut_10: survived
mt4plc.model.session.x__analysis_from_json__mutmut_16: survived
mt4plc.model.session.x__analysis_from_json__mutmut_17: survived
mt4plc.model.session.x__analysis_from_json__mutmut_20: survived
mt4plc.model.session.x__analysis_from_json__mutmut_23: survived
mt4plc.model.session.x__analysis_from_json__mutmut_24: survived
mt4plc.model.session.x__analysis_from_json__mutmut_36: survived
mt4plc.model.session.x__analysis_from_json__mutmut_42: survived
mt4plc.model.session.x__analysis_from_json__mutmut_43: survived
mt4plc.model.session.x__analysis_from_json__mutmut_46: survived
mt4plc.model.session.x__analysis_from_json__mutmut_52: survived
mt4plc.model.session.x__analysis_from_json__mutmut_53: survived
mt4plc.model.session.x__analysis_from_json__mutmut_56: survived
mt4plc.model.session.x__analysis_from_json__mutmut_62: survived
mt4plc.model.session.x__analysis_from_json__mutmut_63: survived
mt4plc.model.session.x__analysis_from_json__mutmut_66: survived
mt4plc.model.session.x__analysis_from_json__mutmut_72: survived
mt4plc.model.session.x__analysis_from_json__mutmut_73: survived
mt4plc.model.session.x__analysis_from_json__mutmut_82: survived
mt4plc.model.session.x__analysis_from_json__mutmut_88: survived
mt4plc.model.session.x__analysis_from_json__mutmut_89: survived
mt4plc.model.session.x__float_map__mutmut_6: survived
mt4plc.model.source.x_offset_of__mutmut_16: survived
mt4plc.model.source.x_offset_of__mutmut_17: survived
mt4plc.model.source.x_sha256_text__mutmut_7: survived
mt4plc.mutation.ids.x_identity_key__mutmut_4: survived
mt4plc.mutation.ids.x_identity_key__mutmut_9: survived
mt4plc.mutation.ids.x_mutant_id__mutmut_18: survived
mt4plc.mutation.ids.x__identity__mutmut_3: survived
mt4plc.mutation.ids.x__identity__mutmut_4: survived
mt4plc.mutation.ids.x__identity__mutmut_5: survived
mt4plc.mutation.ids.x__identity__mutmut_6: survived
mt4plc.mutation.engine.x_generate__mutmut_17: survived
mt4plc.plans.manifest.x__obj__mutmut_3: survived
mt4plc.plans.plan.xǁTestPlanǁ__post_init____mutmut_3: survived
mt4plc.plans.plan.xǁTestPlanǁ__post_init____mutmut_6: survived
mt4plc.plans.plan.x_parse_origin__mutmut_21: survived
mt4plc.plans.plan.x_parse_origin__mutmut_41: survived
mt4plc.plans.plan.x_merge__mutmut_15: survived
mt4plc.app.workspace.x__utc_now__mutmut_1: survived
mt4plc.app.workspace.xǁWorkspaceǁload_session__mutmut_6: survived
mt4plc.app.workspace.xǁWorkspaceǁload_session__mutmut_8: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_session__mutmut_3: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_session__mutmut_5: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_session__mutmut_7: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_session__mutmut_12: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_session__mutmut_14: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_session__mutmut_15: suspicious
mt4plc.app.workspace.xǁWorkspaceǁsave_session__mutmut_17: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_session__mutmut_18: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_session__mutmut_21: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_session__mutmut_23: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_session__mutmut_25: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_session__mutmut_28: survived
mt4plc.app.workspace.xǁWorkspaceǁread_plan__mutmut_2: survived
mt4plc.app.workspace.xǁWorkspaceǁread_plan__mutmut_4: survived
mt4plc.app.workspace.xǁWorkspaceǁread_plan__mutmut_6: survived
mt4plc.app.workspace.xǁWorkspaceǁload_rendered__mutmut_9: survived
mt4plc.app.workspace.xǁWorkspaceǁload_rendered__mutmut_11: survived
mt4plc.app.workspace.xǁWorkspaceǁload_rendered__mutmut_13: survived
mt4plc.app.workspace.xǁWorkspaceǁload_rendered__mutmut_19: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_rendered__mutmut_9: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_rendered__mutmut_11: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_rendered__mutmut_13: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_rendered__mutmut_15: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_rendered__mutmut_16: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_rendered__mutmut_18: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_rendered__mutmut_19: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_rendered__mutmut_21: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_rendered__mutmut_34: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_rendered__mutmut_41: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_rendered__mutmut_42: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_rendered__mutmut_44: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_rendered__mutmut_45: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_rendered__mutmut_48: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_rendered__mutmut_50: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_rendered__mutmut_51: survived
mt4plc.app.workspace.xǁWorkspaceǁsave_rendered__mutmut_54: survived
mt4plc.app.workspace.xǁWorkspaceǁrender__mutmut_11: survived
mt4plc.app.workspace.xǁWorkspaceǁrender__mutmut_39: survived
mt4plc.app.workspace.x_rendered_hash__mutmut_6: survived
mt4plc.app.mutants.x_select_targets__mutmut_3: survived
mt4plc.app.mutants.x_select_targets__mutmut_5: survived
mt4plc.app.mutants.x_generate_mutants__mutmut_16: survived
mt4plc.app.mutants.x_generate_mutants__mutmut_19: survived
mt4plc.app.mutants.x_generate_mutants__mutmut_20: survived
mt4plc.app.mutants.x_generate_mutants__mutmut_31: survived
mt4plc.app.mutants.x_generate_mutants__mutmut_35: survived
mt4plc.app.mutants.x_generate_mutants__mutmut_36: survived
mt4plc.app.mutants.x_generate_mutants__mutmut_58: suspicious
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_5: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_6: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_7: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_8: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_9: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_10: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_11: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_12: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_13: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_14: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_15: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_16: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_17: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_18: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_19: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_20: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_21: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_22: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_25: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_26: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_27: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_28: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_29: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_30: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_32: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_33: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_36: suspicious
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_38: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_40: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_41: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_42: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_43: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_48: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_49: survived
mt4plc.app.mutants.xǁMutantRowǁto_json__mutmut_50: survived
mt4plc.app.mutants.x_list_mutants__mutmut_26: survived
mt4plc.app.mutants.x_exclude__mutmut_3: survived
mt4plc.app.mutants.x_exclude__mutmut_22: survived
mt4plc.app.mutants.x_exclude__mutmut_26: suspicious
mt4plc.app.check.xǁInitResultǁto_json__mutmut_1: survived
mt4plc.app.check.xǁInitResultǁto_json__mutmut_2: survived
mt4plc.app.check.xǁInitResultǁto_json__mutmut_3: survived
mt4plc.app.check.xǁInitResultǁto_json__mutmut_4: survived
mt4plc.app.check.xǁInitResultǁto_json__mutmut_5: suspicious
mt4plc.app.check.xǁInitResultǁto_json__mutmut_6: survived
mt4plc.app.check.xǁInitResultǁto_json__mutmut_10: survived
mt4plc.app.check.xǁInitResultǁto_json__mutmut_11: survived
mt4plc.app.check.xǁInitResultǁto_json__mutmut_12: survived
mt4plc.app.check.xǁInitResultǁto_json__mutmut_13: survived
mt4plc.app.check.x_init__mutmut_18: survived
mt4plc.app.check.x_init__mutmut_22: survived
mt4plc.app.check.x_init__mutmut_24: survived
mt4plc.app.check.x_init__mutmut_26: survived
mt4plc.app.check.x_init__mutmut_34: survived
mt4plc.app.check.x_init__mutmut_35: survived
mt4plc.app.check.x_init__mutmut_37: survived
mt4plc.app.check.xǁCheckOutcomeǁto_json__mutmut_8: survived
mt4plc.app.check.xǁCheckOutcomeǁto_json__mutmut_9: survived
mt4plc.app.check.xǁCheckOutcomeǁto_json__mutmut_10: survived
mt4plc.app.check.xǁCheckOutcomeǁto_json__mutmut_11: survived
mt4plc.app.check.xǁCheckOutcomeǁto_json__mutmut_13: survived
mt4plc.app.check.xǁCheckOutcomeǁto_json__mutmut_14: survived
mt4plc.app.check.xǁCheckOutcomeǁto_json__mutmut_16: survived
mt4plc.app.check.xǁCheckOutcomeǁto_json__mutmut_17: survived
mt4plc.app.check.xǁCheckOutcomeǁto_json__mutmut_19: survived
mt4plc.app.check.xǁCheckOutcomeǁto_json__mutmut_20: survived
mt4plc.app.check.xǁCheckOutcomeǁto_json__mutmut_22: survived
mt4plc.app.check.xǁCheckOutcomeǁto_json__mutmut_23: survived
mt4plc.app.check.x_find_check__mutmut_1: suspicious
mt4plc.app.check.x_require_valid_check__mutmut_8: survived
mt4plc.app.check.x_require_valid_check__mutmut_12: survived
mt4plc.app.check.x_require_valid_check__mutmut_17: survived
mt4plc.app.check.x_merge_checks__mutmut_15: survived
mt4plc.app.check.x_check__mutmut_37: survived
mt4plc.app.check.x_check__mutmut_38: survived
mt4plc.app.check.x_check__mutmut_74: suspicious
mt4plc.app.check.x_check__mutmut_89: survived
mt4plc.app.check.x_check__mutmut_90: survived
mt4plc.app.check.x_check__mutmut_95: survived
mt4plc.app.check.x_check__mutmut_96: survived
mt4plc.app.selection.xǁSelectionǁ__post_init____mutmut_4: survived
mt4plc.app.selection.x_read_ids__mutmut_6: survived
mt4plc.app.selection.x_read_ids__mutmut_7: survived
mt4plc.app.selection.x_read_ids__mutmut_9: survived
mt4plc.app.reporting.x_report__mutmut_26: survived
mt4plc.app.reporting.x_report__mutmut_27: survived
mt4plc.app.run.xǁRunOutcomeǁto_json__mutmut_3: survived
mt4plc.app.run.xǁRunOutcomeǁto_json__mutmut_4: survived
mt4plc.app.run.xǁRunOutcomeǁto_json__mutmut_5: survived
mt4plc.app.run.xǁRunOutcomeǁto_json__mutmut_6: survived
mt4plc.app.run.xǁRunOutcomeǁto_json__mutmut_10: survived
mt4plc.app.run.xǁRunOutcomeǁto_json__mutmut_11: survived
mt4plc.app.run.x_run__mutmut_4: survived
mt4plc.app.run.x_run__mutmut_84: survived
mt4plc.app.run.x_run__mutmut_85: survived
mt4plc.app.run.x_run__mutmut_107: survived
mt4plc.app.run.x_run__mutmut_110: survived
mt4plc.app.run.x_run__mutmut_111: survived
mt4plc.app.run.x_run__mutmut_115: survived
mt4plc.app.run.x_run__mutmut_118: survived
mt4plc.app.run.x_run__mutmut_119: survived
mt4plc.app.run.x_run__mutmut_122: suspicious
mt4plc.app.run.x_run__mutmut_127: survived
mt4plc.app.run.x_run__mutmut_131: suspicious
mt4plc.app.run.x_run__mutmut_179: survived
mt4plc.app.run.x_run__mutmut_192: survived
mt4plc.app.run.x_run__mutmut_194: survived
mt4plc.app.run.x_run__mutmut_195: survived
mt4plc.app.run.x_run__mutmut_199: survived
mt4plc.app.plans.x_plan_import__mutmut_30: suspicious
mt4plc.app.plans.x_plan_import__mutmut_32: suspicious
mt4plc.app.plans.x_plan_merge__mutmut_5: survived
mt4plc.app.plans.x_plan_merge__mutmut_7: survived
mt4plc.app.plans.x_plan_merge__mutmut_9: survived
mt4plc.app.plans.x_plan_merge__mutmut_18: survived
mt4plc.app.plans.x_plan_merge__mutmut_19: survived
mt4plc.app.plans.x_plan_merge__mutmut_21: survived
mt4plc.app.plans.x_plan_merge__mutmut_22: survived
mt4plc.app.plans.x_plan_merge__mutmut_24: survived
mt4plc.app.plans.x_plan_merge__mutmut_25: survived
mt4plc.app.plans.x_plan_merge__mutmut_28: survived
mt4plc.app.plans.x_plan_merge__mutmut_29: suspicious
mt4plc.app.plans.x_plan_render__mutmut_29: survived
mt4plc.app.plans.x_plan_render__mutmut_31: survived
mt4plc.app.plans.x_plan_render__mutmut_47: suspicious
mt4plc.app.runlock.xǁRunLockǁ_create__mutmut_11: survived
mt4plc.app.runlock.xǁRunLockǁ_create__mutmut_14: survived
mt4plc.app.runlock.xǁRunLockǁ_create__mutmut_18: survived
mt4plc.app.runlock.xǁRunLockǁ_create__mutmut_24: suspicious
mt4plc.app.runlock.xǁRunLockǁacquire__mutmut_1: survived
mt4plc.app.runlock.xǁRunLockǁacquire__mutmut_3: survived
mt4plc.app.runlock.xǁRunLockǁacquire__mutmut_5: survived
mt4plc.app.runlock.xǁRunLockǁacquire__mutmut_8: survived
mt4plc.app.runlock.xǁRunLockǁacquire__mutmut_10: survived
mt4plc.app.runlock.xǁRunLockǁacquire__mutmut_27: survived
mt4plc.app.runlock.xǁRunLockǁacquire__mutmut_28: survived
mt4plc.app.runlock.xǁRunLockǁacquire__mutmut_32: survived
mt4plc.app.runlock.xǁRunLockǁrelease__mutmut_3: survived
mt4plc.app.runlock.xǁRunLockǁrelease__mutmut_5: survived
mt4plc.app.runlock.xǁRunLockǁrelease__mutmut_7: survived
mt4plc.app.runlock.xǁRunLockǁrelease__mutmut_8: survived
mt4plc.report.render.x_report_to_text__mutmut_22: survived
mt4plc.platforms.base.xǁPlatformRegistryǁ__getitem____mutmut_4: survived
mt4plc.platforms.codesys.xǁCodesysRunnerǁcheck__mutmut_1: survived
```

</details>

### ANTLR sync check

```
nox > python tools/antlr_sync.py
ANTLR sync check OK (8 files, ANTLR 4.13.2)
```

### New snapshots (for review)

`tests/e2e/__snapshots__/test_pipeline.ambr`: four new snapshots, the JSON and text reports of the
fake pipeline without a plan (12 mutants, 80 %) and with a plan (8 mutants, 4 / 6). The scores in
them are also asserted from hand calculations in the same tests.

### New exclusions

None. No `# pragma: no cover` and no `# pragma: no mutate` in the code. Not mutated by
configuration (plan §6.3): the generated parser, `cli/` (argument wiring) and `sysinfo.py` (the OS
process query, the equivalent of a subprocess wrapper). Coverage omits only the generated parser.
For mutmut's own pytest runs, `pytest_add_cli_args = ["--snapshot-warn-unused"]`: an incremental
mutmut run collects with `--collect-only`, where syrupy reports every snapshot as unused and fails.
`nox -s tests` is unaffected (unused snapshots still fail there).

### Gate run log

| Run | Result | Cause and fix |
|---|---|---|
| `nox -s tests` (before the first mutate) | passed | |
| `nox -s mutate` #1 | failed, exit 127 | `uv` not on PATH in `wsl -- bash` (not a login shell); `mutate_wsl.sh` adds `~/.local/bin` (f5c602f) |
| `nox -s mutate` #2 | mutmut finished, gate script failed | WSL Python 3.12.3's argparse rejects packages after `--min`; `gates.py` uses `parse_intermixed_args` (91a647a). Scores from this run: `platforms` 62.22 % (14 `no tests` in the CODESYS stubs), all others >= 85 % |
| tests added | | the CODESYS stubs' messages and `require_check`'s message (80060f6) |
| `nox -s gates` #1 | failed | incremental mutmut `--collect-only` failed on syrupy's unused snapshots; `--snapshot-warn-unused` for mutmut (8c4aeb0) |
| `nox -s gates` #2 | **passed**, 4 minutes | output above |

## Interfaces

### Protocols (`platforms/base.py`)

As in §3.2, with these additions (all provisional):

- `Runner.check(target, tests, project, *, baseline=True)`: the keyword serves `check --no-baseline`.
- `RunPlan(project, workdir, check, suites, mutants, evaluators, timeout_s)`: the run carries the
  check it relies on, so `prepare` can refuse to run without a valid check (`require_check`, raises
  `CheckRequired`). `Suite(target, tests)` is one target in the run; `evaluators` maps a mutant id to
  the test FBs that evaluate it (§3.3a, shared helpers).
- `TestRef(test_fb, rendered=None)` and `RenderedTests(files, manifest)`.
- `PreparedRun(run, compile_errors, state)`, `RunResult(baseline, results, timings_s)`.
- `PLATFORMS` is a lazy `Mapping[str, Platform]` (`PlatformRegistry`) instead of a `dict`, so that
  `platforms/base.py` does not import `platforms/codesys/` (import-linter contract 1 without an
  ignore, and no import cycle).

### Config schema (`mt4plc.toml`, §3.1)

```toml
[project]
platform = "codesys"          # rule 1 first: unknown -> list of valid values; matiec -> exit 5
path = "R6_handmade.fbsdev"   # relative to the config file

[[target]]                    # one or more
fb = "FB_Valve"
mutate_helpers = ["Fn_Clamp"] # optional
test = "TS_Valve"             # exactly one of test / plan
# plan = "plans/valve.csv"

[mutation]                    # optional
operators = ["AOR", "ROR", "LCR"]   # default: all
skip_division_mod = true            # default: true

[codesys]                     # only valid with platform = "codesys"; keys from CodesysSettings
gateway = "Gateway-1"
device = "0001"
```

Rules: 1 platform first; 2 every name exists exactly once (case-insensitive); 3 `fb` and `test` are
function blocks; 4 `mutate_helpers` excludes the target's own `fb` and every test FB; 5 each `fb` is
the target of at most one `[[target]]`; 6 `VAR_IN_OUT` in `fb` is reported as unsupported. Unknown
keys and sections are errors that list the valid ones. Messages start with the config file name.

### Session schema (`.mt4plc/session.json`, `mt4plc.session/1`)

```
{schema, platform, config_hash,
 checks:   [{source_hash, ok, baseline_ok, inventory, timings_s, versions, messages,
             started_at, config_hash, plan_ids}],
 plans:    [{id, path, target, origin, rendered: {renderer, manifest} | null}],
 mutants:  [{id, pou, ref: {file, child}, line, col, operator, original, replacement,
             excluded: {reason, by} | null}],
 runs:     [{id, started_at, selection, targets, source_hash, pou_hashes, test_fb_hashes,
             baseline, timings_s,
             results: {<mutant id>: {status, evaluated_by, killing_tests}}}],
 analyses: [{tool, nusmv_timeout_s,
             results: {<mutant id>: {outcome, runtime_s, plan, pou_hash}}}]}
```

Mutant id: `m_` + the first 8 hex digits of sha256 over the compact JSON of
`[pou, file, child, line, col, operator, original, replacement]`. Run ids `r0001`, `r0002`, ...
A mutant's status: the latest run that included it, overridden by an `equivalent` analysis,
overridden by an exclusion. `stale` is a flag on top (§3.3a): the mutated POU, the FB under test or
an evaluating test FB changed since the verdict.

### CLI surface

```
mt4plc init
mt4plc check [--no-baseline]
mt4plc mutants generate [--target FB]... | list [filters] [--with-source] | exclude ID --reason R
mt4plc plan import FILE [--origin llm:<model>[:<prompt>]|plcverif[:<job>]|human]
           | merge A B -o OUT | render PLAN
mt4plc run [filters] [--dry-run] [--plan ID] [--timeout S]
mt4plc verify plcverif [--mutants live] [--nusmv-timeout 60] [--emit-plan]
mt4plc report [--html] [filters] [--scores current|last-known]
filters: --target FB --pou NAME --mutant ID --mutants-from FILE --status S --operator OP
         (repeatable, combined with AND)
every command: --config PATH (default mt4plc.toml) --json --json-events
```

Exit codes: 0 ok; 2 usage, config, missing check (`CheckRequired`), and the commands of later phases
(`verify`, `report --html`, `run --plan`); 3 failed baseline; 4 tool failure, busy run lock,
`NotImplementedError` (CODESYS stages); 5 `matiec`.

Output: results on stdout; progress events and errors on stderr as text. `--json`: stdout is one JSON
document (the result or `{"error": {"message", "exit_code"}}`). `--json-events`: stdout is JSON
lines, one per event (`stage_started`, `stage_finished`, `mutant_result`, `log`), then
`{"event": "result", "result": ...}` or `{"event": "error", ...}`.

## Beyond the phase 1 row

The phase 1 row asks for `init -> report` end to end on `fake`. That needs real mutants, a session,
runs and a report, which the plan places in later phases. To make the pipeline run, I implemented
these parts early. They follow the plan sections they belong to, and every test for them was written
under §6.0 (expected values from the plan or hand calculations; the only snapshots are listed above).
Phase 2 and later can build on them, but the parts marked provisional need a decision.

| Part | Plan phase | Why it was needed | Provisional parts |
|---|---|---|---|
| `analysis/tokens.py` (lexer tokens with 1-based positions) | 2 | mutants need candidate tokens | candidates are lexer tokens inside the POU body, not parse-tree nodes; phase 2 may move to the parser |
| `mutation/` operators, ids, `apply`/`undo`, `generate` (24694e2) | 2 | `mutants generate` and `run` | the AOR/ROR/LCR replacement tables; `skip_division_mod` dropping `/` and `MOD` replacements |
| `model/session.py`, `model/status.py` (26b2059) | 2 | `init`, `check` and `run` record state | the extra session fields (check `config_hash`/`plan_ids`, run `selection`/`pou_hashes`) |
| config schema and validation (31ed9d3) | 2 | every command loads the config | rule 3's CODESYS part (extends `FB_TestSuite`, one instance of `fb`) is left to phase 2's reader |
| `mutants generate/list/exclude` (`app/mutants.py`) | 2 | the pipeline needs mutants | `list` with `--with-source` shows `None` when the source changed since generation |
| `plans/` (TestPlan, CSV, merge, origin, manifest; 69f6210) and `plan import/merge/render` | 3 | the "with a plan" pipeline | origin syntax; merge semantics (whole-row dedup); `render` by file path or id prefix of >= 8 hex digits |
| `app/run.py` (selection, evaluators, verdicts across runs, stale) | 4 (glue) | `run` on fake | run ids `r0001`; work dir `.mt4plc/work/<run id>`; a failed run baseline drops the verdicts of the mutants that suite evaluated and exits 3 |
| `report/` model, JSON and text | 6 | `report` on fake | schema id `mt4plc.report/0` until phase 6 publishes `docs/schemas/`; default `--scores current` |

## Bugs found by the tests

- `check --no-baseline` reused a check whose baseline had failed (the cache rule treated "baseline
  not asked" as "any baseline result is fine"). Fixed in `app/check.py` (`_reusable`): a failed
  check or failed baseline is never reused.

## Provisional choices

1. `PLATFORMS` is a lazy `Mapping`, not a `dict` (see Interfaces).
2. `Runner.check` takes `baseline=`; `RunPlan` carries the check; `TestRef`, `RenderedTests`,
   `Suite`, `PreparedRun`, `RunResult` fields as listed above.
3. Exit codes: a missing check is 2 (`CheckRequired` is a usage error); a failed check is 4; a busy
   run lock is 4; `NotImplementedError` is 4; later-phase commands are 2.
4. `--config` is accepted by every command, after the subcommand.
5. Text-mode events go to stderr; `--json` errors are `{"error": {...}}` on stdout plus the message
   on stderr; `--json-events` ends with a `result` or `error` line.
6. Run lock: exclusive-create JSON file (pid, command, started_at, host); stale only when it was
   taken on this host by a pid that is no longer alive; an unreadable holder counts as busy.
7. Check cache key: source hash, config hash and the ids of the plans named in the config.
8. `--status stale` matches stale verdicts; a stale verdict also matches its own status.
9. Excluded mutants are never run.
10. Score modes: `current` leaves stale verdicts out of the score, `last-known` includes them;
    `compile_error`, `equivalent`, `excluded`, `never-run` are counted but not scored.
11. Mutation gate: timeouts count as detected; `no tests` and `suspicious` count as survived; a
    `not checked` mutant fails the gate as an incomplete run.
12. Pragma reason: at least two words after the pragma on the same line.
13. CODESYS settings: `gateway` and `device` are required strings.
14. mypy is strict on all modules, not only the pure ones.
15. The fake project format (`TEST <name> CHECKS a, b;`, `BASELINE FAIL;`, `(* fake: no-compile *)`).
16. The CODESYS contract cases are strict xfails until phases 2 to 4 implement the stages.
17. `nox -s mutate` mutates the branch's committed HEAD (the WSL clone fetches the branch from the
    common `.git`); uncommitted changes give a warning.

## Open questions

1. Should `PLATFORMS` stay a lazy `Mapping` (keeps import-linter contract 1 without an ignore), or
   become a plain `dict` as written in §3.2 (needs an import-linter ignore for `platforms/base.py`)?
2. Exit code of a missing check: 2 (usage, current choice) or 4?
3. Exit code of a busy run lock: 4 (current) or 2?
4. Should `--json` also cover argparse errors? argparse writes its usage error to stderr and leaves
   stdout empty (exit 2), so stdout is not one JSON document in that case.
5. The AOR/ROR/LCR replacement tables and the `skip_division_mod` default (`true`) are provisional;
   the plan names the operators but not every replacement.
6. Candidates are lexer tokens in the POU body. Is that enough for phase 2, or should candidates
   come from the parse tree (for example, to skip unary minus)?
7. Rule 3's CODESYS part (`test` extends `FB_TestSuite` and declares exactly one instance of `fb`):
   it needs the CODESYS reader, so it is deferred to phase 2. Confirm.
8. Should a failed run baseline drop the verdicts of the affected mutants (current), or record them
   with a flag?
9. Report JSON schema id: `mt4plc.report/0` until phase 6; is a `/1` with a published schema wanted
   earlier?
10. Mutation scoring of `timeout`: detected (current) or excluded from the score?
11. Plan origin syntax `llm:<model>[:<prompt>]`, `plcverif[:<job>]`, `human` and the `merge`
    semantics (whole-row dedup, origin `human`): confirm or specify.
12. `tests/fixtures/reference/gen_expected.py` (phase 0) is excluded from ruff and mypy; should it be
    brought up to the project's lint rules?
13. The WSL mutation clone runs Python 3.12.3 (system), Windows runs 3.12.14 (uv). They already
    differed once (argparse). Should `mutate_wsl.sh` pin the uv-managed 3.12.14 (`uv sync --python
    3.12.14`) so both sides run the same interpreter?
14. `suspicious` mutants (6 in one run, 14 in the next, all in `app`) count as not detected and put
    `app` near the gate (85.64 %). Should `suspicious` be rerun, or scored like `timeout`?
15. Should the mutation run also gate on `tests/tools` (the gate scripts themselves), or stay limited
    to `mt4plc` as now?

## Commits

```
8c4aeb0 mutmut: pass --snapshot-warn-unused to its pytest runs
80060f6 tests: the codesys stubs name their phase; require_check's exact message
91a647a gates.py: parse packages after --min on every Python 3.12.x (intermixed arguments)
f5c602f mutate_wsl.sh: put uv's install folder on PATH (wsl -- bash is not a login shell)
85a0c5e contract: position round-trip also against the working copy (plan §3.2)
96b5c5c nox sessions tests, mutate and gates; WSL mutation script; plcverif package placeholder
b5c9447 tools: pragma check, per-package coverage and mutation gates, phase 1 pre-commit hooks
8530d48 contract tests over every platform (fake now, codesys strict xfail) and the end-to-end pipeline on fake
dbd02ef cli: mt4plc init/check/mutants/plan/run/verify/report with --json and --json-events
a7d939a app: use cases init, check, mutants, run, report, plan import/merge/render; events and run lock
eb9cec6 report model and renderers, sysinfo (pid liveness, host name)
31ed9d3 platforms/base.py, codesys registration, config schema and validation, test-only fake platform
24694e2 analysis, mutation: lexer tokens, provisional operator tables, deterministic ids, apply/undo, generation
69f6210 plans: TestPlan with hashed id, plain Koziolek CSV reader/writer, merge, origin; manifest schema
26b2059 model: SourceRef, PouSource, PouInterface, Mutant, MutantStatus, session schema mt4plc.session/1, status derivation
f839002 ANTLR: copy st.g4 from the old repo (pin 89cd961), generate the Python parser, add the sync check
a1f74e4 Project setup: pyproject (src layout, Python 3.12, console script), uv lock
(this report is the next commit)
```

## Triage

Triage of the surviving mutants (plan §6.3), by the triager, on branch `phase-1-skeleton`. Commits:
`d40c418`, `e68be0a`, `20d26dc`, `58c798c`, `aa0e299` (each `triage: ...`). No test was copied, no
expected value was taken from running the code (messages come from the code's own text as the
specification of the format, hand-computed byte strings, or the plan), no threshold was touched.

### Mutation score before and after

Before is the builder's full run at `8c4aeb0` (above); after is the final `nox -s gates` run at
`aa0e299`, on a mutants cache deleted beforehand.

| package | before | after |
|---|---|---|
| config | 95.81 % (15 survived, 1 suspicious) | 99.19 % (3 suspicious, see below) |
| model | 87.54 % (149 survived) | 100.00 % |
| analysis | 100.00 % (1 timeout) | 100.00 % (1 timeout) |
| mutation | 94.29 % (8 survived) | 100.00 % |
| plans | 97.22 % (6 survived) | 100.00 % |
| app | 85.64 % (178 survived, 14 suspicious) | 99.15 % (11 suspicious, see below) |
| report | 99.45 % (1 survived) | 100.00 % |
| platforms | 95.56 % (2 survived) | 100.00 % |
| plcverif | no mutants | no mutants |

### Counts

The builder listed 374 non-detected mutants (survived, suspicious, no tests).

| outcome | count |
|---|---|
| survived after triage | 0 |
| killed by a new or stronger test | at least 297 (374 minus the 77 below) |
| equivalent (pragma, 12 rows in `docs/mutation-exclusions.md`) and simplified away | 77 together: the mutant population fell from 3,512 to 3,435 (config -11, model -2, mutation -8, plans -7, app -46, platforms -3). mutmut does not say which of the removed mutants were pragma-skipped and which disappeared with simplified code, and some of them were already killed |
| blocked on an open question | 1: `analysis.tokens.x_tokenize__mutmut_5` (`!=` to `==` on the EOF test), a `timeout`. Blocked on question 10 (timeout scoring), counted as detected as before |
| still suspicious, consistently | 0 |

### Suspicious mutants

`suspicious` is mutmut's exit code 35: its worker process raised outside pytest. The set is not
stable: the builder saw 14 in `app` (6 in an earlier run), I saw 3 + 14, then 3 + 15, then 3 + 11,
each time with different mutant names. I reran every set once, singly: all 18 of the second run
and all 14 of the last run were `killed` on the rerun. No mutant is suspicious twice, so none is
grouped by a common cause and none is counted as killed on the strength of the first run. The cause
is not proven. Facts: the worker returns 35 for any exception raised before or around
`pytest.main`; the failures hit unrelated modules, mostly `app` and `config` (the two with the most
tests per mutant); and at the end of the session the C: volume was full (about 0 MB free, the WSL
disk image lives on it), which is a plausible cause of at least the last run. Not settled. Question
14 stays open: with these reruns, `suspicious` could be rerun by the gate instead of counted as
survived. The gate still scores it as not detected, as before, and passes on the margin.

### Equivalent mutants (`# pragma: no mutate`, each with a reason on the line)

Full arguments are in `docs/mutation-exclusions.md`. Each pragma sits on the one line (or one
argument line) of the mutated node, so the other mutants of the statement stay in the run.

1. `mutation/ids.py` `identity_key`: `ensure_ascii=False` -> `None` (both falsy).
2. `mutation/ids.py` `identity_key`: key separator `":"` of `separators`; the identity is a JSON
   array, which has no key/value pairs.
3. `mutation/ids.py` `mutant_id`: `encode("utf-8")` -> `"UTF-8"` (codec names are case-insensitive).
4. `model/source.py` `sha256_text`: same as 3.
5. `config/load.py` `parse_config`: `decode("utf-8")` -> `"UTF-8"`, same as 3.
6. `app/workspace.py` `save_session`: `.json.tmp` suffix; renamed away before anything can read it.
7. `app/workspace.py` `save_session`: `encoding` argument; the text is ASCII (`json.dumps` default
   escapes), and every encoding is an ASCII superset. `newline="\n"` is not pragma'd and is tested.
8. `app/workspace.py` `save_rendered`: manifest `encoding`, ASCII as in 7. The rendered files'
   `encoding` and `newline` are tested byte for byte.
9. `app/runlock.py` `_create`: `encoding`, ASCII as in 7.
10. `app/check.py` `init`: the `config_hash` argument of the fresh `Session`; `save_session`
    overwrites it with the config's hash.
11. `platforms/base.py` `PlatformRegistry.__getitem__`: `partition(":")` vs `rpartition(":")`; a
    location has one colon.
12. `platforms/codesys/__init__.py` `CodesysRunner.check`: default `baseline=True` -> `False` on a
    stub that only raises. Revisit when phase 4 replaces the body.

Rows 3 to 5 were first written on a line with other killable mutants and, after `ruff format`
exploded two of them, off the line of the node (one `model.source` survivor appeared in the second
full run). They now cover only the `encode`/`decode` statement (`aa0e299`).

Not a pragma: `mt4plc/textfile.py` holds `ENCODING = "utf-8"`. mutmut 3 mutates only code inside
functions, so the equivalent spelling mutant does not exist for the uses in `app/`, and the
killable `encoding=None` and dropped-argument mutants stay in the run.

### Bugs found

1. `Workspace.load_rendered` read the rendered files in text mode with the platform's newline
   translation, so a rendered file written with CRLF was read back with LF. The plan's rendered
   hash (`rendered_hash`) then differed after a reload, and the verdicts of a plan rendered once
   were reported stale. Fixed: the files are read as bytes and decoded as UTF-8. Test:
   `tests/unit/app/test_workspace.py::test_load_rendered_round_trips_and_reads_utf8`.
2. `RunLock` crashed with a decoding error when the lock file held bytes that are not text (a
   half-written or foreign file). Fixed: the lock file is read with `errors="replace"`. Test in `tests/unit/app/test_runlock.py`.
3. Text files (session, plan, rendered files, manifest, lock, merge output) had no explicit
   encoding or newline on some paths: on Windows they were cp1252 and CRLF, in the WSL clone UTF-8
   and LF, so the mutation run and the local run saw different code. Every text file is now UTF-8
   with LF (`ENCODING`, `newline="\n"` or `""` where bytes must survive). The new fixture
   `windows_text_defaults` (`tests/conftest.py`, applied to `tests/unit/app` by an autouse fixture)
   makes a missing argument visible on any OS.

### Simplified (dead or redundant logic shown by a mutant)

- `config/load.py`: `_platform` now returns the `[project]` table with the platform, which removes
  a second, redundant `_table(doc, "project")`.
- `app/workspace.py` `save_session`: `mkdir(parents=True)` removed (its parent, the workspace root, exists).
- `app/plans.py` `plan_render`: the explicit `origin` argument of `read_plan` was redundant; `plans/plan.py` `merge`: explicit `origin={"source": "human"}`
  is `TestPlan`'s default.
- `app/mutants.py` `exclude`: `by="user"` is `Exclusion`'s default.
- `app/selection.py` `read_ids`: `partition("#")[0]` instead of `split("#")[0]`.

None of these is in a copied module.

### Tests added and test tooling

161 more test cases (407 to 568 passed), in `tests/unit/{model,config,mutation,plans,report,app}`: the exact text and
context of format and usage errors (`tests.support.exact` builds an anchored `match=` pattern),
the `--json` shapes of each use case result, the filters of `list` and `report`, the stages and
the lock-file label of each use case, byte-for-byte session/manifest/rendered files, UTF-8 reads
under Windows defaults, the independence of suites when one baseline fails, and the replacement
skip of `/` and MOD inside a replacement list. One engine test replaces `replacements` by a stub so
that it does not depend on the provisional operator tables (question 5); the operator tables
themselves are untouched. `parse_origin` error tests match only the start of the message, so they do
not freeze the wording of the hint (question 11).

### Snapshots

None added or changed. `tests/e2e/__snapshots__/test_pipeline.ambr` was committed with CRLF line
endings; `.gitattributes` forces LF in the working tree and I normalised the line endings only
(no content change). All 4 snapshots pass.

### Blocked on open questions

- `analysis.tokens.x_tokenize__mutmut_5`: `timeout`, scored as detected (question 10). By
  inspection the mutant (`!=` to `==` on `Token.EOF`) also fails every test that tokenizes
  non-empty text (it returns an empty tuple), and hangs on empty text (EOF forever); I did not run
  it without the hang to confirm.
- No other survivor depended on an operator table (5), the exit code of a missing check or busy
  lock (2, 3; the CLI is not a mutated package), or the plan merge origin (11). The merge origin
  is the default of `TestPlan`, and the builder's existing test asserts it; no new test freezes it.

### Final `nox -s gates`

Run at `aa0e299`, mutants cache deleted first, `Session gates was successful in 3 minutes`.

```
568 passed, 4 xfailed in 23.14s   (4 snapshots passed)
Required test coverage of 90% reached. Total coverage: 99.25%
branch coverage per package (gate 95 %)
ok    config     100.00 %
ok    model      100.00 %
ok    analysis   100.00 %
ok    mutation   100.00 %
ok    plans      100.00 %
ok    app         99.76 %
ok    report     100.00 %
ok    plcverif   no code
gate passed
ANTLR sync check OK (8 files, ANTLR 4.13.2)
mutation score per package (gate 85 %)
ok    config      99.19 % (killed 368, suspicious 3)
ok    model      100.00 % (killed 1194)
ok    analysis   100.00 % (killed 14, timeout 1)
ok    mutation   100.00 % (killed 132)
ok    plans      100.00 % (killed 209)
ok    app         99.15 % (killed 1280, suspicious 11)
ok    report     100.00 % (killed 181)
ok    plcverif   no mutants
ok    platforms  100.00 % (killed 42)
gate passed
```

(The 14 `suspicious` of this run are all `killed` on a single rerun, see above.)

### For the §9.2 checkpoint

- `docs/mutation-exclusions.md`: 12 rows. Rows 10 to 12 are the weakest in kind (10 relies on
  `save_session` overwriting a field; 12 is a stub); the author may prefer to simplify 10 instead.
- The three bug fixes above, especially the UTF-8/LF rule for every text file.
- Question 14: the suspicious flake and the full C: volume (see above). Free disk before the next
  mutation run, and consider rerunning `suspicious` once in `tools/gates.py` rather than scoring it
  as survived.
- The `windows_text_defaults` fixture patches `Path.open` for the tests of `tests/unit/app`; it is a
  test-only device and has its own sanity tests.
- No new `TODO.md` items were added (I was told not to edit it); the items above are for the author.

## Review fixes

Fixes for the ten code-review findings on phase 1, on branch `phase-1-skeleton` (from `01470f2`).
For each finding a test reproducing the failure was written first and seen to fail against the
unchanged code; then the code was fixed and the test passes. Expected values come from the plan
text or are worked out by hand (§6.0). No CODESYS, c4-cli or PLC run was made (none needed). No
threshold, exclusion or pragma was added or loosened.

### Per finding

| # | Finding | Reproduced | Fix | Tests |
|---|---|---|---|---|
| 1 | `run` (and every other saving command) wrote back a stale session; duplicate run ids | yes: an exclusion saved during a run, a check or a generate was lost; a run that loaded the session before another run finished also got `r0001` and dropped the other run | `Workspace.update_session(change)`: read, change and write under `.mt4plc/session.lock`, an OS-level lock held for milliseconds (waits up to 30 s, then exit 4). `init`, `check`, `mutants generate/exclude`, `plan import/render` and `run` all save through it. `run` works out its selection again under the run lock from the session as it is then, takes the run id there (runs are only added under the run lock) and adds its record and rendered plans to the session as it is at the end. `mutants exclude` and `plan import` stay possible during a run (they do not take the run lock) | `tests/unit/app/test_usecases.py`: `test_an_exclusion_saved_during_a_run_is_kept`, `test_a_run_that_started_before_another_one_finished_keeps_it_and_gets_the_next_id`, `test_an_exclusion_saved_during_a_check_is_kept`, `test_an_exclusion_saved_during_generate_is_kept`, `test_a_mutant_excluded_before_the_run_takes_its_lock_is_not_run`, `test_a_selection_that_is_empty_once_the_run_lock_is_taken_runs_nothing`, `test_commands_that_save_before_init_create_nothing`, `test_a_session_lock_that_is_never_released_is_a_tool_failure`; `tests/unit/test_sysinfo.py::test_waiting_for_the_file_lock` |
| 2 | stale-lock takeover race in `runlock.py` | yes: with A's whole acquire forced in right after B read the stale record, both held the lock | `run.lock` is held with an OS lock on the file itself (`sysinfo.try_lock_file`: `msvcrt.locking` on one byte at offset `0x7FFF0000`, so the record stays readable; `flock` on POSIX), taken before the record is judged and written. Stale rules unchanged (dead pid on this host is replaced; live, other host or unreadable holder is busy). Release empties the file, then removes it (POSIX while still locked, Windows after closing); an empty lock file means free; a path that no longer names the opened file is reopened (3 attempts) | `tests/unit/app/test_runlock.py::test_two_takeovers_of_one_stale_lock_cannot_both_succeed` plus new tests for the new steps (empty file, reopen, give up, refused takeover lets go of the OS lock, removal after close, file left empty, release twice); `tests/unit/test_sysinfo.py`: the lock excludes another handle and another process, and dies with a killed holder |
| 3 | id collision between POUs dropped by `setdefault` | yes: a forced collision (Fn_Scale's first mutant given FB_Pump's id) was saved without error | every generated mutant reaches `check_unique`, which merges only equal identities | `test_generate_refuses_an_id_collision_between_two_pous` |
| 4 | `pid_alive` False for a live process on `ERROR_ACCESS_DENIED` | yes: `pid_alive(4)` (System process, non-admin) was False | `WinDLL(..., use_last_error=True)`; only `ERROR_INVALID_PARAMETER` (87) means dead | `tests/unit/test_sysinfo.py::test_a_live_process_that_may_not_be_queried_is_alive`, `test_a_pid_that_names_no_process_is_not_alive` |
| 5 | plan outside the config folder stored relative to the cwd | yes: recorded as `p.csv`, `plan render <id>` then failed | outside the config folder the absolute path is recorded (POSIX form) | `test_a_plan_imported_from_outside_by_a_relative_path_can_be_rendered_later` |
| 6 | `plan render <id>` renders whatever the file holds now; wrong path/origin in the record | yes: a changed file was rendered under the new id; render by path recorded `""` or the target's plan path | refuse when the re-read plan has another id (`<path> no longer holds plan <id> (it now holds <id>); import it again or render the file by its path`); `Workspace.render` takes the path actually read; the origin recorded at import is kept | `test_render_by_id_refuses_a_plan_file_that_changed_since_import`, `test_render_by_path_records_that_path_and_the_imported_origin`; `test_render_by_file_path` now expects `p.csv` |
| 7 | mutants of old sources still selected and reported `compile_error` | yes: after a line was inserted above `Spare := Demand - 1;`, `run --mutant` on the old ids ran them and recorded `compile_error` twice | **provisional** derived status `obsolete` (see below) | `test_mutants_the_current_sources_no_longer_produce_are_obsolete`, `test_a_mutant_whose_pou_is_gone_is_obsolete`, `test_an_obsolete_mutant_comes_back_with_its_source`, `tests/unit/model/test_status.py::test_obsolete_overrides_everything` |
| 8 | a new plan (or another `test`) does not make earlier verdicts stale | yes: after the plan changed and `check` rendered it, no verdict was stale; same after switching FB_Pump's `test` to TS_Conveyor | `run_verdict_stale`/`derive` also compare the run's test FB of each evaluating target with the target's current test FB (`Workspace.current_test_fbs`: the resolved test FB, or the one rendered from the plan the file holds now; unknown, for example not rendered yet, counts as changed; a target no longer configured counts as changed) | `test_a_changed_plan_makes_the_verdicts_of_its_target_stale`, `test_verdicts_go_stale_when_a_target_switches_to_another_test_fb`, model tests in `test_status.py`, `test_current_test_fbs_*` in `test_workspace.py` |
| 9 | `list --with-source` traceback for a removed POU; non-`Mt4plcError` escapes `main` | yes: `UnknownName` traceback; `RuntimeError` escaped `main` with no JSON on stdout | null `source`/`mutated` when the POU is gone (with `--with-source` both keys are always present); `main` turns any other exception into exit 4, `unexpected error: <Type>: <message>`, one JSON document under `--json`, an error line under `--json-events`, traceback on stderr | `test_list_with_source_after_the_pou_is_gone`, `tests/unit/cli/test_cli.py::test_list_with_source_json_after_a_pou_is_gone`, `test_an_unexpected_error_exits_4_without_breaking_json` |
| 10 | pragma check misses `# pragma no cover`, `# pragma:nocover` | yes: 7 spellings passed unflagged | match coverage.py's default exclusion regex (colon optional, space between `no` and `cover` optional) and mutmut 3's rule (comment holds `# pragma:` and `no mutate` anywhere), case-insensitively; with both pragmas in one comment the reason is the text after the last | `tests/tools/test_check_pragmas.py::test_every_spelling_the_tools_accept_needs_a_reason`, `test_both_pragmas_on_one_line_are_both_reported` |

Existing tests changed because the behaviour they pinned changed (not loosened): the old run-lock
tests of the create/unlink steps were replaced by tests of the new steps, and the empty-file case
left `test_an_unreadable_holder_is_busy` (empty now means free);
`test_import_from_outside_the_config_folder` expects the resolved POSIX path; the `Workspace.render` tests pass `path=`; the status lists and
report-score expectations gained `obsolete`; `test_status.py` passes the current test FBs.

### Snapshots (for review)

`tests/e2e/__snapshots__/test_pipeline.ambr`: both report snapshots gain `'obsolete': 0` in every
score and `obsolete 0` in the text score lines. Nothing else changed.

### Provisional choices (for the author's checkpoint)

1. **Obsolete mutants (finding 7; the plan is silent).** A mutant is `obsolete` when generating its
   POU's current source again (with the operators the session's mutants use, every replacement)
   does not give its id: the POU is gone, or the token moved or changed. `obsolete` overrides every
   other status, including `excluded`; `run` never selects it (not even with `--mutant`); scores
   count it in `total` and a new `obsolete` field but never score it; `mutants list`, `report` and
   `--status obsolete` show it. Nothing is deleted: when the sources produce the mutant again, its
   earlier verdict and exclusion come back. The report JSON schema (`mt4plc.report/0`) gained the
   field.
2. Session lock: `.mt4plc/session.lock`, never removed, waited for up to 30 s (`SESSION_LOCK_WAIT_S`);
   a timeout is a tool failure (exit 4).
3. An empty `run.lock` means free (release empties it before removing it; on Windows the file can
   stay behind if someone has it open). Windows releases the OS lock of a killed process shortly
   after, not at once: right after a crash the next run may be told "busy" for a moment.
4. A verdict whose evaluating target has no known current test FB (plan not rendered yet, test FB
   gone, target removed from the config) is stale.
5. `run` works out the selection twice (without the lock for `--dry-run` and the empty case, then
   under it); a selection that became empty under the lock ends like an empty one (no run id).
6. Unexpected exceptions: message `unexpected error: <Type>: <message>`, exit 4, traceback on stderr.
7. The OS lock primitives live in `sysinfo.py`, which stays outside the mutation run (one OS call per
   platform, one branch never runs on a given machine); `pid_alive` is still used for stale holders.

### Open questions

1. Obsolete mutants (provisional choice 1): keep this rule, or should regeneration remove them,
   re-map them to the moved token, or keep them selectable?
2. Should `obsolete` override `excluded` (current) or the other way round?
3. Should `mutants exclude` and `plan import` really be allowed during a run (current), or wait for
   the run lock?
4. The pragma check still ignores pragma text inside string literals, which coverage.py (a regex over
   the line) and mutmut would also honour there. Check strings too?

### Mutation run on the touched packages

`nox -s mutate -- app model mutation plans report` at `ea30ef2` (before triage), C: had 5.05 GB
free:

```
mutation score per package (gate 85 %)
ok    app         98.59 % (killed 1467, survived 6, suspicious 15)
ok    model       99.92 % (killed 1200, survived 1)
ok    mutation   100.00 % (killed 132)
ok    plans      100.00 % (killed 209)
ok    report     100.00 % (killed 185)
gate passed
```

Survivors and what was done (commit `35723e3`):

| Mutant | Kind | Action |
|---|---|---|
| `app.mutants.x_produced_ids__mutmut_10` (`continue` -> `break`) | a gone POU hid the POUs after it | test added |
| `app.mutants.x_produced_ids__mutmut_14`, `_17` (`skip_division_mod=None` / dropped) | equivalent: `False` is `generate`'s default and `None` is falsy | simplified: argument dropped |
| `app.runlock.x__read__mutmut_10` (`decode(ENCODING, ...)` -> `decode(...)`) | equivalent: `bytes.decode` is always UTF-8 | simplified: no argument (same for the record's `encode`) |
| `app.runlock.xǁRunLockǁrelease__mutmut_3`, `_4` (`removed = False` -> `None`/`True`) | dead store: both branches set it | simplified: pre-set removed |
| `model.status.x_run_verdict_stale__mutmut_13` (`continue` -> `break`) | an evaluator without a recorded target hid the next one | test added |

The 15 `suspicious` mutants of `app` (mutmut exit 35, see Triage, Suspicious mutants; question 14)
were not rerun: they count as not detected and the gate still passes.

### Final `nox -s gates`

Run at `35723e3`. **Incomplete:** the test half passed; the mutation half (all packages) was
stopped by Claude Code because the machine ran critically low on memory (1.2 GB of 13.8 GB free
afterwards), right after the WSL clone was updated to `35723e3` and before any mutant ran. It was
not started again: it has to be re-run (`nox -s gates`, or `nox -s mutate`) when memory allows.
An earlier attempt at the targeted mutation run had died with the session at 728/3635 mutants;
the run reported above is the complete re-run.

```
nox -s gates (test half, 35723e3)
================= 612 passed, 1 skipped, 4 xfailed in 31.50s ==================
Required test coverage of 90% reached. Total coverage: 99.09%
4 snapshots passed.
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
mutation half: stopped (low memory) before the first mutant; to be re-run
```

Mutation scores per package, last complete runs: `app` 98.59 %, `model` 99.92 %, `mutation`,
`plans`, `report` 100 % (above, at `ea30ef2`; the triage commit only adds tests or removes
equivalent code, so it can only raise them). `config`, `analysis`, `platforms` and `plcverif` were
not touched by the review fixes; their scores are those of the final phase 1 gates run (`aa0e299`).

### Commits

```
35723e3 triage: kill or simplify the survivors in the review-fix code
ea30ef2 mutants: an obsolete status for mutants the current sources no longer produce (provisional)
3439c82 session: every save is a read-change-write under a session lock; run ids under the run lock
c169d85 run lock: take it with an OS-level file lock, so a stale takeover is atomic
3922100 status: a verdict is stale when its target is now evaluated by another test FB
bce5e36 mutants list --with-source: null source for a POU that is gone; main: exit 4 on any error
4c4f3d1 plan render: refuse a plan file that changed since import; record the file read
eb02050 plan import: record a plan outside the config folder by its absolute path
f457b7b mutants generate: refuse an id collision between mutants of different POUs
76aed33 sysinfo: a live process that may not be queried is alive on Windows too
96e866d check_pragmas: see every pragma spelling coverage.py and mutmut accept
```

## Final gates (orchestrator, 2026-12-07, at 3338f51)

`nox -s gates` passed in 5 minutes after two machine-resource fixes to `tools/mutate_wsl.sh`:
WSL crash dumps of SIGXCPU-killed mutants are suppressed (`prlimit --core=1:1`, 01470f2; they had
filled C:), and mutmut runs at most 4 children (3338f51; 16 had exhausted RAM).

- Tests: 612 passed, 1 skipped, 4 xfailed (CODESYS contract cases, phases 2–4); 4 snapshots passed;
  total coverage 99.09 %.
- Branch coverage (gate 95 %): config, model, analysis, mutation, plans, report 100 %; app 99.90 %;
  plcverif no code.
- ANTLR sync check OK (8 files, 4.13.2).
- Mutation (gate 85 %): config 99.73 %, model 100 %, analysis 100 % (1 timeout, blocked on the
  timeout question), mutation 100 %, plans 100 %, app 99.66 %, report 100 %, platforms 100 %.
  No survivors. Not killed: 6 `suspicious` (config 1, app 5), a different set on every run;
  see the TODO item on rerunning `suspicious` once.

## Follow-ups after checkpoint 1

**Gate change: `suspicious` mutants are rerun once** (author decision; `tools/mutate_wsl.sh`,
`tools/gates.py`). After the main `mutmut run` and `mutmut results`, the script lists the mutants
reported `suspicious` (`python tools/gates.py suspicious <results>`) and reruns only those with
`mutmut run --max-children ${MT4PLC_MUTATE_JOBS:-4} <names>` under the same `prlimit --core=1:1`,
then rewrites `build-mutmut-results.txt` and scores as before. A mutant still `suspicious` after
the rerun counts as undetected, as before. Thresholds (85 %) and the scoring sets are unchanged.
Basis, from mutmut 3.10 (`mutmut/__main__.py`): `_run` skips a decided mutant only
`if not mutant_names and result is not None`, so named mutants are rerun; `_register_mutant_result`
overwrites `exit_code_by_key[name]` in the `.meta` file; so no clearing of `mutants/*.meta` is
needed. New parsing logic (`suspicious_mutants`, the `suspicious` gate command) is unit-tested in
`tests/tools/test_gates.py`.

**Scripted UTF-8/LF check**: `tests/e2e/test_pipeline.py::test_every_file_in_the_workspace_is_utf8_with_lf_endings`
runs init, check, mutants generate, plan import/merge/render, run and report on the fake platform
and checks every file under the workspace. Every file decodes as strict UTF-8; every file mt4plc
authored (`.mt4plc/`, plan outputs) has no CR. User sources (`src/`) and their mutated working
copies (`.mt4plc/work/`) keep the user's line endings (the sample `conveyor.st` is CRLF on
purpose) and are checked for UTF-8 only. No violation found; no writer changed.

**`nox -s gates` at 7ea0d82 (2026-12-07): passed in 7 minutes.** Tests: 615 passed, 1 skipped,
4 xfailed; total coverage 99.09 %; branch coverage per package 100 % (app 99.90 %); ANTLR sync OK.
Mutation (gate 85 %): the main run left 6 `suspicious`; the rerun killed all 6. config 100 %
(371 killed), model 100 % (1201), analysis 100 % (14 killed, 1 timeout), mutation 100 % (132),
plans 100 % (209), app 100 % (1480), report 100 % (185), platforms 100 % (42), plcverif no mutants.
No survivors.
