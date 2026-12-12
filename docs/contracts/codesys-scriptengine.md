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
script writes the object inventory; the run script finds the device by a recursive search. Fixes
after the clean-room review (phase 4 report): one-pass template substitution, an empty project
path is refused, the job's output is drained while waiting, the job script is written with LF.

## `ScriptBuilder`

Each method returns the full script text; it raises `ValueError` when a required path is empty:
`project_path` and `conversion_log_path` (materialize); `proj_path`, `messages_path` and
`inventory_path` (validate build); `proj_path`, `result_path` and `remote_result_path` (run
campaign; the empty `proj_path` check was added after the clean-room review: before it, a script
was rendered). Placeholders in a template are substituted in one pass: a value that
itself contains a placeholder name (e.g. a library id `__OBJECTS__`) is inserted literally,
never substituted again (fixed after the clean-room review).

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

- `_run_script(project_path, script_content, script_args=None, profile_name=None,
  extra_args=None, step_name="script") -> subprocess.CompletedProcess[str]`:
  - **Script file.** Writes the script to a temp file `mt4plc_codesys_<step>__*.py` (`<step>` =
    `step_name` with every character other than a letter, digit, `_` or `-` replaced by `_`,
    `_` stripped from both ends; empty -> `script`), UTF-8 with LF line endings. It prepends
    `import traceback` and an error hook, and then, in front of everything, a
    `# -*- coding: utf-8 -*-` line. Corrected after the second clean-room review: the copied
    check "unless one of the first two lines declares it" runs on the text after the error hook
    was prepended, whose first lines are `import traceback` and the hook, so the line is **always**
    added, also when the given script declares the coding itself on line 1 or 2 (that declaration
    then follows on a later line, where it has no effect (PEP 263: only lines 1-2 count); only
    the added first line takes effect, so the behaviour is kept). In the script, `except Exception:` followed by
    `exit_code = 1` additionally writes the traceback to a temp error file.
  - **Completion marker.** The temp path `mt4plc_codesys_done_*.marker` does not exist at the
    start. The generated job itself writes it, just before ending: before each
    `    system.exit(code)` the line writes `str(code)`, before `system.exit(0)` it writes `0`,
    before `    system.exit(1)` it writes `1` (text replacement in the script; the three
    templates end through these calls). A script without such a call never writes the marker.
  - **Command.** `[binary, "--profile", <profile>, "--project=<project>", "--runscript=<script>",
    ("--scriptargs", json.dumps(script_args)) if script_args, *extra_args]`, with `--noUI`
    appended to `extra_args` unless present (so every run is headless). Paths without the
    `\\?\` prefix. Headless, the command is one string (`subprocess.list2cmdline`) with the
    profile written `--profile="<profile>"` and run through the shell, with environment `env`.
  - **Profile.** `profile_name` given (even `""`): used as is; `""` leaves out `--profile`.
    `None`: the folder `Profiles` next to the folder holding the binary (`Path(binary_path)
    .resolve().parent.parent / "Profiles"`, i.e. `<CODESYS>\..\Profiles` for
    `<CODESYS>\Common\CODESYS.exe`) must hold exactly one `*.profile.xml`; the profile name is
    its file name without `.profile.xml`. None or several: `RuntimeError("Headless CODESYS
    execution requires an explicit profile ...")` before anything is started.
  - **Waiting.** It reads the process's stdout and stderr continuously while waiting (fixed after
    the clean-room review: they were read only at the end, so a job writing more than the pipe
    buffer blocked until the timeout). It checks every 0.25 s: marker present -> the process tree
    is killed if still running, and the result code is the marker's integer (empty -> 0); process
    ended without a marker -> its exit code is the result; `SCRIPT_TIMEOUT_SECONDS` (900) passed
    -> it kills the process tree it started (`taskkill /F /T /PID <pid>`) and raises
    `RuntimeError("CODESYS script did not signal completion within 900 seconds. ...")` with the
    output.
  - **Killing the tree.** On Windows: `taskkill /F /T /PID <pid>` (output captured, its exit code
    ignored: a process that is already gone makes `taskkill` fail, which is not an error); then,
    on every system, `process.kill()` if the process is still running. Quirk (kept, copy-first):
    `taskkill` that cannot be started (`OSError`) is not caught; it leaves `_run_script` as that
    `OSError` (temp files still removed). `taskkill` is part of Windows.
  - **Result.** Code 0: `CompletedProcess(command, 0, stdout, stderr)`. Non-zero:
    `RuntimeError("CODESYS script failed with exit code <n>.")`, followed by `CODESYS output:` and
    stdout/stderr plus the script's traceback (from the error file) when there is any output.
    Every message has each value in `secrets` replaced by `***`. The script, marker and error
    temp files are removed in every case.
  - `validate_project_build` passes no `profile_name`, `script_args` or `extra_args`
    (`step_name="validate_build"`);
    `run_campaign_in_project` passes its own `profile_name` (default `None`), no `script_args`,
    `extra_args = list(its extra_args or []) + ["--noUI"]` (so `["--noUI"]` by default; `--noUI`
    may then appear twice if the caller gave it) and `step_name="campaign"`. The runner's backend
    calls `run_campaign_in_project` without `profile_name` or `extra_args`.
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

