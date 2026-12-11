# Contract: `mt4plc.platforms.codesys.c4cli` (copied, plan §9.0)

Runs `c4-cli bootapp compile` on a CODESYS 4 application folder and keeps its whole output.

Source: the old tool, `adapters/codesys4_cli.py` at the pinned commit. Changes: imports; mutant
ids are mt4plc's (`m_` + 8 hex digits) in object names `..._Mut_<id>`; the copied
`classify_mutant_build_errors` is deleted (checkpoint 3, below).

## Interface

- `Codesys4Cli(binary_path, timeout_seconds=300)`; `.compile(application_path, target_path,
  log_path, extra_args=()) -> Codesys4ValidationResult`.
- `Codesys4ValidationResult` (frozen): `success`, `exit_code`, `stdout`, `stderr`,
  `diagnostics: tuple[str, ...]`, `log_path`.
- `Codesys4CliError(RuntimeError)`.

## `compile`

- Errors before running: `binary_path` is not a file -> `Codesys4CliError("CODESYS 4 CLI not
  found: ...")`; `application_path` is not a folder -> `Codesys4CliError("CODESYS 4 application
  directory not found: ...")`. The target folder and the log's folder are created.
- Runs `[binary, "bootapp", "compile", <application>, <target>, *extra_args]` (paths without the
  `\\?\` prefix), output decoded as UTF-8 with replacement, `timeout_seconds`. A start failure or
  a timeout -> `Codesys4CliError("CODESYS 4 CLI compilation failed to complete: ...")`.
- `diagnostics`: every line of stdout + `\n` + stderr containing `error`, `fatal` or `warning`
  as a **whole word** (case-insensitive; the plurals `errors` / `warnings` do not count),
  stripped, in order. So
  `Build complete -- 3 errors, 0 warnings` is **not** a diagnostic, while
  `Build complete -- 1 error, 0 warnings` is (word `error`). A line mentioning "error will be
  reported in future versions" is a diagnostic (it contains the word) but never counts as an
  error.
- `success` = exit code 0 **and** no `error`/`fatal` diagnostic (the line above excepted). If the
  output contains `Build complete -- 0 errors` (case-insensitive) anywhere, the error diagnostics
  are ignored. The exit code always counts: exit 0 with only `-- 3 errors` (no whole-word
  `error` line) is a success; any non-zero exit is a failure.
- `log_path` of the result is the log path as written, i.e. with the `\\?\` prefix on Windows
  (`layout.to_extended_path(log_path)`).
- The log file gets: `Command: <command line>`, `Exit code: <n>`, a blank line, `STDOUT`, stdout,
  a blank line, `STDERR`, stderr (lines joined with `\n`, UTF-8, LF line endings also on Windows;
  fixed after the clean-room review, it was CRLF there).

Observed c4-cli behaviour (phase 0 and phase 4 runs): exit code 0 and `Build complete -- 0
errors, 0 warnings : Ready for download` on success; exit code 1 and `Build complete -- <n>
errors, ... : No download possible` on errors. A diagnostic is a message line followed by one or
more location lines `<path> (<line>, <column>, length: <n>)` (line 1-based, column 0-based), or
`Related position <path>`; output is wrapped at exactly 80 columns, so long paths span lines.
c4-cli needs the project's libraries restored first (`c4-cli library restore
<project>\Application.iecapp` writes `.library-cache`); without device descriptions it fails
with `Pre-build checks failed. Aborting compilation.`, exit 1.

## Fixtures

- `tests/fixtures/codesys_outputs/c4cli_r6_harness_ok.log` (stdout+stderr of a successful compile
  of the R6 two-target harness).
- `tests/fixtures/codesys_outputs/c4cli_r4_gate_type_errors.log` (an old-tool log file in the
  format above: 12 type errors, exit code 1).
- `tests/fixtures/codesys_outputs/c4cli_r6_probe_errors.log` (identifier errors, `Related
  position` lines, exit 1).
- `compile` itself needs a stand-in binary (for example a small script) in `tmp_path`; real
  c4-cli runs are `pytest -m codesys` under `tools/codesys_lock.py`.

## Mutation triage clauses (phase 4)

Written by the triager from the phase 4 mutation run; each was checked against the copied code.

- **C-T1 (empty streams).** `result.stdout` / `result.stderr` are c4-cli's stdout and stderr as
  decoded; an empty stream is `""` in the result and leaves its log section empty (the log is
  then exactly `Command: <line>\nExit code: <n>\n\nSTDOUT\n\n\nSTDERR\n<stderr>` for an empty
  stdout).
- **C-T2 (joining stdout and stderr).** The two streams are joined with one `\n` only when both
  are non-empty; nothing is added otherwise. So with stdout `x.st: error E1` (no final newline)
  and an empty stderr, `diagnostics == ("x.st: error E1",)`; with an empty stdout and stderr
  `y.st: warning W1`, `diagnostics == ("y.st: warning W1",)`.

## Checkpoint 3 clean-up

The author decided on 2026-12-10 to delete the copied `classify_mutant_build_errors` (and its two
patterns): the runner never used it (it maps build errors with `outcomes.diagnostics` and
`outcomes.gate_errors`, which also find c4-cli type errors, where the copied classifier started no
block). The module has no such function any more, and this contract has no clauses for it; its
tests and its section of this contract are removed. `compile`, `Codesys4ValidationResult` and
`Codesys4CliError` are unchanged. The text encoding names are now the constants of
`mt4plc.textfile` (same values).

## Mutation triage clauses (checkpoint 3)

Written by the triager from the clean-up mutation run of 2026-12-11
(`docs/phase-reports/cleanup-checkpoint3.md`, "Mutation gate (triager)"); checked against the
copied code. No code change.

- **C-U1 (c4-cli's output is decoded as UTF-8 whatever the locale).** `compile` runs c4-cli
  through `subprocess.run(..., capture_output=True, text=True, encoding="utf-8", errors="replace", ...)`,
  so a non-ASCII diagnostic keeps its characters also on a Windows machine, whose locale
  encoding (cp1252) Python would use without `encoding`. Testable on any OS with a fake
  `subprocess.run` that decodes the bytes of the tool's output with the `encoding` it is given,
  or with cp1252 when it is given none (what Windows would do). The line
  `error: Prüfung fehlgeschlagen` is then a diagnostic with that exact text (`ü`, not `Ã¼`).
