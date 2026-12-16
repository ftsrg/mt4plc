# Contract: `mt4plc.plcverif.cli`

Copied (plan §9.0) from the old tool, `new-src/src/plcmutation/adapters/plcverif_cli.py` at the
old-repo pin in `docs/reference-pins.md`. It builds and runs one PLCverif verification job
(`plcverif-clic.exe`) with NuSMV as the backend.

Plan §6.2 excludes the subprocess call itself from the coverage gate. `build_command`, the
argument checks and the log-file format can be tested without PLCverif. `run` can be tested with a
fake binary path (missing file), or by replacing `subprocess.run`.

## Public interface

```python
class PlcverifCliError(RuntimeError): ...

@dataclass(frozen=True)
class PlcverifRunResult:
    success: bool            # exit code == 0
    exit_code: int
    stdout: str
    stderr: str
    command: tuple[str, ...] # the argv that was run
    output_dir: Path         # absolute, resolved

class PlcverifCli:
    def __init__(self, binary_path: str | Path, timeout_seconds: int = 300): ...
    binary_path: Path
    timeout_seconds: int     # outer job timeout (wall clock), seconds

    def build_command(self, *, job_id, source_files, output_dir, backend="nusmv",
                      requirement="pattern", nusmv_binary=None,
                      pattern_id="pattern-invariant",
                      pattern_params="instance.outputs_match", entry_pou=None,
                      nusmv_timeout=60, extra_args=()) -> tuple[str, ...]: ...

    def run(self, *, <same keywords as build_command>, log_path=None) -> PlcverifRunResult: ...
```

## `build_command`

It does not touch the file system. The argv is built in this order:

1. `str(binary_path)`
2. `-id=<job_id>`
3. `-job=verif`
4. `-lf=step7`
5. `-job.backend=<backend>`
6. `-job.req=<requirement>`
7. `-output=<str(Path(output_dir))>`
8. `-sourcefiles={<p1>, <p2>, ...}`: each path is `str(Path(p))`, joined with `", "` inside
   braces.
9. Only when `nusmv_binary` is given: `-job.backend.binary_path=<str(Path(nusmv_binary))>`
10. `-job.backend.timeout=<nusmv_timeout>`
11. Only when `requirement == "pattern"`: `-job.req.pattern_id=<pattern_id>`, then
    `-job.req.pattern_params.1=<pattern_params>`
12. Only when `entry_pou` is given: `-lf.entry=<entry_pou>`
13. `-job.reporters={html}`
14. `extra_args`, unchanged and in order

Errors are raised as `ValueError`, in this order of checking:

| Condition | Message |
| --- | --- |
| `job_id` is blank (empty or only whitespace) | `PLCverif job ID must not be empty` |
| `source_files` is empty | `At least one PLCverif source file is required` |
| `backend` is blank | `PLCverif backend must not be empty` |
| `requirement` is blank | `PLCverif requirement must not be empty` |
| `nusmv_timeout <= 0` | `NuSMV timeout must be greater than zero` |

## `run`

1. If `binary_path` is not an existing file, it raises
   `PlcverifCliError("PLCverif CLI not found: <binary_path>")` and does nothing else. This check
   comes first: with a missing binary *and* invalid arguments, the error is this one, not a
   `ValueError`.
2. `output_dir` is expanded (`~`), resolved to an absolute path and created, with parents.
3. It builds the argv with `build_command`, using the resolved output dir. Invalid arguments raise
   the `ValueError`s above here: after step 2, so **the output folder has already been created**,
   but before any process starts and before any log is written.
4. It runs the argv with `subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
   errors="replace", timeout=timeout_seconds, check=False)`. There is no shell and no `cwd`
   argument: the process inherits the caller's working directory. Its environment is the
   caller's.
5. When `log_path` is given, the log is written as UTF-8 with LF line endings, and its parent
   folders are created. An existing file at `log_path` is overwritten (not appended to). The log
   is these lines joined by `"\n"` (there is no trailing newline after the stderr text):

   ```
   Command: <subprocess.list2cmdline(argv)>
   Exit code: <n>
   <empty line>
   STDOUT
   <stdout>
   <empty line>
   STDERR
   <stderr>
   ```

   Recorded examples: `tests/fixtures/reference/*/plcverif/<uuid>/mutant-*.cli.log`. They were
   written by the old tool and have the same format.
6. If the process does not finish within `timeout_seconds`, the log (when asked for) has the
   second line `Timed out after <timeout_seconds> seconds` and holds whatever partial
   stdout/stderr the process had produced (as text; bytes are decoded as UTF-8 with replacement).
   It then raises `PlcverifCliError("PLCverif job timed out after <timeout_seconds> seconds")`.
7. If the process cannot be started (`OSError`), it raises
   `PlcverifCliError("Unable to start PLCverif CLI: <error>")`. In that case no log is written.
8. Otherwise it returns `PlcverifRunResult`, with `success = (exit code == 0)`. A non-zero exit
   code is not an exception. PLCverif reports a parse failure with exit code 0 and an
   `ERROR` result in its report (see `R3_ft_avg/plcverif/5d4dbbcd-.../mutant-5d4dbbcd.cli.log`,
   which shows `Exit code: 0`).

## Fixtures

- `tests/fixtures/reference/R1_g4ltl_ex4/plcverif/<uuid>/mutant-<short>.cli.log`: 55 logs from
  PLCverif runs that exited normally. The command line shows the real argument order:
  `-id`, `-job`, `-lf`, `-job.backend`, `-job.req`, `-output`, `-sourcefiles={...}`,
  `-job.backend.binary_path`, `-job.backend.timeout=60`, `-job.req.pattern_id`,
  `-job.req.pattern_params.1`, `-lf.entry=aggr`, `-job.reporters={html}`. Personal paths in these
  logs are replaced by `<USERPROFILE>`.
- `R2_gen_bit/plcverif/fb465ed5-.../mutant-fb465ed5.cli.log`: NuSMV timed out after 60 s, but
  PLCverif itself exited normally (`Exit code: 0`).
- `R3_ft_avg/plcverif/{5d4dbbcd,6dd46ef2,a0d9bf3f}-.../mutant-*.cli.log`: parse errors, all with
  exit code 0.

## Clauses from the mutation triage (phase 5)

Each clause sharpens a rule above. Tests replace `subprocess.run` (no PLCverif needed). Checked
against the code.

- **CLI-T1, `run` passes every keyword to `build_command`.** Every keyword of `run` except
  `log_path` reaches `build_command` unchanged. In particular non-default `pattern_id` and
  `pattern_params` appear in the argv that `subprocess.run` receives:
  `run(..., pattern_id="pattern-x", pattern_params="instance.y")` runs an argv with
  `-job.req.pattern_id=pattern-x` and `-job.req.pattern_params.1=instance.y`.
- **CLI-T2, the timeout log is written like the normal log.** On a timeout (step 6) with
  `log_path` given:
  - the log's missing parent folders are created (`log_path = <tmp>/a/b/job.cli.log`, where
    `a` does not exist), and an existing parent folder is no error;
  - the log is UTF-8 with LF line endings, also under Windows' text defaults (ANSI code page,
    `\r\n` translation): a partial stdout `"xé\n"` is written as the bytes `x\xc3\xa9` and
    `\n`, and the file holds no `\r`.
- **CLI-T3, a missing stdout or stderr is empty.** When `subprocess.run` returns `None` as
  `stdout` (or `stderr`), the result's `stdout` (`stderr`) is `""`, and the log's `STDOUT`
  (`STDERR`) section is empty.