## Mutation triage clauses (phase 4)

Written by the triager from the phase 4 mutation run; each was checked against the copied code.
S-T1 to S-T5 need no CODESYS and no stand-in: `_run_script` can be replaced on the adapter
instance (a fake that records its keyword arguments and writes or raises as the case needs).

- **S-T1 (exact `ValueError` texts).** `A project path is required` (all three builders), `A
  conversion log path is required`, `A messages path is required`, `An inventory path is
  required`, `A result path is required`, `A remote result path is required`, `Each campaign
  harness must provide a name`; `run_campaign_in_project`: `ValueError("No campaign harnesses
  supplied")`, `FileNotFoundError("CODESYS project not found: <project path>")`; the missing
  report: `CodesysCampaignResultMissing("CODESYS campaign produced no fresh CoUnit result report.
  The PLC report was deleted before execution; inspect the campaign log and runtime messages.")`;
  `validate_project_build` without a messages file afterwards: `FileNotFoundError("CODESYS build
  validation did not produce message log: <messages path>")`. Test them with `==` or an
  anchored match (a substring match also accepts a longer text).
- **S-T2 (credentials block).** With `with_credentials=True` (the default of both
  `build_run_campaign_script` and `run_campaign_in_project`) the campaign script holds exactly
  these five lines (each ending with `\n`, four-space indents) where the template has
  `__CREDENTIALS_BLOCK__`:

  ```
  online.set_specific_credentials(
      online_device.device,
      os.environ['MT4PLC_CODESYS_USER'],
      os.environ.get('MT4PLC_CODESYS_PASSWORD'),
  )
  ```

  With `False` the marker is
  replaced by nothing: the script equals the `True` script with exactly that block removed.
  `run_campaign_in_project` passes its `with_credentials` on unchanged.
- **S-T3 (default report path).** `build_run_campaign_script` without `result_path` uses
  `coUnit_xunit_testresults.xml` (case as written): the script holds
  `'coUnit_xunit_testresults.xml'` and the messages path `'coUnit_xunit_testresults.xml.codesys.log'`.
- **S-T4 (object payload keys).** In the materialize script, each object of `__OBJECTS__` is a
  dict literal with exactly the keys `name`, `kind`, `parent`, `folder` (a list), `declaration`,
  `implementation`, `base_type`, `return_type`, `accessors` (a list of dicts with exactly `name`,
  `declaration`, `implementation`); the template reads them under these names. E.g. a FUNCTION
  in folder `("A", "B")` with return type `INT` gives `'folder': ['A', 'B']` and `'return_type':
  'INT'` in the script; a property's accessors give `'name': 'GET'`, `'declaration': ...`,
  `'implementation': ...`.
- **S-T5 (recovered build: the exact text).** When the build job fails only with "build produced
  no completion messages" and the error text shows `Build complete -- 0 errors` and no `Build:
  Error:`/`Build: Fatal:` line, the messages file gets exactly `"\nCODESYS PROCESS OUTPUT\n" +
  str(error) + "\n\nBUILD RESULT\nPASSED\nCompiler output confirmed 0 errors; the headless Script
  Engine did not expose build messages.\n"` appended, as UTF-8 (a
  non-ASCII error text is kept). Quirk (kept, copy-first): it is appended through the built-in
  `open` in text mode without `newline`, so on Windows each `\n` is written as `\r\n`; compare
  after normalising line endings.
- **S-T6 (`_Drain`, with a stand-in).** The collected stdout and stderr are the streams' full
  texts, unchanged (no separator between chunks, also for output over 8192 characters), and
  `collect` returns after at most `JOIN_SECONDS` per reader even when a grandchild process keeps
  a pipe open (set `JOIN_SECONDS` small in the test).
