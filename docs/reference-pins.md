# Reference sources, pinned (2026-12-06)

The author chose "the latest version on this machine" of both repos. These are the commits that
copy-first (§9.0) code is taken from and that the phase 4 review diffs against.

| Source | Local path | Branch | Commit |
|---|---|---|---|
| Old tool (`plcmutation`) | `<USERPROFILE>\Egyetem\student-serban-bsc\new-src` | `feature/live-plcverif-analysis` | `89cd9615bd03d8f68a01dd395bf5f2516e4be6e4` |
| Measurement campaign | `<USERPROFILE>\Egyetem\2026-27-1\dipterv-meresek\measurement-campaign` | `master` | `1549d9883f1b672dcda50ec08de90fb1a4de16c1` |

**Uncommitted changes at pin time.** Neither touches code that will be copied:
- old repo: only `new-src/graphify-out/` (a generated knowledge graph; usable by agents for search);
- campaign: generated reports, `scratch/`, LLM feedback artefacts, and three modified
  `HUMAN_LAMBERT_W_*` plan CSVs. None of the R1–R5 plans is modified.

Copy from the committed version: `git -C <repo> show <commit>:<path>`.

## Reference projects (c4-ws)

All present under `<USERPROFILE>\c4-ws\`:

| # | Directory |
|---|---|
| R1 | `G4LTL_Example_IndustrialAutomation_Example4_simple` |
| R2 | `HUMAN_GEN_BIT_enhanced` |
| R3 | `human_plcbead_FT_AVG_enhanced` |
| R4 | `HUMAN_GEN_SIN_simple` |
| R5 | `HUMAN_DEC_TO_HEX_simple` |

## Machine facts

| Item | Value |
|---|---|
| CODESYS 3.5 | `C:\Program Files\CODESYS 3.5.21.50\CODESYS\Common\CODESYS.exe` |
| c4-cli | `C:\Program Files\CODESYS-4\c4-cli.exe` |
| PLCverif | `<USERPROFILE>\Egyetem\plcverif-cli\plcverif-clic.exe` |
| NuSMV | `<USERPROFILE>\Egyetem\nusmv\bin\NuSMV.exe` |
| Virtual PLC service | `CODESYS Control Win V3 - x64` (manual start; stopped by default) |
| Service start/stop | Not elevated: `sc.exe` is denied (interactive users lack start/stop rights on the service ACL). The campaign falls back to `GatewayPLC\CODESYSControlSysTray.exe start:` / `stop`, which goes through the `CODESYS ServiceControl` service. This is why admin rights were "never an issue". |
| WSL | `Ubuntu-24.04`, Python 3.12.3, uv installed |
| Windows Python | 3.14 system; the project uses 3.12 through uv |
