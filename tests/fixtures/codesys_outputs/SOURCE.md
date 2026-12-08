# Recorded CODESYS tool outputs (phase 4)

Copied with `python tools/scrub_recorded.py <source> <destination>`, which replaces the user name in
every `\Users\<name>\` path by `x` characters of the same length, so the line lengths (c4-cli wraps
at exactly 80 columns) stay as recorded. No other change. `<campaign>` is the campaign directory in
`docs/reference-pins.md`.

| File | Source | What it shows |
|---|---|---|
| `c4cli_r4_gate_type_errors.log` | `<campaign>/reports/error_logs/HUMAN_GEN_SIN_enhanced_pruned_generation.log` (the old tool's c4-cli gate log on R4's FB `GEN_SIN`, sibling pair; see `../reference/RECORDED_OUTPUTS.md` section 1) | 12 type errors (`Cannot convert type 'UDINT' to type 'TIME'` and back) in 4 mutant objects `GEN_SIN_Mut_<uuid>` (old-tool ids), locations wrapped at 80 columns, `Build complete -- 12 errors`, exit code 1 |
| `c4cli_r6_probe_errors.log` | phase 4 probe run on a copy of R6 under `C:\m4\exp3` (c4-cli `bootapp compile`, 2026-12-07; run log in `docs/phase-reports/phase-4.md`) | `Identifier '...' not defined` and `'...' is no component of '...'` errors, `Related position` lines, 20 errors; the last line is `tools/codesys_lock.py`'s own |
| `c4cli_r6_harness_ok.log` | phase 4 run: c4-cli `bootapp compile` of the generated two-target R6 harness under `C:\m4\h1` (2026-12-07) | a successful compile: `Build complete -- 0 errors, 0 warnings`, the `Code generator: ..., Version=3.5.22.30` line wrapped over two lines |
| `counit_r6_baseline_valve.xml` | phase 4, the first real `check` command on R6 (2026-12-08): the CoUnit xUnit report uploaded from the virtual PLC after the baseline run of target `FB_Valve` (harness with no mutants) | 4 test cases of `TS_Valve`, all `status="PASS"`, one `<testsuite>` named `CODESYS_Control_Win_V3_x64_v3_5_21_5.Application.MUT_RUNNER.fbTestSuiteReal_T1` (with the device and application prefix); one line, no final newline |
| `counit_r6_baseline_pump.xml` | same command, target `FB_Pump` | 3 test cases of `TS_Pump`, all `status="PASS"`; here the `<testsuite>` is named `MUT_RUNNER.fbTestSuiteReal_T1` (no prefix): CoUnit writes either form |
| `c4cli_r6_gate_type_errors.log` | phase 4, the first real `run` command on R6 (2026-12-08): the first c4-cli gate of the harness with all 29 mutants (`c4cli_gate_1.log` of the run's build folder) | the run's own log header (`Command:`, `Exit code: 1`, `STDOUT`/`STDERR`), 3 errors in `Mutants\FB_Valve_Mut_m_ed131edd.fb.st^\Call.meth.st` line 12 (R6's B9, a TIME-operand AOR), paths wrapped at 80 columns |
| `counit_r6_run_all.xml` | same `run` command: the CoUnit xUnit report uploaded after the PLC run (kept by the runner as `.mt4plc/work/r0001/counit.xml`) | 38 suites (`fbTestSuiteReal_T1/T2` and one `fbTestSuiteMutant_<id>_T<k>` per mutant and target; 24 for `FB_Valve`, 12 for `FB_Pump`, the 8 `Fn_Clamp` mutants in both), 139 test cases, 49 `<failure>`s, no `<error>`; suite names with the device/application prefix. The verdicts equal R6's `expected.toml` for all 28 mutants |