- **S-T7 (stand-in on POSIX).** `_run_script` always runs headless (it appends `--noUI` to the
  extra arguments when missing), so it starts the `subprocess.list2cmdline` text with
  `shell=True`, which on POSIX runs through `/bin/sh`. An executable `#!/bin/sh` stand-in at a
  path without spaces or quotes therefore runs there as well. Proposal for the clean-room
  tester (phase 4 report): port the `.cmd` stand-in so that the `_run_script`
  tests also run where the mutation gate runs (WSL); today they are Windows-only and the 378
  `_run_script` mutants, 21 `_kill_tree` and 27 `_Drain` mutants have no test there.

Added after the phase 4 mutation run 7 (the `_Drain` fix, change 19). The same stand-in and
`_Drain` setup as S-T6 (a `subprocess.Popen(..., text=True)` child, stdout and stderr piped):

- **S-T8 (`_Drain`: universal newlines).** The collected texts read like the text stream
  itself would: `\r\n` and a lone `\r` in the child's output come out as `\n`, also when
  `\r` ends one chunk and `\n` starts the next.
- **S-T9 (`_Drain`: the end of the stream).** Output that ends with a lone `\r` comes out
  ending with `\n` (the last character is not lost when the stream ends).
- **S-T10 (`_Drain`: readers do not keep Python alive).** The reader threads are daemon
  threads: a Python process that collects (with a small `JOIN_SECONDS`) from a child whose
  grandchild keeps a pipe open for a long time (say 25 s), and then returns from its main
  code, exits promptly (say within 8 s after its main code returns; interpreter start-up is
  not counted), without waiting for the grandchild. Test it in a
  separate Python process started by the test.

Equivalent (no clause): the `cast(...)` type strings in `_Drain._read` have no effect at run
time, and the `read1` size (8192) only sets how much is read at once.

## Phase 4b changes

Author decision 2026-12-10: `run --timeout` bounds the PLC run (default 60 s) and is passed
through to the run job. A change to copied code beyond plan §9.0 (phase 4b report).

- **S-4b1 (the run time in the script).** `build_run_campaign_script(..., run_seconds=60)` takes
  a keyword `run_seconds`, the number of seconds the job lets the tests run: it polls the
  exception bit once a second, as before, for `run_seconds` rounds instead of a fixed 60. The
  rendered script holds the value as a Python integer literal in that loop (`range(<n>)`); the
  default gives exactly the script of before. A value that is not a positive `int` is a
  `ValueError` whose message contains the value's `repr`: `0`, `-5`, `1.5`, `"60"`, `None` and
  `True` are refused (a `bool` is not taken as a number); `1` is accepted. The required-path
  checks above come first.
- **S-4b2 (the module constant).** `DEFAULT_RUN_SECONDS` is `60`; it is the default of
  `run_seconds` in S-4b1 and S-4b3.
- **S-4b3 (the campaign passes it on).** `run_campaign_in_project(..., run_seconds=60)` builds the
  script with that `run_seconds`. When `run_seconds` is at most `DEFAULT_RUN_SECONDS`, it calls
  `_run_script` exactly as before (the arguments listed above, no others). When it is longer, it
  adds the keyword `timeout_seconds = SCRIPT_TIMEOUT_SECONDS + (run_seconds -
  DEFAULT_RUN_SECONDS)`: a longer run gets that much more time before the job is killed.
  `SCRIPT_TIMEOUT_SECONDS` is looked up on the adapter instance when `run_campaign_in_project` is
  called (`self.SCRIPT_TIMEOUT_SECONDS`): an attribute set on the instance wins; without one, the
  class attribute as it is at that moment counts (so setting it on the class, e.g. with
  `monkeypatch.setattr`, is seen too). The same lookup gives S-4b4's `None` limit. A `run_seconds` that S-4b1 refuses is that `ValueError`, raised before `_run_script`
  is called (an old report at `result_path` is already deleted then, as before).
- **S-4b4 (`_run_script`'s limit).** `_run_script` takes a keyword `timeout_seconds` (default
  `None`). `None` means `SCRIPT_TIMEOUT_SECONDS`, as before; a number replaces it for this call:
  the job is killed after that many seconds, and the `RuntimeError` says
  `CODESYS script did not signal completion within <timeout_seconds> seconds.` (the number as
  given, e.g. `930` or `2.5`).

