# Recorded tool outputs: inventory for the plan 6.1 tool-boundary tests

**Inventory only: nothing listed here has been copied** (except where it says "in the fixture").
`<c4-ws>` and `<campaign>` are the directories in `docs/reference-pins.md`; `<pair>` is the c4-ws
directory name of the fixture (`R1`..`R5`, see each `SOURCE.md`). `<mo>` = `<c4-ws>/<pair>/mutation_output`.

**Path warning.** Almost all of these files contain absolute personal paths (the author's user
profile, `c4-ws`, the old repo, the CODESYS temp scripts). Copying any of them needs the author's
decision on scrubbing (phase 0 report, open question 1). Sizes are bytes.

## 1. c4-cli (CODESYS 4) build output

| What | Path | Size | Fixture | Notes |
|---|---|---|---|---|
| Successful `c4-cli bootapp compile` of the original project (`Build complete -- 0 errors, 0 warnings`) | `<mo>/codesys4/codesys4-original-build.log` | R1 1113, R2 945, R3 1489, R4 2774, R5 951 | R1-R5 | Command line, exit code, STDOUT, STDERR sections. Positive case |
| **Compile errors on TIME operands** (`Cannot convert type 'UDINT' to type 'TIME'`, `Cannot convert type 'TIME' to type 'UDINT'`, with `(line, col, length)` and the mutant file) | `<campaign>/reports/error_logs/HUMAN_GEN_SIN_enhanced_pruned_generation.log` (3909) and `HUMAN_GEN_SIN_gpt4_simple_pruned_generation.log` (3951) | 3.9 kB each | **R4's FB (`GEN_SIN`), but from sibling pairs** `_enhanced_pruned` and `_gpt4_simple_pruned` | `Exit code: 1`. The same 4 mutants as R4's exclusions. R4's own c4-ws has **no** compile-error log (the 4 mutants were excluded by hand "mirrored from GEN_SIN_enhanced_pruned" before R4's last run). The companion `HUMAN_GEN_SIN_*_pruned.txt` (about 1.1 kB each) is the old tool's traceback |
| Other c4-cli compile-error logs (non-reference pairs) | `<campaign>/reports/error_logs/HUMAN_SEQUENCE_8_*_generation.log` (4 files) and `HUMAN_CRC_GEN_enhanced_generation.log` | 160 kB for the whole `error_logs/` folder (13 files) | none (other pairs) | Possible extra error classes; not looked at in detail |
| c4-cli library resolve/restore output | no recorded file | | | Produced fresh in phase 0 (see the phase report): `library restore` fetches libraries and prints `Fetched '<lib>' from '<source>'`, then `Finished processing 32 libraries.` |
| c4-cli failure for a project without device descriptions | no recorded file | | | Produced in phase 0 when `Devices/.devDesc-cache` was missing: `Cannot build device tree connector format due to missing device descriptions`, `Pre-build checks failed. Aborting compilation.`, exit 1. Cheap to reproduce, so it can be recorded later |

## 2. CODESYS 3.5 messages and conversion logs

| What | Path | Size | Fixture | Notes |
|---|---|---|---|---|
| 3.5 build validation of the converted (original) project | `<mo>/codesys4/c3_build.log` | R1 1369, R2 1341, R3 1348, R4 1339, R5 1342 | R1-R5 | Message dump: `Build: Text: C0: ...`, `Compile complete -- 0 errors, 0 warnings`, plus the known ambiguity: `RuntimeError: CODESYS 3.5 build produced no completion messages; build status is ambiguous` then `BUILD RESULT PASSED`. This is the "headless Script Engine does not expose build messages" case |
| Same, for the mutated (harness) project | `<mo>/codesys4/mutated_c3_build.log` | 1377, 1349, 1356, 1347, 1350 | R1-R5 | |
| 4 to 3.5 materialization log (`DEVICE`, `LIBRARY_PLACEHOLDER`, `OBJECT`, `PART` lines) | `<mo>/codesys4/conversion.log`, `mutated_conversion.log` | conversion 1293, 2441, 1658, 2045, 1701; mutated 55732, 32630, 17930, 18014, 8297 | R1-R5 | Input to the materializer tests |
| Message-capture file written by the runner (`Captured at`, `OperatingState: 4097`) and its phase file (`finalizing`) | `<mo>/reports/codesys_messages.log` (56), `codesys_messages.log.phase` (12) | tiny | R1-R5 | Little content; mainly the `OperatingState` value |
| Job / result JSON of the Script Engine runs | not found in c4-ws | | | The old tool wrote them to `%TEMP%` (`plcmutation_codesys_validate_build__*.py` is named in the logs). Not archived. Phase 4 will record fresh ones |

## 3. CoUnit xUnit result files

| What | Path | Size | Fixture | Notes |
|---|---|---|---|---|
| Raw xUnit XML of the `MUT_RUNNER` run (original suite plus one suite per mutant, `status="PASS"`/`"FAIL"`, `<failure message=... type=...>`) | `<mo>/reports/raw_counit_results.xml` | R1 132560, R2 52761, R3 69577, R4 35826, R5 45172 | R1-R5 | Header shows `<testsuites disabled="" failures="N" tests="M">` (R4: 79/77, R5: 128 FAIL / 76 PASS). R5 failure messages look like `Test1 failed for HexString` with `type="STRING"`. Suite names: `...Application.MUT_RUNNER.fbTestSuiteReal` and `...fbTestSuiteMutant_<uuid with underscores>` |

