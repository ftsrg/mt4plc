# Phase 0 smoke tests S1-S6

Run 2026-12-06/07 from a non-elevated Claude Code session (codesys-runner agent), main checkout, branch `master`.
Every CODESYS 3.5 / c4-cli / PLC command ran under `python tools/codesys_lock.py run --wait 1800 --label 'phase0 S<n> ...' -- <cmd>`.
Scripts: `tools/smoke/` (run with `uv run --no-project --python 3.12 --with python-dotenv python tools/smoke/<x>.py`).
S7 (guard hook `agent_type`) was not part of this task.

`tests/fixtures/reference/*/expected.toml` do not exist yet (phase 0 step 4), so there was nothing to compare against;
S1 only has the old repo's recorded build log from `c4-ws` as a reference (see S1).

## Summary

| Test | Command form | Duration | Result |
|---|---|---|---|
| S1 c4-cli build R1 | `c4-cli.exe bootapp compile <Application.iecapp^ dir> <outdir>` | 28.2 s (cached state), 23.8 s (clean) | OK, exit 0, "Build complete -- 0 errors, 0 warnings" |
| S1 c4-cli version | `c4-cli.exe version --verbose` | 6.5-7.1 s | OK, exit 0 (table, see below) |
| S2 CODESYS 3.5 headless | `CODESYS.exe --profile="CODESYS V3.5 SP21 Patch 5" [--project=<p>] --runscript=<s.py> --noUI` via `shell=True` | 24-30 s (A, no project), 21 s (B, with project) | OK, file written, process exits by itself, no dialog |
| S3 PLC restart | `sc.exe query` (state), systray `stop` / `start:` | 5.0 s start path, 9.9 s full restart incl. 3 s settle | OK, RUNNING, no UI/elevation prompt |
| S4 PLC login | Script Engine: open project, set gateway+address, `set_specific_credentials`, `online_device.connect()` | 36-46 s | OK for device-level login with `.env` credentials; wrong password rejected (negative control) |
| S5 mutmut in WSL | `wsl -d Ubuntu-24.04 -- bash -lc 'bash .../s5_mutmut_wsl.sh'` | 2.5 s for `mutmut run` | OK, mutmut 3.10.0, 9 mutants: 5 killed, 4 survived (as designed) |
| S6 ANTLR | `uvx --from antlr4-tools antlr4 -v 4.13.2 -Dlanguage=Python3 -listener -visitor -o out st.g4` | 9.3 s (first run, downloads jar) | OK, regenerated output identical to committed (except header line) |

## S1 c4-cli build