Context for the tester (new code, tested by the builder): the runner gives the backend the run
time (`ceil(--timeout)` of `check` for its baseline and of `run` for a run, 60 without
`--timeout`; `check --timeout` is phase 4b round 2); the backend passes it to
`run_campaign_in_project(run_seconds=...)`.

Fixtures: none new; the recorded run job outputs above are unchanged (they ran with 60 s).

## Checkpoint 3 clean-up

Decided by the author on 2026-12-10 (TODO.md). **No behaviour change and no new clauses.** The text encoding names are
the constants of `mt4plc.textfile` (same values); the two `cast()` calls of the output reader take
the classes `io.TextIOWrapper` and `io.BufferedReader` instead of strings (the same at run time);
the Windows `taskkill` call is excluded from the mutation run (`# pragma: no mutate start`/`end`,
row in `docs/mutation-exclusions.md`). Clause
S-U1: nothing in the interface, the inputs, the outputs or the error cases above changes; the
existing tests pass unchanged.

## Mutation triage clauses (checkpoint 3)

Written by the triager from the clean-up mutation run of 2026-12-11
(`docs/phase-reports/cleanup-checkpoint3.md`, "Mutation gate (triager)"); each was checked against
the copied code, the script text by running it with the stand-in. No code change. "The
stand-in" is the S-T7 executable; it can find the marker and error file paths in the script text
(as the existing failing-hook stand-in does) and write those files itself.

- **S-U2 (`_kill_tree` on Windows, testable on any OS).** With `os.name == "nt"`,
  `_kill_tree(process)` first runs `subprocess.run(["taskkill", "/F", "/T", "/PID",
  str(process.pid)], capture_output=True, check=False)`. Then, on every OS, it calls
  `process.kill()` if `process.poll()` is `None`. With any other `os.name` it runs no `taskkill`.
  This can be tested on POSIX, where the mutation run is: set `scriptengine.os.name` to `"nt"`
  only around one call of `_kill_tree`, with a fake process (`pid`, `poll`, `kill`) and a
  recording `subprocess.run`, and undo it right after. `_kill_tree` builds no path, so the patched
  name does not reach `pathlib`.
- **S-U3 (the script file: name and exact additions).** The script file's name starts with
  `mt4plc_codesys_<step>__` and ends with `.py`; only `_` is stripped from the ends of `<step>`
  (`step_name="X-aX"` gives `mt4plc_codesys_X-aX__`). The error file named in the script is
  `<temp folder>/mt4plc_codesys_error_<random>.log`, the marker `mt4plc_codesys_done_<random>.marker`.
  For `script_content` C the file is exactly
  `"# -*- coding: utf-8 -*-\nimport traceback\n" + H + C'` (but see S-U4), where H is
  `"__plcmutation_error_path = " + repr(<error file>) + "\ndef _plcmutation_report_error(error):\n    with open(__plcmutation_error_path, 'w') as error_log:\n        error_log.write(traceback.format_exc())\n"`
  and C' is C after these replacements, in this order (M is `repr(<marker file>)`):
  1. `"except Exception:\n    exit_code = 1"` becomes `"except Exception as error:\n    _plcmutation_report_error(error)\n    exit_code = 1"`;
  2. `"    system.exit(code)"` becomes `"    with open(M, 'w') as marker:\n        marker.write(str(code))\n    system.exit(code)"`;
  3. `"system.exit(0)"` becomes `"with open(M, 'w') as marker:\n    marker.write('0')\nsystem.exit(0)"`;
  4. `"    system.exit(1)"` becomes `"    with open(M, 'w') as marker:\n        marker.write('1')\n    system.exit(1)"`.

  Example: C = `"try:\n    pass\nexcept Exception:\n    exit_code = 1\ndef f(code):\n    system.exit(code)\nsystem.exit(0)\nif x:\n    system.exit(1)\n"`
  gives, after H:
  `"try:\n    pass\nexcept Exception as error:\n    _plcmutation_report_error(error)\n    exit_code = 1\ndef f(code):\n    with open(M, 'w') as marker:\n        marker.write(str(code))\n    system.exit(code)\nwith open(M, 'w') as marker:\n    marker.write('0')\nsystem.exit(0)\nif x:\n    with open(M, 'w') as marker:\n        marker.write('1')\n    system.exit(1)\n"`.
  Quirk (kept, copy-first): replacement 3 also matches an indented `system.exit(0)` and then
  writes its two lines without the indent.
