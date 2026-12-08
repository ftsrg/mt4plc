# Contract: `mt4plc.platforms.codesys.scriptengine` and `templates/` (copied, plan §9.0)

Writes and runs CODESYS 3.5 Script Engine jobs (IronPython scripts run by `CODESYS.exe
--runscript`): create a 3.5 project from converted CODESYS 4 sources, build it, and download, run
and collect the CoUnit report on the virtual PLC.

Source: the old tool, `adapters/script_builder.py` (`ScriptBuilder`), `adapters/codesys_adapter.py`
(`Codesys35Adapter`: script running, build validation, campaign run) and the three templates
`adapters/templates/{materialize_project,validate_build,run_campaign}_script.py.tmpl` at the pinned
commit. Changes: imports; the PLC login
comes from the environment of the CODESYS child process (`MT4PLC_CODESYS_USER`,
`MT4PLC_CODESYS_PASSWORD`), never from the script text; secrets are redacted from errors; only the
started process tree is killed (approved change: never `taskkill /IM CODESYS.exe`); the build
script writes the object inventory; the run script finds the device by a recursive search.

## `ScriptBuilder`

Each method returns the full script text; it raises `ValueError` when a required path is empty.

- `build_materialize_project_script(project_path, conversion_log_path, device_name, device_type,
  device_id, device_version, library_ids, library_placeholders, task_groups, objects)`:
  `objects` are `conversion.Codesys35ObjectSource`. The script creates a new 3.5 project at
  `project_path` with that device, adds the library placeholders and managed libraries, creates
  the task configuration (tasks, their `calls`), sets CoUnit's report path and xUnit buffer size,
  and creates each object in order (folders, parents first: `prg`/`fb`/`fn` POUs, `itf`
  interfaces, `meth` methods, `prop` properties with their `Get`/`Set` accessors, `alias` DUTs),
  setting declaration, implementation and accessor texts. It writes one log line per step to
  `conversion_log_path`: `DEVICE <name>`, `LIBRARY_PLACEHOLDER <p>`, `LIBRARY <id>`,
  `TASK_GROUP <g>`, `TASK <t>`, `PART <t> call <pou>`, `OBJECT <name>`, `PART <name>
  declaration|implementation|GET|SET`, `PART CoUnit ...`. Errors in the job are `RuntimeError`s
  in the script (unknown kind, missing parent, alias without base type, library not found).
  No base 3.5 project is needed.
- `build_validate_build_script(proj_path, messages_path, inventory_path)`: opens the project,
  writes the names of all objects (`project.get_children(True)`, one per line, ASCII with
  backslash escapes) to `inventory_path` **before** building, builds the active application, and
  writes `messages_path`: a header, `MESSAGES BEFORE BUILD`, `MESSAGES AFTER BUILD`, then
  `BUILD RESULT` with `PASSED` or `FAILED` and the error messages. It raises in the job when the
  build has errors, or when no completion message appears ("build produced no completion
  messages; build status is ambiguous").
- `build_run_campaign_script(proj_path, harnesses, gateway_name, device_address, result_path=...,
  with_credentials=True, remote_result_path="PlcLogic/coUnit_xunit_testresults.xml",
  messages_path=None)`: `harnesses` are names (or objects with `name`/`get_name()`); one without
  a name is a `ValueError`. The script opens the project, finds the device (`find('Device')`, else
  the first child with `is_device` in a recursive `get_children(True)`), selects the gateway by
  name (or the only one), sets gateway and address, logs in (with
  `online.set_specific_credentials(device, os.environ['MT4PLC_CODESYS_USER'],
  os.environ.get('MT4PLC_CODESYS_PASSWORD'))` when `with_credentials`), deletes the previous
  report on the PLC, downloads, cold-resets, starts, waits 60 s polling the exception bit (32) of
  the operating state, stops, uploads the report to `result_path`, logs out. It writes the phase
  (`opening project`, `logging in`, ..., `finalizing`) to `<messages_path>.phase` and the CODESYS
  messages to `messages_path` (default `<result_path>.codesys.log`). A runtime fault (exception
  state, or a timeout while the state is not 0) writes `RUNTIME ERROR: <error>` to the messages
  file and an empty report `<testsuites tests="0" errors="0" />`, and the job ends normally; any
  other failure is raised as `Campaign execution failed: ...`.
  The script text never contains a credential value.

## `Codesys35Adapter(binary_path, env=None, secrets=(), on_log=<ignore>)`

- `_run_script(project_path, script_content, ..., step_name)`: writes the script to a temp file
  (`mt4plc_codesys_<step>__*.py`), adds a completion marker and an error hook, and runs
  `CODESYS.exe --profile="<profile>" --project=<path> --runscript=<script> --noUI` through the
  shell with environment `env`. The profile is the only `*.profile.xml` in `<CODESYS>\..\Profiles`
  (several or none: `RuntimeError`). It waits for the marker or the process end, up to
  `SCRIPT_TIMEOUT_SECONDS` (900); on timeout it kills the process tree it started (`taskkill /F
  /T /PID <pid>`) and raises `RuntimeError`. A non-zero script result raises
  `RuntimeError("CODESYS script failed with exit code <n>. CODESYS output: ...")` including the
  script's traceback. Every message has each value in `secrets` replaced by `***`. Temp files are
  removed.
- `validate_project_build(project_path, messages_path, inventory_path)`: runs the build script;
  the "no completion messages" error is accepted when the CODESYS output says
  `Build complete -- 0 errors` (or `Compile complete -- 0 errors`) and has no `Build: Error:` /
  `Build: Fatal:` line, and then `CODESYS PROCESS OUTPUT ... BUILD RESULT PASSED` is appended to
  the messages file. Any other error is raised. A missing messages file afterwards is a
  `FileNotFoundError`.
- `run_campaign_in_project(project_path, harnesses, gateway_name, device_address, result_path,
  with_credentials=True, ..., messages_path=None) -> dict[(id, k), MutantStatus]`: a missing
  project file is a `FileNotFoundError`; no harnesses a `ValueError`. It deletes an old
  `result_path`, runs the campaign script, and raises `CodesysCampaignResultMissing` when no
  non-empty report was written; else returns `results.CoUnitResultParser().parse_xunit_statuses(
  result_path, check_baseline=False)`.

## Constants

- `RUNTIME_RESULT_PATH`: `PlcLogic/coUnit_xunit_testresults.xml`.
- `USER_VARIABLE`: the name `MT4PLC_CODESYS_USER`.
- `PASSWORD_VARIABLE`: the name `MT4PLC_CODESYS_PASSWORD` (a variable name, not a value).

## Fixtures

- Recorded old-tool outputs (`tests/fixtures/reference/RECORDED_OUTPUTS.md` section 2):
  `conversion.log` (materialize log lines), `c3_build.log` (the ambiguous-completion case,
  recovered as PASSED), `codesys_messages.log` and `.phase`.
- Phase 4 runs on R6 produce `p35_conversion.log`, `p35_build.log`, `p35_inventory.txt`,
  `codesys_messages.log` in the run's work folder (the runner copies them into the run's
  `workdir`); recorded copies are listed in `tests/fixtures/codesys_outputs/SOURCE.md`.
- Script text is testable without CODESYS: render with `ScriptBuilder` and check the parts above
  (paths, `repr` of the payload, no credential value). `_run_script` is testable with a stand-in
  executable.
