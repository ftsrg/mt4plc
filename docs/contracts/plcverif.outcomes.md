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
| 6 | the log contains `NumberFormatException` | `number_format` | see below; the first 200 characters | `""` |
| 7 | `cli_log_text is None` and (`returncode` is not 0/None, or `error` is truthy) | `source_generation_error` | the last 300 characters of `str(error)`, or of `exit code <rc>` when `error` is falsy | `""` |
| 8 | `cli_log_text is None`, otherwise | `other_error` | `no PLCverif CLI log and no error recorded` | `""` |
| 9 | everything else | `other_error` | the `Error:` messages joined by `" \|\| "`, or `str(error)` if there are none (so `"None"` when `error` is missing); in both cases the **last 300 characters** | `""` |

**`Error:` messages** (rules 3 and 9): every log line that starts with exactly `Error: ` (at column
0, one space after the colon; an indented line, `xError: ...` or `Error:x` does not count). The
message is the rest of the line, stripped (a trailing `\r` of a CRLF log is removed).

**Rule 6 detail**: each match of `NumberFormatException` followed by the rest of its line. One line
gives at most one match, which runs from the line's **first** `NumberFormatException` to the end of
the line, so two on one line form one match. The detail is the log's **last** such match, cut to
its first 200 characters.

Rule 3 details:

- **detail**: the `Error:` messages, without those containing `Error executing EValidator` or
  `Unable to generate the CFA`, followed by every log line starting with `- ` at column 0 (an
  indented `  - ...` line does not count). The `- ` is removed and the rest stripped. The log is
  split with `str.splitlines()`, so LF and CRLF logs give the same result. All of these are joined
  with `" || "` and the result is cut to its first 600 characters.
- **construct**: the line number comes from the first `Line: <n>` in the kept `Error:` messages,
  or else from the first `(<n>:<col>)` in the dash lines. Then the `scl_files` are taken in
  filename order, leaving out any file whose basename is `test.scl`. The first file with at least
  `n` lines gives `<basename>:<n>: <line n stripped, at most 160 characters>`. If no line number
  is found, or no file has enough lines, the construct is `""`. Lines are counted with
  `str.splitlines()`: a trailing newline does not add an empty last line (`"l1\nl2\n"` has 2
  lines), and CRLF counts as one line break. The construct can end in a space when the line is
  empty (`FT_AVG.scl:2: `).
- Note: the construct is the line in the first file, by name, that is long enough. This is not
  necessarily the file PLCverif complained about.

## `read_mutant_dir`

- **Log**: one `*.cli.log` in `mut_dir`: the first that `glob.glob` returns. The list is **not
  sorted**, so with several logs which one is read depends on the file system; only the
  one-log case is specified. It is read as UTF-8 with replacement, or is `None` if no log exists.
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

The R3 traceback paths have the user profile replaced by `<USERPROFILE>`.

### Which `summary.json` fields are comparable

The `summary.json` files were written during the campaign run, by the classifier as it was **at
that time**, not by the pinned version. Campaign history of `src/mutation/plcverif_outcomes.py`:

| Commit | Date | Change |
| --- | --- | --- |
| `e979302` | 2026-10-31 17:29 | classifier added |
| `377f2e6` | 2026-10-31 23:27 | rule 4: the PLCverif job-timeout message |
| `1152c24` (pinned) | 2026-11-01 01:43 | rule 3: dash lines added to `detail` (cut 400 → 600) and the `(<n>:<col>)` fallback for `construct` |

The summaries were written at R1 2026-10-31 17:21, R3 21:07 and R2 23:42.

- **`outcome`**: comparable for every item in R1, R2 and R3. Rules 1, 2, 3 (the condition), 7 and 4
  for R2's NuSMV-log line, were the same then.
- **`detail` and `construct` of R3's three `parse_error` items**: **not comparable**. They came
  from the `e979302` rule 3: `detail` = the kept `Error:` messages only (cut to 400 characters),
  and `construct` only from a `Line: <n>` (absent in these logs, so `""`). The pinned classifier
  adds the dash lines to `detail` and finds the construct from `(2:2)`, `(21:19)` or `(22:17)`.
  Expected values for these two fields come from this contract and the logs, not from
  `summary.json`. The fixture folders hold the same top-level `.scl` files and log as the
  campaign's job folders, so `read_mutant_dir` on a fixture folder gives the pinned classifier's
  inputs (for `5d4dbbcd`, `(2:2)` and line 2 of `FT_AVG.scl`, the first file by name).
- **`detail` of R3's ten `source_generation_error` items**: comparable (rule 7 is unchanged): the
  last 300 characters of `error`.
- **`detail` and `construct` of R1 and R2**: `""` in both versions; comparable.

## Clauses from the mutation triage (phase 5)

Each clause sharpens a rule above. Checked against the code.

- **OUT-T1, the kept `Error:` messages are joined by one space before `Line: <n>` is searched.**
  So a number can come from two messages: the log
  `Error: parsing the source failed, Line:` / `Error: 2 more` with `scl_files={"a.scl": "l1\nl2\n"}`
  gives `("parse_error", "parsing the source failed, Line: || 2 more", "a.scl:2: l2")`.
  **quirk (kept, copy-first)**: the number is not part of the first message.
- **OUT-T2, rule 4 searches the log and the error joined by one space.** The job-timeout message
  can be split between them: `classify({"error": "60 seconds"}, "x PLCverif job timed out after")`
  is `("nusmv_timeout", "", "")`. **quirk (kept, copy-first)**.
- **OUT-T3, both kinds of file are read as UTF-8 with replacement.** In `read_mutant_dir`, the
  log and every `.scl` file are decoded as UTF-8 whatever the platform's default encoding is, and
  invalid bytes become U+FFFD instead of an error: an `a.scl` holding the bytes `x\xff y` reads as
  `"x� y"` (Python notation), and a `.scl` file holding `é` in UTF-8 (`\xc3\xa9`) reads as `"é"` also
  when the default encoding is cp1252. (The module uses the built-in `open`, not `Path.open`, so
  a test of the default encoding has to replace `open` in the module, or the locale encoding.)