- **S-U4 (the coding line: the exact rule; corrects "always added" above for one case).** The
  coding line is put in front unless one of the first two lines of the text after the error hook
  was prepended contains both `coding` and `utf-8` (case as written). Those two lines are
  `import traceback` and `__plcmutation_error_path = '<error file>'`, so the line is left out
  exactly when the temp folder's path contains both words. Quirk (kept, copy-first). With
  `tempfile.tempdir` set to an existing folder `<tmp>/coding-utf-8`, the script file starts with
  `import traceback\n`. With `<tmp>/utf-8` or `<tmp>/coding` (one of the words only), it starts with
  the coding line.
- **S-U5 (exact texts).** Without a unique profile the `RuntimeError` text is exactly `Headless
  CODESYS execution requires an explicit profile when it cannot identify a unique installed
  profile` (compare with `==`). Before starting, `on_log` gets exactly `"Executing: " +
  subprocess.list2cmdline(<command list>)`, where the list holds `"--profile"` and the profile
  name as two items (a name with a space is quoted by `list2cmdline`, not written `--profile="..."`).
- **S-U6 (results and failures, exactly).**
  1. The job ends with exit code 0 without writing the marker: the result's `args` is the
     command that was started (the `list2cmdline` text with `--profile="<profile>"`), and its
     `stdout` and `stderr` are the job's (two different non-empty texts).
  2. A failure with both streams non-empty: the job writes `1` to the marker, writes `OUT` to
     stdout and `ERR` to stderr (no line breaks), and keeps running. The `RuntimeError` text is
     exactly `CODESYS script failed with exit code 1.\nCODESYS output:\nOUT\nERR` (one `\n`
     between the streams).
  3. The script's traceback (the error file's text E):
     - The process exits with code N != 0 without a marker, and the error file exists: stderr gets
       `"\nCODESYS script traceback:\n" + E` appended (E as read, not stripped).
     - The marker holds N != 0 and the error file holds E with `E.strip()` non-empty: stderr
       becomes `f"{stderr}\nCODESYS script traceback:\n{E.strip()}"`. Without an error file,
       or with a blank one, stderr is unchanged and the message has no `CODESYS script
       traceback:`.
     - A timeout (set `SCRIPT_TIMEOUT_SECONDS` small; the job hangs) with the error file
       present: the message's output part is `CODESYS output:\n<stdout>\n<stderr>` with
       `"\nCODESYS script traceback:\n" + E` appended to stderr.

     In each case E is read as UTF-8 and undecodable bytes become U+FFFD: an error file holding
     the bytes `b"caf\xc3\xa9 \xff"` gives `café \ufffd`, also under `windows_text_defaults`
     (these reads go through `Path.read_text`).
  4. Between two checks `_run_script` calls `time.sleep(0.25)`, exactly 0.25.
  5. The timeout check is `time.monotonic() >= deadline`. With `SCRIPT_TIMEOUT_SECONDS = 0` and
     `time.monotonic` returning one constant value, the first check while the job runs already
     raises the timeout error.
  6. The marker is read as UTF-8, also under `windows_text_defaults`. A marker holding `٣`
     (U+0663, a digit that `int()` accepts) gives exit code 3, so a failure with exit code 3.
     The text is contrived. **Not tested by author decision 2026-12-12** (checkpoint 6): the
     test was dropped and its mutant is a survivor left on purpose
     (`docs/phase-reports/checkpoint6-gates.md`).
- **S-U7 (built-in `open`: the script file and the recovered-build text).** The script file is
  written with the built-in `open(..., "w", encoding="utf-8", newline="\n")`.
  `validate_project_build` appends the recovered-build text with the built-in `open(..., "a",
  encoding="utf-8")` (S-T5). `windows_text_defaults` patches only `Path.open`. A test that wants
  Windows defaults here replaces the module's `open`:
  `monkeypatch.setattr(scriptengine, "open", <an open that uses cp1252 when no encoding is given
  and "\r\n" when no newline is given for writing>, raising=False)`. Under it:
  - the script file holds a non-ASCII line of the script (`# Prüfung`) as UTF-8 and no `\r`;
    the stand-in records the file's bytes, because the file is removed after the run;
  - the appended recovered-build text keeps a non-ASCII error text as UTF-8 (its line ends are
    `\r\n` under these defaults, the S-T5 quirk).
- **S-U8 (the templates are read as UTF-8).** `materialize_project_script.py.tmpl` holds the
  non-ASCII text `u'co♻e'` (U+267B). The rendered materialize script holds it unchanged, also
  under `windows_text_defaults`.
