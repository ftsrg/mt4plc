# Contract: `mt4plc.plcverif.outcomes`

This module was copied (plan §9.0) from the measurement campaign, `src/mutation/plcverif_outcomes.py`,
at the campaign pin in `docs/reference-pins.md`. It classifies one analysed mutant into an outcome
class and counts the classes. The campaign's per-mutant `summary.json` (in the fixtures) holds the
outcome, detail and construct that this classifier produced for each recorded mutant. Those are
expected values recorded from the tool.

## Public interface

```python
OUTCOMES: tuple[str, ...] = ("equivalent", "counterexample", "parse_error", "nusmv_timeout",
                             "empty_nusmv_output", "number_format",
                             "source_generation_error", "other_error")
RERUNNABLE: tuple[str, ...] = ("nusmv_timeout", "empty_nusmv_output")

def classify(summary_item: Mapping[str, Any], cli_log_text: str | None,
             scl_files: Mapping[str, str] | Iterable[tuple[str, str]] | None = None
             ) -> tuple[str, str, str]: ...      # (outcome, detail, construct)
def read_mutant_dir(mut_dir: str) -> tuple[str | None, dict[str, str]]: ...
def summarize(summary: Iterable[Mapping[str, Any]]) -> dict[str, int]: ...
```

## `classify`

`summary_item` keys that are read: `status`, `rows`, `error` and `returncode`. Each is optional.
`cli_log_text` is the PLCverif CLI log, or `None` when no log exists. The first rule that matches
decides the outcome:

| # | Condition | outcome | detail | construct |
| --- | --- | --- | --- | --- |
| 1 | `status == "equivalent"` | `equivalent` | `""` | `""` |
| 2 | `rows` is truthy | `counterexample` | `""` | `""` |
| 3 | a log line `Error: <e>` where `<e>` contains `parsing the source` or `Control-flow declaration` | `parse_error` | see below | see below |
| 4 | the log matches `Timeout. [NuSMV`, or the log or `error` contains `PLCverif job timed out after <n> seconds` | `nusmv_timeout` | `""` | `""` |
| 5 | the log contains `does not contain any content` | `empty_nusmv_output` | `""` | `""` |
| 6 | the log contains `NumberFormatException` | `number_format` | the last `NumberFormatException...` text up to the end of its line, at most 200 characters | `""` |
| 7 | `cli_log_text is None` and (`returncode` is not 0/None, or `error` is truthy) | `source_generation_error` | the last 300 characters of `error`, or `exit code <rc>` | `""` |
| 8 | `cli_log_text is None`, otherwise | `other_error` | `no PLCverif CLI log and no error recorded` | `""` |
| 9 | everything else | `other_error` | the last 300 characters of the `Error:` messages joined by `" \|\| "`, or `str(error)` if there are none | `""` |

Rule 3 details:

- **detail**: the `Error:` messages, without those containing `Error executing EValidator` or
  `Unable to generate the CFA`, followed by every log line starting with `- ` (with the `- `
  removed). All of these are joined with `" || "` and the result is cut to 600 characters.
- **construct**: the line number comes from the first `Line: <n>` in the kept `Error:` messages,
  or else from the first `(<n>:<col>)` in the dash lines. Then the `scl_files` are taken in
  filename order, leaving out any file whose basename is `test.scl`. The first file with at least
  `n` lines gives `<basename>:<n>: <line n stripped, at most 160 characters>`. If no line number
  is found, or no file has enough lines, the construct is `""`.
- Note: the construct is the line in the first file, by name, that is long enough. This is not
  necessarily the file PLCverif complained about.

## `read_mutant_dir`

- **Log**: the first `*.cli.log` in `mut_dir`, in glob order. It is read as UTF-8 with
  replacement, or is `None` if no log exists.
- **SCL files**: a `{basename: text}` map of every `*.scl` directly in `mut_dir`. Subfolders such
  as `dependencies/` are not read.

## `summarize`

The result has one count per name in `OUTCOMES`, all starting at 0. Each item adds 1 to its
`outcome`; a missing or empty outcome counts as `other_error`, and an unknown name adds a new key.
The result also has `inconclusive`: the number of items whose `status` is not `equivalent` and
whose `rows` is falsy.

## Fixtures

The fixtures are under `tests/fixtures/reference/`. In each `plcverif/summary.json`, items have
`id` (the campaign uuid), `status`, `rows`, `error`, `outcome`, `runtime_s`, `nusmv_timeout_s`,
`detail` and `construct`. Each mutant folder `plcverif/<id>/` has the CLI log and `.scl` files
when they exist.

| Fixture | Outcomes in `summary.json` | What the folders hold |
| --- | --- | --- |
| `R1_g4ltl_ex4` | 16 `equivalent`, 39 `counterexample` | a log, report and sources per mutant |
| `R2_gen_bit` | 1 `nusmv_timeout` (`fb465ed5-...`) | the log has `Timeout during the execution of verification backend. (60 sec)` and `... has not been successful: Timeout. [NuSMV execution]` |
| `R3_ft_avg` | 3 `parse_error` (`5d4dbbcd`, `6dd46ef2`, `a0d9bf3f`), 10 `source_generation_error` | the parse-error logs hold `mismatched input 'ARRAY' expecting 'STRUCT' (2:2)` and `mismatched input ',' expecting ')' (21:19)` / `missing ';' at 'N' ...`. The 10 source-generation folders hold only `adapter_stdout.txt`, the old tool's traceback, which is the item's `error`. They have no CLI log. |

The expected `detail` and `construct` for each R3 parse error are in its `summary.json` item.
`construct` was computed from the job folder's `.scl` files. The R3 traceback paths have the user
profile replaced by `<USERPROFILE>`.