## 4. Runtime faults and hangs (R5)

| What | Path | Size | Notes |
|---|---|---|---|
| Hang evidence | `<campaign>/reports/timeout_suspects_20261031.md` | 8328 | Static analysis, not a tool log: for `HUMAN_DEC_TO_HEX_simple` "19 mutants, status {'unknown': 19}, loops at lines [27, 42]" |
| The first R5 run that hung | DB row `MUT_DEC_TO_HEX_iter0_1793406245` (status `needs_intervention`, 19 live, 2026-10-31 00:24) | | The raw output of the hang itself (PLC unresponsive, run aborted) was **not found as a file**; c4-ws `saves/2026-10-31_01-2*.json` only record `phase: EXECUTED` |
| The 8 excluded loop mutants | `campaign.db`, `mutant_results.status = 'excluded'` for `MUT_DEC_TO_HEX_iter0_1793548458`; positions in `R5_dec_to_hex/expected.toml` | | `manual_exclusions.jsonl` has the same 8 mutants only for `_enhanced` and `_gpt4_simple` (reason: "mutant causes a hang; identified by the author in DEC_TO_HEX_simple") |
| Runtime fault after a run (non-hang) | not found | | Gap for the 6.1 "runtime faults" tests. Needs a fresh recording, or one hang provoked deliberately in phase 4 |

## 5. PLCverif logs per outcome class

Per mutant directory: `<mo>/plcverif-analysis/<mutant-uuid>/`. Counts are from `plcverif_results`
(latest analysis, `t60`). Sizes are per file.

| Outcome class | Fixture | Mutants | Files present | Sizes | Notes |
|---|---|---|---|---|---|
| `equivalent` | R1 | 16 | `mutant-<id8>.cli.log`, `adapter_stdout.txt`, `*.smv`, `*.smv.cex`, `*.req-cfd.txt`, `.scl`, `tests.csv`, ... | cli.log 2834; smv about 17-18 kB; `.smv.cex` 62 | The `.cex` is 62 bytes, i.e. empty (no counterexample) |
| `counterexample` | R1 | 39 | same | cli.log 2834; smv about 18 kB; `.smv.cex` 8533-8581; `cex_rows` 12 | |
| `nusmv_timeout` (the plan's "timeout") | R2 | 1 (`fb465ed5-fe03-418d-9153-e7c7abcdc92d`) | cli.log, adapter_stdout, smv, no `.cex` | cli.log 2451; smv 21001; adapter_stdout 518; runtime 70.45 s | |
| `parse_error` | R3 | 3 (`5d4dbbcd...`, `6dd46ef2...`, `a0d9bf3f...`) | cli.log, adapter_stdout | cli.log 3643-3732; adapter_stdout 1100 | adapter_stdout ends `Unsupported PLCverif verification result: error`; the PLCverif message is in `.cli.log` |
| `source_generation_error` | R3 | 10 | adapter_stdout only (no PLCverif run) | 1119-1125 | **This is the old tool's own failure**, not PLCverif output: `Codesys4MutationError: Mutation token mismatch in DELAY at 22:23: expected '-', found ''` (helper-POU positions). Relevant for the rewrite's `mutate_helpers` position mapping |
| `number_format`, `empty_nusmv_output`, `other_error` | none of R1-R5 | 0 | | | Classes in the DB schema that no reference project exercises. Other campaign pairs have them (`<campaign>/reports/plcverif_outcomes_snapshot_20261031.csv`, 81860 bytes, columns `project, mutant_id, outcome, runtime_s, cex_rows, detail, construct`) |

**In the fixture since phase 5:** `adapter_stdout.txt`, `*.cli.log`, `*.report.html`, R3's `dependencies/` and the
analysis `summary.json` (as `<fixture>/plcverif/summary.json`), copied by `copy_plcverif_logs.py` with the user profile
folder replaced by `<USERPROFILE>` (author decision 2026-12-07). R3's 10 `source_generation_error` mutants have only
`adapter_stdout.txt`. Not copied: `*.smv.script`. Clean from the start (phase 0): `*.smv`, `*.smv.cex`,
`*.req-cfd.txt`, `*.scl`, `tests.csv`.

R1 also has `<mo>/plcverif-full-analysis/20261031-022004/` (49 MB, an older run of the same
mutants) and `plcverif-analysis/mutant-<id8>/` (a stray directory); neither is used.

## 6. Other recorded results (not tool output, useful as cross-checks)

- `<campaign>/reports/mutation_saves/<pair>/iter0/latest.json` (R1 50458, R2 14910, R3 14066, R4 16376, R5 11699 bytes): the old tool's full mutant list with locations, statuses and the settings of the run (`skip_division_mod_mutants`, `active_operators`, `excluded_mutant_ids`). Has absolute paths in `environment`.
- `<mo>/latest_report.html` and `<campaign>/reports/mutation_saves/<pair>/iter0/report.html`: the old HTML line-score report (R1 33479, R2 24346, R3 24710, R4 19435, R5 15875 bytes).