- **S-U9 (S-T10 must test the code under test).** The S-T10 child Python process must import the
  same `mt4plc` package files as the test process, for example with the folder above the
  imported package (`Path(mt4plc.__file__).parents[1]`) first on the child's `PYTHONPATH`. The
  mutation run puts the mutated copy of the package first on the test process's `sys.path` only,
  and tells the code which mutant is active through the environment, which the child inherits. A
  child that imports the installed package never runs a mutant, so the `daemon=True` mutants of
  `_Drain.__init__` survive.

## Checkpoint 6 fix: the readers close their streams

Found by the checkpoint 6 triager (`docs/phase-reports/checkpoint6-gates.md`, "For the author",
item 1); fixed in the copied code by author decision 2026-12-12 (`docs/phase-reports/fix-drain-flake.md`).
The interface, inputs, outputs and error cases above are unchanged; S-T6, S-T8 to S-T10 still hold.
The same stand-in and `_Drain` setup as S-T6 (a `subprocess.Popen(..., text=True)` child, stdout
and stderr piped, a grandchild that inherits the pipes).

- **S-U10 (`_Drain`: each reader closes its stream when it ends).**
  1. Each reader closes the stream it reads (`process.stdout`, `process.stderr`) when it ends:
     at the end of the stream, and also when reading fails. `collect` does not close the streams
     itself and still does not wait longer than `JOIN_SECONDS` per reader (S-T6).
  2. No grandchild: when `collect` returns, `process.stdout.closed` and `process.stderr.closed`
     are both `True`.
  3. A grandchild holds the pipes after the child exits (set `JOIN_SECONDS` small, e.g. 0.5 s;
     the grandchild lives a few seconds, or the test kills it after `collect` returns):
     `collect` returns while the grandchild still runs, with the output read so far, and the
     streams may still be open then. Within a few seconds after the grandchild has ended, both
     streams are closed (`.closed` is `True`) without anything else closing them (the test must
     not close them itself, nor call `wait`/`communicate`, before checking).
  4. No `ResourceWarning` escapes after such a timeout: once the grandchild has ended and the
     test holds no reference to the process or the `_Drain`, garbage collection
     (`gc.collect()`) raises no `ResourceWarning` and nothing reaches `sys.unraisablehook`. One
     way to observe it without depending on the timing of other tests: a separate Python process
     (as in S-T10, importing the code under test per S-U9) run with `-W error::ResourceWarning`
     (or `-X dev`) that collects, waits until the grandchild has ended, drops its references,
     runs `gc.collect()`, and exits 0 with no `ResourceWarning` and no `Exception ignored` in its
     stderr. Before the fix it printed `ResourceWarning: unclosed file <_io.TextIOWrapper
     name=... encoding=...>` there.

## Mutation triage clauses (fix-drain-flake rerun)

Found by the triager's targeted rerun of the `_run_script` and `_Drain` mutants after the S-U10
fix (`docs/phase-reports/fix-drain-flake.md`, "Mutation rerun (triager)"). The behaviour is the
one described above; these clauses only make it testable where the mutation run runs (WSL). The
same POSIX stand-in as S-U6.

- **S-U11 (the result after a marker with code 0).** The job writes `0` to the marker, writes
  `OUT` to stdout and `ERR` to stderr (no line breaks, two different non-empty texts), and keeps
  running (so `_run_script` ends it, as in S-U6 item 2). The result is a
  `subprocess.CompletedProcess` with `returncode == 0`, `stdout == "OUT"`, `stderr == "ERR"`, and
  `args` the command that was started, exactly as in S-U6 item 1 (the `list2cmdline` text with
  `--profile="<profile>"`). The same holds for an empty marker (code 0, S-U6 "empty -> 0"). S-U6
  item 1 covers the other code-0 path (the job exits 0 without a marker); this path returns its
  own `CompletedProcess` and is not tested on POSIX today.
- **S-U12 (S-T10 must be seen by the mutation run).** mutmut runs a mutant only against the tests
  whose own process called the mutated function while it collected its stats. The S-T10 test
  calls `_Drain` only in its child process, so mutmut never runs it for the `_Drain.__init__`
  mutants, although it fails for each of them when run (checked for `daemon=None`, `daemon`
  dropped and `daemon=False`). The S-T10 test must therefore also construct a `_Drain` in the
  test process itself (for example on a short child with no grandchild, collected and checked as
  in S-T6), in addition to the separate-process check it has. Its assertions stay as they are.
