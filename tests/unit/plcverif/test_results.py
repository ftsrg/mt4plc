"""plcverif/results.py against docs/contracts/plcverif.results.md (clean-room).

Small HTML tables are built by hand in the shape of the recorded PLCverif reports; expected rows
are worked out by hand from the contract. The recorded reports and ``tests.csv`` files under
tests/fixtures/reference/R1_g4ltl_ex4 are expected values recorded from the old tool.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from mt4plc.plcverif.results import (
    CounterexampleRow,
    PlcverifResultError,
    merge_traces,
    parse_counterexample_file,
    parse_counterexample_html,
    parse_verification_result,
)

REFERENCE = Path(__file__).resolve().parents[2] / "fixtures" / "reference"
R1 = REFERENCE / "R1_g4ltl_ex4" / "plcverif"
R2 = REFERENCE / "R2_gen_bit" / "plcverif"
R3 = REFERENCE / "R3_ft_avg" / "plcverif"


def verdict_html(text: str) -> str:
    return (
        "<html><body><table>"
        '<tr><td class="lnheader">Job:</td><td>x</td></tr>'
        f'<tr><td class="lnheader">Result:</td><td bgcolor="#fff"><b>{text}</b></td></tr>'
        "</table></body></html>"
    )


def cell(text: str) -> str:
    return f'<td bgcolor="white">{text}</td>'


def header(cycles: int = 2, *, variable: str = "Variable") -> str:
    cols = "".join(
        f'<td width="70">Beginning of <b>Cycle {k}</b></td><td>End of <b>Cycle {k}</b></td>'
        for k in range(1, cycles + 1)
    )
    return f"<tr><td></td><td>{variable}</td>{cols}</tr>"


def row(kind: str, var: str, *values: str) -> str:
    cells = f"<td><small><i>{kind}</i></small></td><td><b>{var}</b></td>"
    return "<tr>" + cells + "".join(cell(v) for v in values) + "</tr>"


def table(*rows: str, head: str | None = None) -> str:
    body = (head or header()) + "".join(rows)
    return f"<html><body><h2>Counterexample</h2><table>{body}</table></body></html>"


def parse(html: str, **kw: str) -> tuple[CounterexampleRow, ...]:
    return parse_counterexample_html(html, test_name=kw.pop("test_name", "t"), **kw)


def tuples(rows: tuple[CounterexampleRow, ...]) -> list[tuple[str, str, str, str, str]]:
    return [r.as_csv_row() for r in rows]


def r1_items() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = json.loads((R1 / "summary.json").read_text(encoding="utf-8"))
    return items


# ---------------------------------------------------------------------- parse_verification_result


@pytest.mark.parametrize(
    ("shown", "expected"),
    [
        ("Satisfied", "satisfied"),
        ("Violated", "violated"),
        ("Unknown", "unknown"),
        ("SATISFIED", "satisfied"),
        ("  violated \n", "violated"),
        ("UnKnOwN", "unknown"),
    ],
)
def test_verdicts(shown: str, expected: str) -> None:
    assert parse_verification_result(verdict_html(shown)) == expected


@pytest.mark.parametrize(
    ("shown", "message"),
    [
        ("ERROR", "error"),
        ("Not   Satisfied", "not satisfied"),  # internal whitespace collapsed
        ("Not\n\t Satisfied", "not satisfied"),
        ("Timeout", "timeout"),
    ],
)
def test_unsupported_verdict(shown: str, message: str) -> None:
    with pytest.raises(PlcverifResultError) as err:
        parse_verification_result(verdict_html(shown))
    assert str(err.value) == f"Unsupported PLCverif verification result: {message}"
    assert isinstance(err.value, ValueError)


def test_internal_whitespace_is_collapsed_into_one_space() -> None:
    with pytest.raises(PlcverifResultError, match=r"result: a b$"):
        parse_verification_result(verdict_html("A \r\n  B"))


def test_missing_result_row() -> None:
    html = "<table><tr><td>Job:</td><td><b>Satisfied</b></td></tr></table>"
    with pytest.raises(PlcverifResultError) as err:
        parse_verification_result(html)
    assert str(err.value) == "PLCverif report is missing its verification result"


@pytest.mark.parametrize("html", ["", "<html></html>", "no markup at all"])
def test_result_row_missing_in_degenerate_input(html: str) -> None:
    with pytest.raises(PlcverifResultError, match="missing its verification result"):
        parse_verification_result(html)


def test_first_result_row_is_used() -> None:
    html = (
        "<table>"
        "<tr><td>Result:</td><td><b>Violated</b></td></tr>"
        "<tr><td>Result:</td><td><b>Satisfied</b></td></tr>"
        "</table>"
    )
    assert parse_verification_result(html) == "violated"


def test_label_cell_may_have_surrounding_whitespace() -> None:
    html = (
        '<table><tr><td class="lnheader"> \n Result: \n</td><td><b>Satisfied</b></td></tr></table>'
    )
    assert parse_verification_result(html) == "satisfied"


@pytest.mark.parametrize(
    "next_cell",
    [
        "<td><b>Violated</b></td>",
        '<td bgcolor="#E34234"><b>Violated</b></td>',
        "<td>  \n <b>Violated</b>  </td>",
        "<td><b>  Violated  </b></td>",
        "<td><b>Violated</b> and trailing text</td>",
        "<td><b>Violated<i>x</i></b></td>",  # the verdict ends at the next "<"
    ],
)
def test_next_cell_must_start_with_the_bold_tag(next_cell: str) -> None:
    html = f"<table><tr><td>Result:</td>{next_cell}</tr></table>"
    assert parse_verification_result(html) == "violated"


@pytest.mark.parametrize(
    "row_html",
    [
        "<td>verdict: <b>Satisfied</b></td>",  # text before the <b>
        "<td>note <b>Violated</b> trailing</td>",
    ],
)
def test_bold_text_not_at_the_start_of_the_next_cell_is_missing(row_html: str) -> None:
    html = f"<table><tr><td>Result:</td>{row_html}</tr></table>"
    with pytest.raises(PlcverifResultError) as err:
        parse_verification_result(html)
    assert str(err.value) == "PLCverif report is missing its verification result"


@pytest.mark.parametrize(
    "label",
    ["<td><b>Result:</b></td>", "<td><i>Result:</i></td>", "<td><b>Result:</b>x</td>"],
)
def test_a_label_with_markup_does_not_count(label: str) -> None:
    html = f"<table><tr>{label}<td><b>Violated</b></td></tr></table>"
    with pytest.raises(PlcverifResultError) as err:
        parse_verification_result(html)
    assert str(err.value) == "PLCverif report is missing its verification result"


@pytest.mark.parametrize("label", ["RESULT:", "result:", "  Result:\n"])
def test_label_text_is_case_insensitive_with_surrounding_whitespace(label: str) -> None:
    html = f'<table><tr><td class="x">{label}</td><td><b>Unknown</b></td></tr></table>'
    assert parse_verification_result(html) == "unknown"


def test_a_label_that_only_contains_result_is_needed() -> None:
    html = "<table><tr><td>Last Result:</td><td><b>Violated</b></td></tr></table>"
    with pytest.raises(PlcverifResultError, match="missing its verification result"):
        parse_verification_result(html)


def test_a_skipped_label_without_the_bold_cell_lets_a_later_match_win() -> None:
    html = (
        "<table><tr><td>Result:</td><td>plain</td></tr>"
        "<tr><td>Result:</td><td><b>Satisfied</b></td></tr></table>"
    )
    assert parse_verification_result(html) == "satisfied"


def test_recorded_r1_verdicts_match_the_recorded_outcomes() -> None:
    items = r1_items()
    assert len(items) == 55
    verdicts = {"violated": 0, "satisfied": 0}
    for item in items:
        report = next((R1 / str(item["id"])).glob("*.report.html"))
        verdict = parse_verification_result(report.read_text(encoding="utf-8"))
        expected = {"counterexample": "violated", "equivalent": "satisfied"}[str(item["outcome"])]
        assert verdict == expected, item["id"]
        verdicts[verdict] += 1
    assert verdicts == {"violated": 39, "satisfied": 16}


def test_recorded_r2_report_is_unknown() -> None:
    [report] = R2.glob("*/*.report.html")
    assert parse_verification_result(report.read_text(encoding="utf-8")) == "unknown"


@pytest.mark.parametrize("short", ["5d4dbbcd", "6dd46ef2", "a0d9bf3f"])
def test_recorded_r3_reports_are_unsupported_error(short: str) -> None:
    [report] = R3.glob(f"{short}-*/*.report.html")
    with pytest.raises(PlcverifResultError) as err:
        parse_verification_result(report.read_text(encoding="utf-8"))
    assert str(err.value) == "Unsupported PLCverif verification result: error"


# ---------------------------------------------------------------------------- CounterexampleRow


def test_as_csv_row_is_the_five_fields_in_order() -> None:
    r = CounterexampleRow("t1", "state3", "o", "sut.y", "FALSE")
    assert r.as_csv_row() == ("t1", "state3", "o", "sut.y", "FALSE")
    assert (r.test_name, r.state_name, r.direction, r.variable, r.value) == r.as_csv_row()


def test_counterexample_row_is_frozen_and_comparable() -> None:
    a = CounterexampleRow("t", "state0", "i", "sut.x", "1")
    assert a == CounterexampleRow("t", "state0", "i", "sut.x", "1")
    assert hash(a) == hash(CounterexampleRow("t", "state0", "i", "sut.x", "1"))
    with pytest.raises(AttributeError):
        a.value = "2"  # type: ignore[misc]


# -------------------------------------------------------------------- parse_counterexample_html


def test_basic_two_state_table_is_sorted_and_prefixed() -> None:
    html = table(
        # outputs appear before the inputs in the report, as in the recorded ones
        row("OUTPUT BOOL", "instance.mutant.y0", "false", "false", "false", "true"),
        row("OUTPUT BOOL", "instance.original.y0", "false", "false", "false", "true"),
        row("OUTPUT BOOL", "instance.outputs_match", "false", "true", "true", "false"),
        row("INPUT BOOL", "instance.x1", "TRUE", "true", "False", "false"),
        row("INPUT INT", "instance.x0", "3.5", "4", "19", "-2"),
    )
    assert tuples(parse(html, test_name="mutant-ab")) == [
        ("mutant-ab", "state0", "i", "sut.x1", "TRUE"),
        ("mutant-ab", "state0", "i", "sut.x0", "3.5"),
        ("mutant-ab", "state0", "o", "sut.y0", "FALSE"),
        ("mutant-ab", "state1", "i", "sut.x1", "FALSE"),
        ("mutant-ab", "state1", "i", "sut.x0", "19"),
        ("mutant-ab", "state1", "o", "sut.y0", "TRUE"),
    ]


def test_returns_a_tuple_of_counterexample_rows() -> None:
    result = parse(table(row("INPUT BOOL", "instance.a", "true", "true", "true", "true")))
    assert isinstance(result, tuple)
    assert all(isinstance(r, CounterexampleRow) for r in result)


def test_inputs_use_beginning_columns_and_outputs_use_end_columns() -> None:
    html = table(
        row("INPUT INT", "instance.a", "b1", "e1", "b2", "e2"),
        row("OUTPUT INT", "instance.original.r", "B1", "E1", "B2", "E2"),
    )
    assert tuples(parse(html)) == [
        ("t", "state0", "i", "sut.a", "b1"),
        ("t", "state0", "o", "sut.r", "E1"),
        ("t", "state1", "i", "sut.a", "b2"),
        ("t", "state1", "o", "sut.r", "E2"),
    ]


def test_kth_beginning_pairs_with_kth_end_when_columns_are_not_interleaved() -> None:
    head = (
        "<tr><td></td><td>Variable</td><td>Beginning of Cycle 1</td><td>Beginning of Cycle 2</td>"
        "<td>End of Cycle 1</td><td>End of Cycle 2</td></tr>"
    )
    html = table(
        row("INPUT INT", "instance.a", "b1", "b2", "e1", "e2"),
        row("OUTPUT INT", "instance.original.r", "p", "q", "r", "s"),
        head=head,
    )
    assert tuples(parse(html)) == [
        ("t", "state0", "i", "sut.a", "b1"),
        ("t", "state0", "o", "sut.r", "r"),
        ("t", "state1", "i", "sut.a", "b2"),
        ("t", "state1", "o", "sut.r", "s"),
    ]


def test_three_cycles_give_three_states() -> None:
    html = table(row("INPUT INT", "instance.a", "1", "x", "2", "x", "3", "x"), head=header(3))
    assert [(r.state_name, r.value) for r in parse(html)] == [
        ("state0", "1"),
        ("state1", "2"),
        ("state2", "3"),
    ]


def test_eleven_states_are_ordered_by_state_number_not_by_text() -> None:
    n = 11
    values = [v for k in range(n) for v in (f"b{k}", f"e{k}")]
    html = table(
        row("INPUT INT", "instance.a", *values),
        row("OUTPUT INT", "instance.original.r", *values),
        head=header(n),
    )
    assert [(r.state_name, r.direction) for r in parse(html)] == [
        (f"state{k}", d) for k in range(n) for d in ("i", "o")
    ]


def test_variable_naming_and_sut_name() -> None:
    html = table(
        row("INPUT INT", "instance.x0", "1", "1", "1", "1"),
        row("INPUT INT", "plain", "2", "2", "2", "2"),
        row("INPUT INT", "instance.deep.er.field", "3", "3", "3", "3"),
        row("OUTPUT INT", "instance.original.y0", "4", "4", "4", "4"),
        row("OUTPUT INT", "original.y1", "5", "5", "5", "5"),
        row("OUTPUT INT", "instance.original.s.f", "6", "6", "6", "6"),
    )
    default = [r.variable for r in parse(html) if r.state_name == "state0"]
    assert default == ["sut.x0", "sut.plain", "sut.field", "sut.y0", "sut.y1", "sut.f"]
    custom = [r.variable for r in parse(html, sut_name="dut") if r.state_name == "state0"]
    assert custom == ["dut.x0", "dut.plain", "dut.field", "dut.y0", "dut.y1", "dut.f"]


def test_pou_name_has_no_effect() -> None:
    html = table(
        row("INPUT BOOL", "instance.a", "true", "false", "false", "true"),
        row("OUTPUT BOOL", "instance.original.b", "true", "false", "false", "true"),
    )
    assert parse(html, pou_name="FB_Anything") == parse(html)
    assert parse_counterexample_html(html, test_name="t", pou_name=None) == parse(html)


@pytest.mark.parametrize(
    "skipped",
    [
        row("LOCAL LINT", "instance.original.cstate", "0", "1", "2", "3"),
        row("LOCAL BOOL", "instance.mutant.t", "1", "1", "1", "1"),
        row("OUTPUT BOOL", "instance.mutant.y0", "1", "1", "1", "1"),
        row("OUTPUT BOOL", "instance.outputs_match", "1", "1", "1", "1"),
        row("OUTPUT BOOL", "instance.y0", "1", "1", "1", "1"),
        row("", "instance.x0", "1", "1", "1", "1"),
        row("WHATEVER", "instance.x0", "1", "1", "1", "1"),
    ],
)
def test_other_rows_are_skipped(skipped: str) -> None:
    keep = row("INPUT BOOL", "instance.k", "true", "true", "true", "true")
    assert [r.variable for r in parse(table(skipped, keep))] == ["sut.k", "sut.k"]


def test_direction_comes_from_the_start_of_the_first_cell() -> None:
    html = table(
        row("INPUT_FOO BOOL", "instance.a", "1", "1", "1", "1"),
        row("OUTPUT_FOO", "instance.original.b", "2", "2", "2", "2"),
    )
    assert [(r.direction, r.variable) for r in parse(html)] == [
        ("i", "sut.a"),
        ("o", "sut.b"),
        ("i", "sut.a"),
        ("o", "sut.b"),
    ]


def test_short_rows_and_repeated_headers_are_skipped() -> None:
    html = table(
        "<tr><td>INPUT</td><td>instance.zz</td></tr>",  # 2 cells
        "<tr><td>stray</td></tr>",
        header(),  # a repeated header row
        row("INPUT BOOL", "instance.a", "true", "true", "false", "false"),
        "<tr></tr>",
    )
    assert tuples(parse(html)) == [
        ("t", "state0", "i", "sut.a", "TRUE"),
        ("t", "state1", "i", "sut.a", "FALSE"),
    ]


@pytest.mark.parametrize("spelling", ["Variable", "VARIABLE", "variable"])
def test_header_variable_is_case_insensitive_and_the_first_matching_row_is_the_header(
    spelling: str,
) -> None:
    html = (
        "<table><tr><td>a</td><td>Foo</td><td>b</td></tr>"  # second cell is not Variable
        + header(1, variable=spelling)
        + row("INPUT INT", "instance.a", "7", "8")
        + "</table>"
    )
    assert tuples(parse(html)) == [("t", "state0", "i", "sut.a", "7")]


def test_header_row_needs_at_least_three_cells() -> None:
    html = "<table><tr><td></td><td>Variable</td></tr></table>"
    with pytest.raises(PlcverifResultError) as err:
        parse(html)
    assert str(err.value) == "PLCverif counterexample table is missing its header"


def test_values_are_stripped_and_booleans_normalised_other_values_kept() -> None:
    html = table(
        row("INPUT BOOL", "instance.a", "  true ", "x", " FALSE\n", "x"),
        row("INPUT BOOL", "instance.b", "True", "x", "fAlSe", "x"),
        row("INPUT STRING", "instance.c", "  hello world ", "x", "3.5", "x"),
        row("INPUT BOOL", "instance.d", "trueish", "x", "falsey", "x"),
    )
    got = {(r.state_name, r.variable): r.value for r in parse(html)}
    assert got == {
        ("state0", "sut.a"): "TRUE",
        ("state1", "sut.a"): "FALSE",
        ("state0", "sut.b"): "TRUE",
        ("state1", "sut.b"): "FALSE",
        ("state0", "sut.c"): "hello world",
        ("state1", "sut.c"): "3.5",
        ("state0", "sut.d"): "trueish",
        ("state1", "sut.d"): "falsey",
    }


def test_row_order_within_state_and_direction_follows_the_table() -> None:
    names = ["x3", "x1", "x2", "x0"]
    html = table(*[row("INPUT BOOL", f"instance.{n}", "true", "x", "true", "x") for n in names])
    assert [r.variable for r in parse(html) if r.state_name == "state1"] == [
        f"sut.{n}" for n in names
    ]


@pytest.mark.parametrize("name", ["", "   ", "\t\n"])
def test_blank_test_name(name: str) -> None:
    html = table(row("INPUT BOOL", "instance.a", "1", "1", "1", "1"))
    with pytest.raises(ValueError, match=r"^Counterexample test name must not be empty$") as err:
        parse_counterexample_html(html, test_name=name)
    assert not isinstance(err.value, PlcverifResultError)


@pytest.mark.parametrize("html", ["", "<html></html>", "<table><tr><td>a</td></tr></table>"])
def test_no_header(html: str) -> None:
    with pytest.raises(PlcverifResultError) as err:
        parse(html)
    assert str(err.value) == "PLCverif counterexample table is missing its header"


@pytest.mark.parametrize(
    "head",
    [
        "<tr><td></td><td>Variable</td><td>Beginning of Cycle 1</td><td>x</td></tr>",  # no End
        "<tr><td></td><td>Variable</td><td>End of Cycle 1</td><td>x</td></tr>",  # no Beginning
        "<tr><td></td><td>Variable</td><td>x</td><td>y</td></tr>",  # neither
        (  # unequal numbers
            "<tr><td></td><td>Variable</td><td>Beginning of Cycle 1</td>"
            "<td>End of Cycle 1</td><td>Beginning of Cycle 2</td></tr>"
        ),
        (
            "<tr><td></td><td>Variable</td><td>Beginning of Cycle 1</td>"
            "<td>End of Cycle 1</td><td>End of Cycle 2</td></tr>"
        ),
    ],
)
def test_header_without_matching_states(head: str) -> None:
    html = f"<table>{head}{row('INPUT BOOL', 'instance.a', '1', '1', '1')}</table>"
    with pytest.raises(PlcverifResultError) as err:
        parse(html)
    assert str(err.value) == "PLCverif counterexample table has no states"


def test_unnamed_input_variable() -> None:
    html = table(row("INPUT BOOL", "", "1", "1", "1", "1"))
    with pytest.raises(PlcverifResultError) as err:
        parse(html)
    assert str(err.value) == "PLCverif counterexample contains an unnamed variable"


def test_unnamed_variable_with_blank_text() -> None:
    html = table(row("INPUT BOOL", "  ", "1", "1", "1", "1"))
    with pytest.raises(PlcverifResultError, match="unnamed variable"):
        parse(html)


def test_unnamed_output_variable() -> None:
    html = table(row("OUTPUT BOOL", "", "1", "1", "1", "1"))
    with pytest.raises(PlcverifResultError, match="unnamed variable"):
        parse(html)


def test_input_row_only_needs_its_beginning_columns() -> None:
    """Header of 6 cells (Beginning at 2 and 4, End at 3 and 5): a 5-cell INPUT row passes."""
    html = table(row("INPUT BOOL", "instance.a", "1", "x", "2"))  # 2 + 3 = 5 cells
    assert tuples(parse(html)) == [
        ("t", "state0", "i", "sut.a", "1"),
        ("t", "state1", "i", "sut.a", "2"),
    ]


def test_input_row_missing_a_beginning_column_raises() -> None:
    html = table(row("INPUT BOOL", "instance.a", "1", "x"))  # 4 cells: no column 4
    with pytest.raises(PlcverifResultError) as err:
        parse(html)
    assert str(err.value) == "PLCverif counterexample row has fewer values than its header"


def test_five_cell_kept_output_row_raises() -> None:
    html = table(row("OUTPUT BOOL", "instance.original.a", "1", "1", "1"))  # needs column 5
    with pytest.raises(PlcverifResultError) as err:
        parse(html)
    assert str(err.value) == "PLCverif counterexample row has fewer values than its header"


def test_six_cell_output_row_passes() -> None:
    html = table(row("OUTPUT BOOL", "instance.original.a", "1", "e1", "2", "e2"))
    assert [r.value for r in parse(html)] == ["e1", "e2"]


def test_skipped_row_shorter_than_header_is_no_error() -> None:
    html = table(
        row("LOCAL INT", "instance.original.c", "1", "1"),
        row("OUTPUT INT", "instance.mutant.c", "1", "1", "1"),
        row("INPUT INT", "instance.a", "5", "5", "5", "5"),
    )
    assert [r.variable for r in parse(html)] == ["sut.a", "sut.a"]


def test_row_longer_than_the_header_is_fine() -> None:
    html = table(row("INPUT INT", "instance.a", "1", "2", "3", "4", "5", "6"))
    assert [r.value for r in parse(html)] == ["1", "3"]


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [row("LOCAL INT", "instance.original.c", "1", "1", "1", "1")],
        [row("OUTPUT BOOL", "instance.mutant.y", "1", "1", "1", "1")],
        [row("OUTPUT BOOL", "instance.outputs_match", "1", "1", "1", "1")],
    ],
)
def test_no_io_rows(rows: list[str]) -> None:
    with pytest.raises(PlcverifResultError) as err:
        parse(table(*rows))
    assert str(err.value) == "PLCverif counterexample table contains no I/O variables"


def test_satisfied_report_has_no_counterexample_table() -> None:
    with pytest.raises(PlcverifResultError, match="missing its header"):
        parse(verdict_html("Satisfied"))


def test_recorded_satisfied_reports_have_no_header() -> None:
    satisfied = [i for i in r1_items() if i["outcome"] == "equivalent"]
    assert len(satisfied) == 16
    for item in satisfied:
        report = next((R1 / str(item["id"])).glob("*.report.html"))
        with pytest.raises(PlcverifResultError, match="missing its header"):
            parse_counterexample_html(report.read_text(encoding="utf-8"), test_name="t")


@pytest.mark.parametrize("kind", ["input bool", "Input", "iNpUt INT"])
def test_input_direction_is_case_insensitive(kind: str) -> None:
    html = table(row(kind, "instance.a", "1", "x", "2", "x"))
    assert [(r.direction, r.value) for r in parse(html)] == [("i", "1"), ("i", "2")]


@pytest.mark.parametrize("kind", ["output bool", "Output", "oUtPuT INT"])
def test_output_direction_is_case_insensitive(kind: str) -> None:
    html = table(row(kind, "instance.original.a", "x", "1", "x", "2"))
    assert [(r.direction, r.value) for r in parse(html)] == [("o", "1"), ("o", "2")]


def test_an_empty_value_cell_gives_an_empty_value_and_the_row_is_kept() -> None:
    html = table(row("INPUT STRING", "instance.s", "", "x", "  ", "x"))
    assert tuples(parse(html)) == [
        ("t", "state0", "i", "sut.s", ""),
        ("t", "state1", "i", "sut.s", ""),
    ]


def test_the_same_row_twice_gives_every_row_twice() -> None:
    one = row("INPUT INT", "instance.a", "1", "x", "2", "x")
    assert tuples(parse(table(one, one))) == [
        ("t", "state0", "i", "sut.a", "1"),
        ("t", "state0", "i", "sut.a", "1"),
        ("t", "state1", "i", "sut.a", "2"),
        ("t", "state1", "i", "sut.a", "2"),
    ]


def test_two_variables_with_the_same_last_segment_both_appear() -> None:
    html = table(
        row("INPUT INT", "instance.p.x", "1", "x", "2", "x"),
        row("INPUT INT", "instance.q.x", "3", "x", "4", "x"),
    )
    assert [(r.state_name, r.variable, r.value) for r in parse(html)] == [
        ("state0", "sut.x", "1"),
        ("state0", "sut.x", "3"),
        ("state1", "sut.x", "2"),
        ("state1", "sut.x", "4"),
    ]


def test_cell_text_includes_nested_tags_collapses_whitespace_and_decodes_references() -> None:
    html = table(
        "<tr><td><small><i>INPUT\n   BOOL</i></small></td><td><b>instance.a</b></td>"
        "<td>one \n  <b>two</b>&amp;three</td><td>x</td><td>&lt;4&gt;</td><td>x</td></tr>"
    )
    assert [r.value for r in parse(html)] == ["one two&three", "<4>"]


def test_header_cells_with_nested_tags_are_read_as_text() -> None:
    head = (
        "<tr><td></td><td><b>Variable</b></td><td>Beginning of <b>Cycle 1</b></td>"
        "<td>End  of\n <i>Cycle 1</i></td></tr>"
    )
    html = table(row("INPUT INT", "instance.a", "5", "x"), head=head)
    assert [r.value for r in parse(html)] == ["5"]


def recorded_plan_rows(job: Path) -> list[tuple[str, ...]]:
    lines = (job / "tests.csv").read_text(encoding="utf-8").splitlines()
    return [tuple(line.split(",")) for line in lines if line]


def test_recorded_r1_counterexamples_equal_the_recorded_tests_csv() -> None:
    violated = [i for i in r1_items() if i["outcome"] == "counterexample"]
    assert len(violated) == 39
    for item in violated:
        job = R1 / str(item["id"])
        [report] = job.glob("*.report.html")
        short = report.name.removesuffix(".report.html")
        assert short == f"mutant-{str(item['id'])[:8]}"
        rows = parse_counterexample_html(report.read_text(encoding="utf-8"), test_name=short)
        assert [r.as_csv_row() for r in rows] == recorded_plan_rows(job), item["id"]
        assert len(rows) == item["rows"]


def test_recorded_example_0189c018_has_12_rows_over_2_states() -> None:
    job = next(R1.glob("0189c018-*"))
    [report] = job.glob("*.report.html")
    rows = parse_counterexample_file(report, test_name="mutant-0189c018")
    assert len(rows) == 12
    assert {r.state_name for r in rows} == {"state0", "state1"}
    assert [r.value for r in rows[:6]] == ["TRUE", "FALSE", "TRUE", "FALSE", "FALSE", "FALSE"]


# --------------------------------------------------------------------- parse_counterexample_file


def test_file_equals_html_parse(tmp_path: Path) -> None:
    html = table(row("INPUT BOOL", "instance.a", "true", "x", "false", "x"))
    path = tmp_path / "r.html"
    path.write_text(html, encoding="utf-8")
    expected = parse(html, test_name="m", sut_name="dut")
    assert parse_counterexample_file(path, test_name="m", sut_name="dut") == expected
    assert parse_counterexample_file(str(path), test_name="m", sut_name="dut") == expected
    assert parse_counterexample_file(path, test_name="m", pou_name="P", sut_name="dut") == expected


def test_file_is_read_as_utf8(tmp_path: Path, windows_text_defaults: None) -> None:
    html = table(row("INPUT STRING", "instance.s", "héllo ✓", "x", "ü", "x"))
    path = tmp_path / "r.html"
    path.write_bytes(html.encode("utf-8"))
    rows = parse_counterexample_file(path, test_name="t")
    assert [r.value for r in rows] == ["héllo ✓", "ü"]


@pytest.mark.parametrize("kind", ["missing", "directory"])
def test_file_not_found(tmp_path: Path, kind: str) -> None:
    path = tmp_path / "gone.html"
    if kind == "directory":
        path.mkdir()
    with pytest.raises(FileNotFoundError) as err:
        parse_counterexample_file(path, test_name="t")
    assert err.value.args == (f"PLCverif report not found: {path}",)


def test_file_not_found_message_for_a_str_path(tmp_path: Path) -> None:
    path = str(tmp_path / "gone.html")
    with pytest.raises(FileNotFoundError, match=re.escape(f"PLCverif report not found: {path}")):
        parse_counterexample_file(path, test_name="t")


def test_file_errors_of_the_parser_propagate(tmp_path: Path) -> None:
    path = tmp_path / "r.html"
    path.write_text(verdict_html("Satisfied"), encoding="utf-8")
    with pytest.raises(PlcverifResultError, match="missing its header"):
        parse_counterexample_file(path, test_name="t")
    with pytest.raises(ValueError, match="test name must not be empty"):
        parse_counterexample_file(path, test_name=" ")


# -------------------------------------------------------------------------------- merge_traces


def r(test: str, state: int, direction: str, var: str, value: str) -> CounterexampleRow:
    return CounterexampleRow(test, f"state{state}", direction, f"sut.{var}", value)


def trace(test: str, *spec: tuple[int, str, str, str]) -> list[CounterexampleRow]:
    return [r(test, s, d, v, val) for s, d, v, val in spec]


T = ((0, "i", "a", "1"), (0, "o", "y", "TRUE"), (1, "i", "a", "2"))


def test_identical_traces_merge_and_get_a_joined_name() -> None:
    rows = trace("mutant-bb", *T) + trace("mutant-aa", *T) + trace("mutant-cc", *T)
    merged = merge_traces(rows)
    assert {m.test_name for m in merged} == {"mutants_bb__aa__cc"}
    assert [(m.state_name, m.direction, m.variable, m.value) for m in merged] == [
        ("state0", "i", "sut.a", "1"),
        ("state0", "o", "sut.y", "TRUE"),
        ("state1", "i", "sut.a", "2"),
    ]


def test_different_traces_stay_apart_and_are_renamed_too() -> None:
    other = ((0, "i", "a", "9"),)
    merged = merge_traces(trace("mutant-1", *T) + trace("mutant-2", *other))
    assert [m.test_name for m in merged] == ["mutants_1"] * 3 + ["mutants_2"]


def test_name_without_prefix_is_kept_and_only_the_prefix_is_dropped() -> None:
    merged = merge_traces(trace("plain", *T) + trace("mutant-x", *T))
    assert {m.test_name for m in merged} == {"mutants_plain__x"}


def test_prefix_is_dropped_only_at_the_start() -> None:
    merged = merge_traces(trace("a-mutant-b", *T))
    assert {m.test_name for m in merged} == {"mutants_a-mutant-b"}


def test_traces_are_sorted_and_compared_after_sorting() -> None:
    shuffled = [
        r("t2", 1, "i", "a", "2"),
        r("t2", 0, "o", "y", "TRUE"),
        r("t2", 0, "i", "a", "1"),
    ]
    merged = merge_traces(trace("t1", *T) + shuffled)
    assert {m.test_name for m in merged} == {"mutants_t1__t2"}
    assert [(m.state_name, m.direction) for m in merged] == [
        ("state0", "i"),
        ("state0", "o"),
        ("state1", "i"),
    ]


def test_sort_key_is_state_number_then_direction_then_variable() -> None:
    rows = [
        r("t", 10, "i", "a", "1"),
        r("t", 2, "o", "b", "1"),
        r("t", 2, "o", "a", "1"),
        r("t", 2, "i", "z", "1"),
        r("t", 2, "i", "b", "1"),
        r("t", 1, "o", "q", "1"),
    ]
    merged = merge_traces(rows)
    assert [(m.state_name, m.direction, m.variable) for m in merged] == [
        ("state1", "o", "sut.q"),
        ("state2", "i", "sut.b"),
        ("state2", "i", "sut.z"),
        ("state2", "o", "sut.a"),
        ("state2", "o", "sut.b"),
        ("state10", "i", "sut.a"),
    ]


def test_rows_of_one_test_need_not_be_adjacent() -> None:
    a = trace("t1", *T)
    b = trace("t2", (0, "i", "a", "7"))
    merged = merge_traces([a[0], b[0], a[1], a[2]])
    assert [m.test_name for m in merged] == ["mutants_t1"] * 3 + ["mutants_t2"]


def test_value_difference_is_a_different_trace() -> None:
    changed = tuple((s, d, v, "X" if (s, d) == (1, "i") else val) for s, d, v, val in T)
    merged = merge_traces(trace("t1", *T) + trace("t2", *changed))
    assert sorted({m.test_name for m in merged}) == ["mutants_t1", "mutants_t2"]


def test_state_direction_and_variable_differences_are_different_traces() -> None:
    base = trace("t0", (0, "i", "a", "1"))
    variants = [
        trace("t1", (1, "i", "a", "1")),
        trace("t2", (0, "o", "a", "1")),
        trace("t3", (0, "i", "b", "1")),
        trace("t4", (0, "i", "a", "1"), (0, "i", "b", "1")),  # a longer trace
    ]
    merged = merge_traces(base + [x for v in variants for x in v])
    assert sorted({m.test_name for m in merged}) == [f"mutants_t{k}" for k in range(5)]


def test_traces_are_ordered_by_the_first_test_name_of_each_group() -> None:
    other = ((0, "i", "a", "9"),)
    rows = trace("m", *T) + trace("b", *other) + trace("a", *T)  # group (m, a), group (b)
    merged = merge_traces(rows)
    # groups ordered by their first name: "b" < "m"
    assert [m.test_name for m in merged] == ["mutants_b"] + ["mutants_m__a"] * 3


def test_group_order_is_string_order_not_input_order() -> None:
    one = ((0, "i", "a", "1"),)
    two = ((0, "i", "a", "2"),)
    three = ((0, "i", "a", "3"),)
    rows = trace("t30", *three) + trace("t100", *one) + trace("t2", *two)
    assert [m.test_name for m in merge_traces(rows)] == [
        "mutants_t100",
        "mutants_t2",
        "mutants_t30",
    ]


def test_names_are_listed_in_first_seen_order() -> None:
    z = trace("z", *T)
    rows = z[:1] + trace("m", *T) + trace("a", *T) + z[1:]
    # the rows of "z" are split around the others, but "z" was seen first
    assert {m.test_name for m in merge_traces(rows)} == {"mutants_z__m__a"}


def test_single_row_input() -> None:
    [only] = merge_traces([r("mutant-q", 0, "o", "y", "1")])
    assert only == CounterexampleRow("mutants_q", "state0", "o", "sut.y", "1")


def test_empty_input() -> None:
    with pytest.raises(ValueError, match=r"^At least one trace row is required$"):
        merge_traces([])


def test_input_is_not_modified() -> None:
    rows = trace("t", *T)
    before = list(rows)
    merge_traces(rows)
    assert rows == before


def test_merge_of_recorded_r1_rows() -> None:
    rows: list[CounterexampleRow] = []
    for item in r1_items():
        if item["outcome"] == "counterexample":
            rows += [CounterexampleRow(*t) for t in recorded_plan_rows(R1 / str(item["id"]))]
    names = {r_.test_name for r_ in rows}
    assert len(names) == 39
    merged = merge_traces(rows)
    group_order = list(dict.fromkeys(m.test_name for m in merged))
    # every mutant appears exactly once, in exactly one group
    seen = [n for g in group_order for n in g.removeprefix("mutants_").split("__")]
    assert sorted(seen) == sorted(n.removeprefix("mutant-") for n in names)
    # the rows of a group are one trace: the 12 rows of a recorded counterexample
    assert all(sum(1 for m in merged if m.test_name == g) == 12 for g in group_order)
    # groups are ordered by their first name
    firsts = [g.removeprefix("mutants_").split("__")[0] for g in group_order]
    assert firsts == sorted(firsts)


_names = st.text(alphabet="abcdefgh", min_size=1, max_size=3)
_row_spec = st.tuples(
    st.integers(0, 3),
    st.sampled_from("io"),
    st.sampled_from(["a", "b", "c"]),
    st.sampled_from(["0", "1", "2"]),
)


@st.composite
def _traces(draw: st.DrawFn) -> dict[str, list[tuple[int, str, str, str]]]:
    names = draw(st.lists(_names, min_size=1, max_size=6, unique=True))
    # one value per (state, direction, variable): the contract sorts by that key only
    return {
        n: draw(st.lists(_row_spec, min_size=1, max_size=5, unique_by=lambda t: t[:3]))
        for n in names
    }


@given(_traces())
def test_merge_invariants(traces: dict[str, list[tuple[int, str, str, str]]]) -> None:
    rows = [r(name, *spec) for name, specs in traces.items() for spec in specs]
    merged = merge_traces(rows)

    def key(t: str) -> tuple[tuple[int, str, str, str], ...]:
        return tuple(sorted((s, d, f"sut.{v}", val) for s, d, v, val in traces[t]))

    groups: dict[tuple[tuple[int, str, str, str], ...], list[str]] = {}
    for name in traces:  # dict order is the first-seen order
        groups.setdefault(key(name), []).append(name)

    out_names = list(dict.fromkeys(m.test_name for m in merged))
    assert sorted(out_names) == sorted("mutants_" + "__".join(g) for g in groups.values())
    # ordered by the first test name of each group
    firsts = [n.removeprefix("mutants_").split("__")[0] for n in out_names]
    assert firsts == sorted(firsts)
    # each kept trace holds its sorted rows, unchanged apart from the name, contiguously
    for g_key, names in groups.items():
        mine = [m for m in merged if m.test_name == "mutants_" + "__".join(names)]
        got = tuple((int(m.state_name[5:]), m.direction, m.variable, m.value) for m in mine)
        assert got == g_key
    assert [m.test_name for m in merged] == sorted(
        (m.test_name for m in merged), key=out_names.index
    )


# ---------------------------------------------------------- clauses from the mutation triage


def test_res_t1_th_cells_are_read_like_td_cells() -> None:
    html = (
        "<table><tr><th></th><th>Variable</th><th>Beginning of Cycle 1</th>"
        "<th>End of Cycle 1</th></tr>"
        "<tr><td>INPUT BOOL</td><td>instance.x0</td><td>TRUE</td></tr></table>"
    )
    assert tuples(parse(html)) == [("t", "state0", "i", "sut.x0", "TRUE")]


def test_res_t1_th_cells_in_a_body_row_too() -> None:
    html = (
        "<table><tr><td></td><td>Variable</td><td>Beginning of Cycle 1</td>"
        "<td>End of Cycle 1</td></tr>"
        "<tr><th>INPUT BOOL</th><th>instance.x0</th><th>FALSE</th></tr></table>"
    )
    assert tuples(parse(html)) == [("t", "state0", "i", "sut.x0", "FALSE")]


def test_res_t2_a_three_cell_header_counts_and_has_no_states() -> None:
    html = "<table><tr><td></td><td>Variable</td><td>Beginning of Cycle 1</td></tr></table>"
    with pytest.raises(PlcverifResultError) as err:
        parse(html)
    assert str(err.value) == "PLCverif counterexample table has no states"


def test_res_t3_a_three_cell_row_is_read() -> None:
    html = table(row("INPUT BOOL", "instance.x0", "TRUE"), head=header(1))
    assert tuples(parse(html)) == [("t", "state0", "i", "sut.x0", "TRUE")]


def test_res_t4_a_repeated_header_is_skipped_whatever_its_first_cell() -> None:
    html = table(
        "<tr><td>INPUT</td><td>variable</td><td>1</td><td>2</td></tr>",
        "<tr><td>OUTPUT</td><td>VARIABLE</td><td>1</td><td>2</td></tr>",
        "<tr><td>INPUT BOOL</td><td>instance.x0</td><td>1</td><td>2</td></tr>",
        head=header(1),
    )
    assert tuples(parse(html)) == [("t", "state0", "i", "sut.x0", "1")]


def test_res_t5_cells_outside_a_row_are_ignored() -> None:
    html = (
        "<td>stray</td><table>"
        + header(1)
        + row("INPUT BOOL", "instance.a", "1", "2")
        + "<td>x</td>"
        + row("INPUT BOOL", "instance.b", "3", "4")
        + "</tr><td>INPUT BOOL</td><td>instance.c</td><td>5</td>"
        + "</table>"
    )
    assert tuples(parse(html)) == [
        ("t", "state0", "i", "sut.a", "1"),
        ("t", "state0", "i", "sut.b", "3"),
    ]


def test_res_t5_a_stray_cell_before_the_header_is_no_header() -> None:
    html = "<td></td><td>Variable</td><td>Beginning of Cycle 1</td><td>End of Cycle 1</td>"
    with pytest.raises(PlcverifResultError, match="missing its header"):
        parse(html)


def test_res_t6_default_sut_name_of_the_file_parser_is_sut() -> None:
    job = next(R1.glob("0189c018-*"))
    [report] = job.glob("*.report.html")
    rows = parse_counterexample_file(report, test_name="mutant-0189c018")
    assert [r.variable for r in rows][:4] == ["sut.x0", "sut.x1", "sut.x2", "sut.x3"]
    assert [r.as_csv_row() for r in rows] == recorded_plan_rows(job)
