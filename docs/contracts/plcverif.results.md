# Contract: `mt4plc.plcverif.results`

Copied (plan §9.0) from the old tool, `new-src/src/plcmutation/adapters/plcverif_results.py`, at the
old-repo pin in `docs/reference-pins.md`. This module reads a PLCverif HTML report: it extracts the
verdict and turns the counterexample table into test-plan rows.

The CSV file functions were removed: `write_csv` is gone, and `merge_csv_files` became the in-memory
`merge_traces`. Writing plans as CSV is the job of `mt4plc.plans`.

## Public interface

```python
class PlcverifResultError(ValueError): ...

def parse_verification_result(html: str) -> str: ...  # "satisfied" | "violated" | "unknown"

@dataclass(frozen=True)
class CounterexampleRow:
    test_name: str
    state_name: str   # "state0", "state1", ...
    direction: str    # "i" | "o"
    variable: str     # "<sut_name>.<variable>"
    value: str
    def as_csv_row(self) -> tuple[str, str, str, str, str]: ...  # the five fields in this order

def parse_counterexample_html(html: str, *, test_name: str, pou_name: str | None = None,
                              sut_name: str = "sut") -> tuple[CounterexampleRow, ...]: ...
def parse_counterexample_file(report_path: str | Path, *, test_name: str,
                              pou_name: str | None = None, sut_name: str = "sut"
                              ) -> tuple[CounterexampleRow, ...]: ...
def merge_traces(rows: Sequence[CounterexampleRow]) -> tuple[CounterexampleRow, ...]: ...
```

`pou_name` is accepted but has no effect on the result.

## `parse_verification_result`

The function looks for the first place in the HTML where a `<td ...>` cell contains only
`Result:` (case-insensitive, surrounding whitespace allowed, no tags inside the cell) and is
followed, after optional whitespace, by a second `<td ...>` cell whose content **starts** with
`<b>` (whitespace allowed before and after the tag). The verdict is the text after that `<b>`,
up to the next `<`. Internal whitespace is collapsed and the text is casefolded.

Real PLCverif reports always have this shape: `<td class="lnheader">Result:</td><td ...><b>Violated</b></td>`.
Shapes that do **not** match, and so give "missing its verification result":
- a label with markup, such as `<td><b>Result:</b></td>`;
- a next cell whose bold text is not at its start, such as `<td>verdict: <b>Satisfied</b></td>`
  (text before the `<b>`).

| Report shows | Returns / raises |
| --- | --- |
| `Satisfied` | `"satisfied"` (the requirement holds: the mutant is equivalent) |
| `Violated` | `"violated"` (there is a counterexample) |
| `Unknown` | `"unknown"` (for example, a NuSMV timeout) |
| any other word, e.g. `ERROR` | `PlcverifResultError("Unsupported PLCverif verification result: error")` |
| no `Result:` row | `PlcverifResultError("PLCverif report is missing its verification result")` |

## `parse_counterexample_html`

The input is the report's counterexample table. Every `<tr>` of the HTML becomes a row and every
`<td>`/`<th>` a cell. A cell's text is all the text inside it, including text in nested tags such
as `<small><i>INPUT BOOL</i></small>`. Whitespace runs are collapsed to one space and the text is
stripped. Character references (`&amp;`) are decoded. An empty cell gives `""`. The header row is the first row whose second cell
is `Variable` (case-insensitive) and that has at least 3 cells. Header cells that start with
`Beginning of Cycle` are input columns (`i`); cells that start with `End of Cycle` are output
columns (`o`). The k-th Beginning column and the k-th End column together form state `state<k-1>`.

A row below the header is turned into test rows as follows:

- Rows with fewer than 3 cells, and repeated header rows, are skipped.
- The first cell gives the direction, compared case-insensitively (`INPUT BOOL`, `input bool` and
  `Input` all count). Rows whose first cell starts with `INPUT` become input rows.
  Rows whose first cell starts with `OUTPUT` are kept only when the variable (after the
  `instance.` prefix is removed) starts with `original.`. All other rows are skipped, for example
  `LOCAL ...` rows, the mutant's outputs, and `instance.outputs_match`.
- The variable becomes `<sut_name>.<last dotted segment>`. For example,
  `instance.original.y0` becomes `sut.y0`, and `instance.x0` becomes `sut.x0`.
- Values are stripped. `true` and `false` (in any case) become `TRUE` and `FALSE`. Every other
  value is kept as it is, for example `0`, `19` and `3.5`. An empty cell gives the value `""`; the
  row is still produced.
- Rows are not de-duplicated. If two kept table rows give the same variable name (the same row
  twice, or two variables with the same last segment), each produces its own rows, so the result
  holds the same (state, direction, variable) more than once.
- An input row produces one test row per state, using that state's Beginning column. An output row
  produces one test row per state, using that state's End column.

The result is sorted by state number and then by direction (`i` before `o`). Within that order,
rows keep the order of the table, so that variables appear as they do in the report.

Errors:

| Condition | Error |
| --- | --- |
| `test_name` is blank | `ValueError("Counterexample test name must not be empty")` |
| no header row | `PlcverifResultError("PLCverif counterexample table is missing its header")` |
| no Beginning or no End columns, or different numbers of each | `PlcverifResultError("PLCverif counterexample table has no states")` |
| an INPUT/OUTPUT row with an empty variable | `PlcverifResultError("PLCverif counterexample contains an unnamed variable")` |
| a kept row lacks a column it needs (see below) | `PlcverifResultError("PLCverif counterexample row has fewer values than its header")` |
| no rows kept | `PlcverifResultError("PLCverif counterexample table contains no I/O variables")` |

**Short rows.** A row is not checked against the header's length. Only the columns the row is read
from must exist: an input row needs every `Beginning of Cycle` column, and a kept output row needs
every `End of Cycle` column. So with the header `["", "Variable", B1, E1, B2, E2]` (6 cells, the
Beginning columns at index 2 and 4, the End columns at 3 and 5):
- a 5-cell INPUT row passes (it uses columns 2 and 4);
- a 5-cell kept OUTPUT row raises (it needs column 5).

Rows with fewer than 3 cells are skipped without error, and so are rows that are not kept (for
example a short `LOCAL` row, or a short output row of the mutant).

A report with a `Satisfied` verdict has no counterexample table, so parsing it raises the
"missing its header" error.

`parse_counterexample_file` reads the file as UTF-8 and then parses it as above. If the path is not
a file, it raises `FileNotFoundError("PLCverif report not found: <path>")`.

## `merge_traces`

The input is rows from one or more tests; each test (`test_name`) is one trace. The function sorts
each trace by (state number, direction, variable). Two traces are identical when their sorted
`(state, direction, variable, value)` tuples are equal. Each set of identical traces is kept once,
and every row of that trace is renamed `mutants_<n1>__<n2>...`, listing the test names in their
first-seen order. A `mutant-` prefix on a name is dropped. A trace that nobody shares is renamed
too, to `mutants_<n>`.

The output lists the kept traces ordered by the first test name of each group (string order). Each
trace's rows are in its sorted order.

If `rows` is empty, it raises `ValueError("At least one trace row is required")`.

## Fixtures

- `tests/fixtures/reference/R1_g4ltl_ex4/plcverif/<uuid>/mutant-<short>.report.html` holds 55
  reports: 39 `Violated` and 16 `Satisfied`. `summary.json` in the same folder gives each one's
  `outcome` and, for counterexamples, `rows`.
- `R1_g4ltl_ex4/plcverif/<uuid>/tests.csv` holds, for each `Violated` report, the rows the old tool
  produced from it with `test_name = "mutant-<short>"` and `sut_name = "sut"`. These are expected
  values recorded from the tool. The file has no header line and uses the columns test, state,
  direction, variable, value. (Example: `0189c018-...` has 12 rows over 2 states.)
- `R2_gen_bit/plcverif/fb465ed5-.../mutant-fb465ed5.report.html` has the verdict `Unknown` (NuSMV
  timeout).
- `R3_ft_avg/plcverif/{5d4dbbcd,6dd46ef2,a0d9bf3f}-.../mutant-*.report.html` have the verdict
  `ERROR`, which is unsupported.

## Clauses from the mutation triage (phase 5)

These sharpen rules above; each names the inputs that tell the code apart from a near variant.
Checked against the code. The `<tr>`/`<td>` markup below is written out in full in a test.

- **RES-T1, `<th>` cells.** A `<th>` cell is read exactly like a `<td>` cell, both its start and
  its end tag. A table whose header row is made of `<th>` cells
  (`<tr><th></th><th>Variable</th><th>Beginning of Cycle 1</th><th>End of Cycle 1</th></tr>`)
  followed by `<tr><td>INPUT BOOL</td><td>instance.x0</td><td>TRUE</td></tr>` gives one row
  `("t", "state0", "i", "sut.x0", "TRUE")` (with `test_name="t"`).
- **RES-T2, a 3-cell header counts.** A header needs at least 3 cells, and exactly 3 is enough:
  the table `<tr><td></td><td>Variable</td><td>Beginning of Cycle 1</td></tr>` has a header (no
  "missing its header" error), and raises the "has no states" error, since it has no End column.
- **RES-T3, a 3-cell row is read.** A row is skipped only below 3 cells: with the header
  `["", "Variable", "Beginning of Cycle 1", "End of Cycle 1"]`, the 3-cell row
  `["INPUT BOOL", "instance.x0", "TRUE"]` gives the input row `state0`, `sut.x0`, `TRUE`.
- **RES-T4, a repeated header is skipped whatever its first cell.** Any row below the header
  whose second cell is `Variable` (any case) is skipped, even when its first cell starts with
  `INPUT` or `OUTPUT`: with the header above, the rows `["INPUT", "variable", "1", "2"]` and
  `["INPUT BOOL", "instance.x0", "1", "2"]` give only `state0`, `i`, `sut.x0`, `1`.
- **RES-T5, cells outside a row are ignored.** A `<td>` that is not inside a `<tr>` (before the
  first `<tr>`, or after a `</tr>` and before the next `<tr>`) is ignored, without an error: its
  text is in no row. Example: `<td>stray</td>` before the table, and `</tr><td>x</td>` between
  two rows, change nothing.
- **RES-T6, `parse_counterexample_file`'s default `sut_name` is `"sut"`.** Without `sut_name`,
  the variables are `sut.<name>`, as in `tests.csv` (for example `0189c018-...`'s report gives
  `sut.x0`).
