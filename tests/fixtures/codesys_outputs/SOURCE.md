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