- Old repo form (`codesys4_cli.py` `Codesys4Cli.compile`, pin `89cd961`): `[c4-cli.exe, "bootapp", "compile", <application dir>, <target dir>, *extra_args]`,
  `subprocess.run(capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)`. The application dir is
  `<project>/<name>.fbsdev/Application.iecapp^` (a directory whose name ends in a caret; a sibling file `Application.iecapp` exists, 2 bytes).
  Paths are given without the `\\?\` prefix. Diagnostics: parsed from stdout+stderr with a regex over lines containing `error|fatal|warning`; plus `Build complete -- N errors`.
  The log is written by the caller (`Command:`, `Exit code:`, `STDOUT`, `STDERR`).
- Exact command run (R1 copy in `C:\s1_xxxx\R1\...`):
  `"C:\Program Files\CODESYS-4\c4-cli.exe" bootapp compile C:\s1_83vfyvdk\R1\G4LTL_Example_IndustrialAutomation_Example4_simple.fbsdev\Application.iecapp^ C:\s1_83vfyvdk\out`
- Run 1 (copy including the cached `.compileContexts`, `.intermediate`, `.bootapp`): start 2026-12-06T23:53:45, **28.2 s wall**, exit 0.
  stdout: "The application is up to date", "Build complete -- 0 errors, 0 warnings : Ready for download", "Compilation successful: 00:00:00.74", "BootApp finished: 00:00:00.95".
  Output dir contains `Application.app`, `Application.crc`. stderr empty.
- Run 2 (same copy with those three cache directories removed, to mimic fixtures that carry no `.compileinfo`/`.bootinfo*`): start 23:54:28, **23.8 s wall**, exit 0.
  A real compile happened ("Typify code... Generate code... Build complete -- 0 errors, 0 warnings", "Compilation successful: 00:00:04.95", "BootApp finished: 00:00:05.09").
  Output `Application.app`, `Application.crc`.
- The c4-cli's own reported times are 1-5 s, but the process takes 24-28 s of wall time, so roughly 20 s is fixed start-up overhead per invocation. This matters for the per-mutant time budget.
- Diagnostics appear on **stdout** (stderr stayed empty). Long paths are wrapped at about 80 columns in stdout (the old classifier compensates for this).
- Matches the old repo's recorded log for R1 (`mutation_output/codesys4/codesys4-original-build.log`: exit 0, 0 errors 0 warnings, same layout of output lines, code generator 3.5.22.30).
- `c4-cli version --verbose`: exit 0, 6.5-7.1 s, a table of 27 components. Relevant: `CODESYS.C4.Compiler.C4CompilerComponentDefinition 3.5.22.30`,
  `_3S.CoDeSys.Codex86_64... 3.5.22.30`, `Code386 3.5.22.30`, `CodeARM 4.0.4.0`, `CodeARM64 4.0.2.0`, `RISCFrontEnd 4.0.3.0`; the remaining `CODESYS.C4.*` modules are 1.0.0.0 (Ladder 0.1.0.0, Modbus 0.1.0.0).
  There is no single "c4-cli version" line, so "the c4-cli version" for recording purposes should be the compiler component 3.5.22.30 (open question 1).
- Surprise: **MAX_PATH**. A plain `shutil.copytree` of the R1 project into `%TEMP%` fails (`WinError 3`) because of the long `.library-cache` and `.compileContexts` paths. A short scratch root (`C:\sN_xxxx`) plus the `\\?\` prefix on the copy works. The fixture copy code and any per-mutant work dir need a short root (the old code uses `to_extended_path` for its own file work but passes plain paths to c4-cli).
- The R1 source project under `<USERPROFILE>\c4-ws\` was only read (copied), never written.

## S2 CODESYS 3.5 headless

- Old repo form (`codesys_adapter.py` `_run_script`): command list `[CODESYS.exe, "--profile", <name>, "--project=<p>", "--runscript=<script>", ("--scriptargs", json), "--noUI"]`; when headless it is turned into one string with `subprocess.list2cmdline`,
  with `--profile "<name>"` rewritten to `--profile="<name>"`, and started with `Popen(..., shell=True, stdout=PIPE, stderr=PIPE)`. The profile name is taken from the single `*.profile.xml` in `<CODESYS install>\Profiles` (here `CODESYS V3.5 SP21 Patch 5`); more than one profile -> error.
  The script is wrapped so it writes a marker file and a traceback file, then `system.exit(code)`; the driver polls for the marker and **kills the process it started** if still alive (the IDE host may linger after `system.exit`).
- Run A (no `--project`; script writes a file and creates + saves a project): command
  `"C:\Program Files\CODESYS 3.5.21.50\CODESYS\Common\CODESYS.exe" --profile="CODESYS V3.5 SP21 Patch 5" --runscript=C:\s2_...\A.py --noUI`; start 2026-12-06T23:56:40. Marker after 24.3 s, process ended 24.8 s, exit 0, output file written. (First attempt: 29.9 s / 30.6 s.)
- Run B (with `--project=<the project A created>`): marker after 20.6 s, process ended 21.8 s, exit 0, file written.
- No dialog, no blocking, stdout and stderr empty. In both runs the process exited by itself within about 1 s of the marker (no kill needed), so the "lingering host" case was not observed here.
- Surprise: with `--project=...` on the command line, `projects.primary` was `None` inside the script in S4 (project from a copy of an older `.project`), so the old template's fallback `projects.open(path, None, True)` is needed. Not seen in run B of S2 (the script there did not touch projects.primary).
- Start-up cost is 20-30 s per CODESYS 3.5 process.

## S3 virtual PLC restart

- Campaign form (`plcmutation_adapter.py`, pin `1549d98`): status by parsing `sc.exe query "<service>"` for `STATE`; stop: `sc.exe stop` then, on failure, `<systray> stop`; start: `sc.exe start` then, on failure, `<systray> start:`; poll for state each 0.5 s (timeout 20 s); settle 3 s. The campaign first runs `taskkill /F /IM CODESYS.exe` (`_cleanup_headless_codesys`) which would kill **other sessions'** CODESYS 3.5 processes. I did not run it; see open question 2.
- Systray binary: `C:\Program Files\CODESYS 3.5.21.50\GatewayPLC\CODESYSControlSysTray.exe` (exists).
- Run 1 (service was STOPPED): `sc.exe stop` rc=5 (Access is denied), `sc.exe start` rc=5 (Access is denied), systray `start:` rc=1 (empty output) yet the service reached RUNNING 2.2 s after the systray call (3.75 s total). Final RUNNING after settle.
- Run 2 (service RUNNING, full restart): `sc.exe stop` rc=5; systray `stop` rc=0, STOPPED 3.4 s later; `sc.exe start` rc=5; systray `start:` rc=1, RUNNING after 1.2 s more (5.98 s from start); settle 3 s; total 9.9 s. Final status RUNNING.
- No UI or elevation prompt on either route. Note the exit code of `systray start:` is 1 although it works, so the code must judge success by polling the state, not by the return code (the campaign does that).
- Left RUNNING (verified with `sc.exe query` after all other tests).

## S4 PLC login

- Where the old code gets the values: gateway name `Gateway-1` and device address `0001` are defaults in `core/config.py` (`codesys_gateway_name`, `codesys_device_address`) and the script builder `build_run_campaign_script`; they fill `__GATEWAY_NAME__` / `__DEVICE_ADDRESS__` in `templates/run_campaign_script.py.tmpl`. Credentials go through a JSON file (`username`, `password`, written by the campaign adapter's `ensure_credentials_file`) read in the generated script and applied with `online.set_specific_credentials(online_device.device, user, password)`.
  In the old repo a login only happens inside the full "compile, download, run" script (`online_application.login(0, True)` after `create_online_application` and `set_gateway_and_address`).
- Smallest step I could build with a small Script Engine script (`tools/smoke/s4_plc_login.py`): open a copy of an existing CODESYS 3.5 project that has a CODESYS Control Win V3 x64 device (copy of `codesys35-ws/LLM_CodeGen-TestGen/LLM_CodeGen-TestGen.project`, which I only read), find the device, check that `online.gateways` contains `Gateway-1`,
  `device.set_gateway_and_address(gateway.guid, "0001")`, `online.create_online_device(device)`, `online.set_specific_credentials(...)` with `MT4PLC_CODESYS_USER`/`MT4PLC_CODESYS_PASSWORD` from `.env` (passed to the child process through environment variables, never printed), `online_device.connect()`, read `connected` and `current_logged_on_username`, disconnect, close without saving.
- Result (PLC RUNNING): `gateways: ['Gateway-1']`, gateway GUID usable, `connected: True`, `current_logged_on_username` equals the configured user. 44.6 s wall, exit 0. Negative control with a deliberately wrong secret, `od.connect()` raised `Exception: Invalid user authentication on the target`, exit 1, 36.4 s. So the PLC does enforce the credentials and the device-level login really validates them.
- This is a **device** login, not an **application** login. An application login (`online_application.login`) needs a compiled application on the PLC (it requires a download/online change). I did not build that; a full proof would be to run the old campaign path on a tiny project. See open question 3.
- Surprises (each cost a retry): (a) `projects.primary` is `None` even with `--project=` on the command line, so the script has to `projects.open(path, None, True)`; (b) `project.find("Device", True)` returned `[]` for this project (the device is named `CODESYS_Control_Win_V3_x64`); the old template's fallback (`get_children(...)` filtered by `is_device`) is required, and it needs `get_children(True)` (recursive) here, whereas the old template uses `get_children(False)`; (c) the first attempts were 90 s and 46 s because of the failing script path; the working one is 36-46 s.

## S5 mutmut in WSL

- Command: `wsl -d Ubuntu-24.04 -- bash -lc 'bash <USERPROFILE>/Egyetem/mt4plc/tools/smoke/s5_mutmut_wsl.sh'`. The script creates `~/mt4plc_s5_XXXX` (WSL home, not /mnt/c), a hatchling package `toy` (3 functions) with pytest tests (one test deliberately weak), `uv venv --python 3.12`, `uv pip install mutmut pytest -e .`, `mutmut run`, `mutmut results`, `mutmut show`, and removes the directory with an `EXIT` trap. Verified afterwards that no `mt4plc_s5_*` remains in the WSL home.
- Versions: uv 0.13.13 (WSL), Python 3.12.3, **mutmut 3.10.0** (unpinned install resolved to this).
- Result: "2 files mutated, 0 ignored", 9/9 mutants run in about 2.5 s (`real 0m2.4-2.6s`): killed 5, survived 4 (all in the deliberately weakly tested `sign`). `mutmut results` lists only survivors (`toy.calc.x_sign__mutmut_2: survived`, ...); `mutmut show <name>` prints the diff.
- Things that needed fixing:
  1. mutmut 3.10 deprecates the old config keys: `paths_to_mutate` -> `source_paths`, and `tests_dir` -> `pytest_add_cli_args_test_selection` (a UserWarning is printed). The new keys work (`[tool.mutmut]` in `pyproject.toml`).
  2. Windows quirk: a shell script written by Windows Python in text mode has CRLF line endings, which broke the script in WSL (`cd $'toy\r'`). The script must be LF (git here has autocrlf, so `.gitattributes` should force `eol=lf` for `*.sh`). The failed attempt also left a stray `tools/smoke/toy` directory with CR-suffixed names, which I removed.
  3. The 2 "files mutated" includes `__init__.py`; no impact.
- mutmut ran fine from the Windows side through `wsl -d ... bash -lc`. Output is a TTY-style spinner stream; when parsing, use `mutmut results` / `mutmut export-cicd-stats` rather than the progress line.

## S6 ANTLR

- Old repo grammar: `src/plcmutation/parser/grammar/st.g4` (`grammar st;`). Generated files: `src/plcmutation/parser/generated/st/` = `stLexer.py`, `stParser.py`, `stListener.py`, `stVisitor.py`, plus `st.interp`, `st.tokens`, `stLexer.interp`, `stLexer.tokens`.
- Header of the committed `stParser.py` and `stLexer.py`: `# Generated from <USERPROFILE>/Egyetem/student-serban-bsc/new-src/src/plcmutation/parser/grammar/st.g4 by ANTLR 4.13.2` (a personal absolute path; the plan's copy must rewrite or strip it).
- Dependencies: `antlr4-python3-runtime>=4.13,<5.0` (installed here 4.13.2); `antlr4-tools>=0.2.1` in the dev extra. `scripts/generate_st_antlr.py` defaults to `--antlr-version 4.13.2`, so tool and runtime versions match.
- Java on this machine: Temurin OpenJDK **25.0.4.1** (`C:\Program Files\Eclipse Adoptium\jdk-25.0.4.101-hotspot`). `uvx --from antlr4-tools antlr4 -v 4.13.2 -Dlanguage=Python3 -listener -visitor -o out st.g4` worked in a temp dir with the grammar copied in (9.3 s; it downloaded the 4.13.2 jar into `~/.m2`, so it needs network the first time). No errors or warnings printed.
- Comparison (8 files): the four `.py` files are identical to the committed ones after ignoring the first (header) line; the four `.interp`/`.tokens` files are byte-identical (line endings normalised). So the committed parser is exactly what ANTLR 4.13.2 generates from the committed `st.g4`.
- Stale or odd things in the old repo, not mine to fix: `grammar/.antlr/stParser.java` and friends are committed and say ANTLR 4.13.1 (leftover IDE output); `scripts/generate_st_antlr.py` validates `STLexer.py`/`STParser.py` (upper case) while the grammar is `st` and the files are `stLexer.py` (works on Windows only because of the case-insensitive file system, and the script's docstring says `ST.g4`). Nothing was copied into mt4plc.
- The S6 line in `docs/agent-execution.md` ("ANTLR tool version matches the old repo's `antlr4-python3-runtime` (>=4.13)") holds: tool 4.13.2, runtime 4.13.2.

## Clean-up and housekeeping

- All scratch directories `C:\s1_*`, `C:\s2_*`, `C:\s4_*`, the `%TEMP%` leftovers and the S6 temp dir were removed. The `C:\s1_if3lq2ha` one was an empty leftover of the first failed S1 run.
- Nothing under `<USERPROFILE>\c4-ws\` was modified. No `.env` content was printed or committed. After S2 the process list showed no CODESYS 3.5 process, only the systray process; I did not re-check after S4.
- Two `rm` commands (a glob under `C:\` and a glob under `tools/smoke`) were refused by the safety check; I redid the removals through exact paths.

## Open questions

1. **What is "the c4-cli version" to record?** `c4-cli version --verbose` prints a table of 27 component versions with no single product version. I would record the `CODESYS.C4.Compiler` component (3.5.22.30), but that is my guess.
2. **Cleanup of orphaned CODESYS 3.5 processes.** The campaign's `restart_codesys_control_service` begins with `taskkill /F /IM CODESYS.exe`, which kills every CODESYS 3.5 process on the machine, including another agent's. Under the lock that should be safe in practice, but is it acceptable for mt4plc, or should the runner only kill the PID it started (what the old `_run_script` does)? I used only the latter.
3. **Application-level login.** I proved a device-level login (credentials checked by the PLC; wrong password rejected). Proving `online_application.login` needs a compiled application and a download (the old `run_campaign_script.py.tmpl` path: build, `create_online_application`, `login(0, True)`, `source_download`, reset, start). That is more than a small script, so I did not build it. Do you want it run (e.g. once on R1 after the R1 fixture exists) as part of S4, or is the device-level proof enough?
4. **Which `.project` for the plan's R-projects at the 3.5 side?** The S4 proof used a copy of an old `LLM_CodeGen-TestGen.project` from the campaign workspace, because no 3.5 `.project` for R1-R5 exists under `c4-ws` (those are c4 `.fbsdev` directories). The plan's `codesys` platform will need its own project source; I do not know where it comes from, so S4 is not yet an R-project proof.
5. **Cold start cost.** c4-cli takes 24-28 s per call and CODESYS 3.5 20-30 s per start, versus 1-5 s of actual compile/script work. Is there a supported way to keep one process alive (c4-cli has a JSON-RPC service component in `version --verbose`, `JsonRpcService`), or should the plan's time budgets assume this overhead? I did not investigate.
6. **MAX_PATH.** Long project paths exceed 260 characters when the project is copied into the usual temp locations; c4-cli itself worked on a `C:\sN_xxxx` short path without the `\\?\` prefix. Is long-path support (registry/manifest) enabled system-wide on this machine? I did not check; the plan's work-directory layout should assume it is not.
7. **`.gitattributes` for `*.sh` (eol=lf).** Windows-written shell scripts break in WSL (S5). I did not add a `.gitattributes` (not in my allowed file set); someone should.
