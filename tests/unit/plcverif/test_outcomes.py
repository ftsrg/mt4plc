"""plcverif/outcomes.py against docs/contracts/plcverif.outcomes.md (clean-room).

The rules table of the contract is worked through rule by rule on hand-made logs; the recorded
campaign folders (R1, R2, R3 under tests/fixtures/reference) give the expected outcome, detail and
construct of real PLCverif logs through their ``summary.json``.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from mt4plc.plcverif.outcomes import OUTCOMES, RERUNNABLE, classify, read_mutant_dir, summarize

REFERENCE = Path(__file__).resolve().parents[2] / "fixtures" / "reference"


def item(**kw: Any) -> dict[str, Any]:
    return kw


CFA = "Error: Unable to generate the CFA due to errors in parsing the source file. [CFA]"
FILE_ERR = "Error: The file 'a.scl' contains the following errors:"


# ----------------------------------------------------------------------------------- constants


def test_outcome_names_and_rerunnable() -> None:
    assert OUTCOMES == (
        "equivalent",
        "counterexample",
        "parse_error",
        "nusmv_timeout",
        "empty_nusmv_output",
        "number_format",
        "source_generation_error",
        "other_error",
    )
    assert RERUNNABLE == ("nusmv_timeout", "empty_nusmv_output")
    assert set(RERUNNABLE) <= set(OUTCOMES)


# ---------------------------------------------------------------------------- rules 1 and 2


@pytest.mark.parametrize("log", [None, "", "Error: parsing the source", "Timeout. [NuSMV"])
def test_rule1_equivalent_wins_over_everything(log: str | None) -> None:
    got = classify(item(status="equivalent", rows=5, error="boom", returncode=3), log)
    assert got == ("equivalent", "", "")


def test_rule2_rows_make_a_counterexample() -> None:
    assert classify(item(status="live", rows=12), None) == ("counterexample", "", "")
    assert classify(item(rows=1, error="x", returncode=9), "Error: parsing the source") == (
        "counterexample",
        "",
        "",
    )


@pytest.mark.parametrize("rows", [0, None, [], ""])
def test_falsy_rows_are_no_counterexample(rows: Any) -> None:
    assert classify(item(status="live", rows=rows), "")[0] == "other_error"


def test_returns_a_three_tuple_of_strings() -> None:
    got = classify(item(), None)
    assert isinstance(got, tuple)
    assert len(got) == 3
    assert all(isinstance(x, str) for x in got)


# ----------------------------------------------------------------------------------- rule 3


def test_rule3_parse_error_by_parsing_the_source() -> None:
    log = "line\n" + CFA + "\nmore\n"
    got = classify(item(status="live", rows=0), log)
    assert got[0] == "parse_error"


def test_rule3_parse_error_by_control_flow_declaration() -> None:
    log = "Error: something bad [Control-flow declaration generation]\n"
    out, detail, construct = classify(item(), log)
    assert out == "parse_error"
    assert detail == "something bad [Control-flow declaration generation]"
    assert construct == ""


def test_rule3_needs_a_line_that_starts_with_error() -> None:
    log = "Warning: Error: parsing the source\nnote Error: Control-flow declaration\n"
    assert classify(item(), log)[0] == "other_error"


def test_rule3_the_word_must_be_in_an_error_line() -> None:
    log = "Info: parsing the source went on\nWarning: Control-flow declaration\n"
    assert classify(item(), log)[0] == "other_error"


def test_rule3_beats_timeout_empty_and_number_format() -> None:
    log = "\n".join(
        [
            "Timeout. [NuSMV execution]",
            "does not contain any content",
            "NumberFormatException: For input string: x",
            "Error: parsing the source",
        ]
    )
    assert classify(item(), log)[0] == "parse_error"


def test_rule3_detail_is_the_kept_error_messages_then_the_dash_lines() -> None:
    log = "\n".join(
        [
            "Program directory: x",
            "Error: The file 'a.scl' contains the following errors:",
            "- mismatched input 'ARRAY' expecting 'STRUCT' (2:2)",
            "- missing ';' at 'N' (3:4). [Control-flow declaration generation]",
            "Error: Error executing EValidator: something",
            "Error: Unable to generate the CFA due to errors in parsing the source file.",
            "Error: second kept message",
            "",
        ]
    )
    out, detail, _ = classify(item(), log)
    assert out == "parse_error"
    assert detail == " || ".join(
        [
            "The file 'a.scl' contains the following errors:",
            "second kept message",
            "mismatched input 'ARRAY' expecting 'STRUCT' (2:2)",
            "missing ';' at 'N' (3:4). [Control-flow declaration generation]",
        ]
    )


def test_rule3_detail_without_any_kept_message_or_dash_line_is_empty() -> None:
    log = "Error: Unable to generate the CFA due to errors in parsing the source file.\n"
    assert classify(item(), log) == ("parse_error", "", "")


def test_rule3_evalidator_message_is_dropped_from_the_detail_even_if_it_triggers() -> None:
    log = "Error: Error executing EValidator while parsing the source\n- dash\n"
    out, detail, _ = classify(item(), log)
    assert (out, detail) == ("parse_error", "dash")


@pytest.mark.parametrize(
    "line",
    [
        "  Error: Control-flow declaration",
        "\tError: Control-flow declaration",
        "xError: Control-flow declaration",
        "Error:Control-flow declaration",
        "error: Control-flow declaration",
    ],
)
def test_error_lines_must_start_with_exactly_error_colon_space_at_column_0(line: str) -> None:
    assert classify(item(), f"{line}\n")[0] == "other_error"


def test_error_message_is_stripped_and_extra_spaces_after_the_colon_are_fine() -> None:
    log = "Error:   Control-flow declaration x   \n"
    assert classify(item(), log) == ("parse_error", "Control-flow declaration x", "")


def test_crlf_and_lf_logs_give_the_same_result() -> None:
    lf = (
        "Error: The file 'a.scl' contains errors. Line: 2 Control-flow declaration\n"
        "- bad token (2:3)  \n"
        "Error: other message\n"
    )
    files = {"a.scl": "one\ntwo\nthree"}
    expected = classify(item(), lf, files)
    assert expected[0] == "parse_error"
    assert classify(item(), lf.replace("\n", "\r\n"), files) == expected
    assert expected[1] == (
        "The file 'a.scl' contains errors. Line: 2 Control-flow declaration"
        " || other message || bad token (2:3)"
    )


def test_rule9_messages_are_stripped_of_the_carriage_return() -> None:
    assert classify(item(), "Error: oops\r\nError: again\r\n")[1] == "oops || again"


def test_rule3_dash_lines_are_stripped_and_need_exactly_column_0() -> None:
    log = "Error: Control-flow declaration x\n  - indented\n- kept   \n"
    assert classify(item(), log)[1] == "Control-flow declaration x || kept"


def test_rule3_dash_lines_need_the_dash_at_the_line_start() -> None:
    log = "Error: Control-flow declaration x\n - indented\n-nospace\n- kept\n"
    assert classify(item(), log)[1] == "Control-flow declaration x || kept"


def test_rule3_detail_is_cut_to_600_characters() -> None:
    long = "x" * 700
    log = f"Error: {long} Control-flow declaration\n"
    detail = classify(item(), log)[1]
    assert len(detail) == 600
    assert detail == (long + " Control-flow declaration")[:600]


def test_rule3_detail_of_exactly_600_is_complete() -> None:
    msg = "Control-flow declaration" + "y" * (600 - len("Control-flow declaration"))
    assert classify(item(), f"Error: {msg}\n")[1] == msg


SCL_A = "a1\na2\na3\n"


def scl_files(**files: str) -> dict[str, str]:
    return files


def test_rule3_construct_from_the_line_marker_of_a_kept_message() -> None:
    log = "Error: Control-flow declaration problem. Line: 3\n"
    files = {
        "b.scl": "b1\nb2\n  b3 := b2 + 1;  \nb4",
        "a.scl": "a1\na2",  # too short for line 3
        "test.scl": "t1\nt2\nt3\nt4\nt5",
    }
    out, _, construct = classify(item(), log, files)
    assert out == "parse_error"
    assert construct == "b.scl:3: b3 := b2 + 1;"


def test_rule3_construct_takes_files_in_filename_order_first_long_enough() -> None:
    log = "Error: Control-flow declaration. Line: 2\n"
    files = {"z.scl": "z1\nz2\n", "m.scl": "m1\nm2", "a.scl": "only one line"}
    assert classify(item(), log, files)[2] == "m.scl:2: m2"


def test_rule3_construct_file_with_exactly_n_lines_qualifies() -> None:
    log = "Error: Control-flow declaration. Line: 3\n"
    assert classify(item(), log, {"a.scl": "1\n2\n3"})[2] == "a.scl:3: 3"


def test_rule3_construct_skips_test_scl_by_basename() -> None:
    log = "Error: Control-flow declaration. Line: 1\n"
    assert classify(item(), log, {"test.scl": "harness"})[2] == ""
    assert classify(item(), log, {"test.scl": "harness", "x.scl": "mine"})[2] == "x.scl:1: mine"
    # only the basename test.scl is left out
    assert classify(item(), log, {"mytest.scl": "mine"})[2] == "mytest.scl:1: mine"
    assert classify(item(), log, {"a.scl": "1", "test.scl.bak": "2"})[2] == "a.scl:1: 1"


def test_rule3_construct_line_text_is_cut_to_160_characters() -> None:
    log = "Error: Control-flow declaration. Line: 1\n"
    text = "  " + "q" * 300 + "  "
    construct = classify(item(), log, {"a.scl": text})[2]
    assert construct == "a.scl:1: " + "q" * 160


def test_rule3_construct_line_number_from_the_dash_lines_when_no_line_marker() -> None:
    log = "Error: Control-flow declaration x\n- mismatched input ',' (2:7)\n- missing ';' (3:1)\n"
    assert classify(item(), log, {"f.scl": "one\n two \nthree"})[2] == "f.scl:2: two"


def test_rule3_line_marker_wins_over_dash_line_positions() -> None:
    log = "Error: Control-flow declaration. Line: 1\n- bad (3:1)\n"
    assert classify(item(), log, {"f.scl": "one\ntwo\nthree"})[2] == "f.scl:1: one"


def test_rule3_first_line_marker_is_used() -> None:
    log = "Error: Control-flow declaration. Line: 2\nError: Control-flow declaration. Line: 3\n"
    assert classify(item(), log, {"f.scl": "one\ntwo\nthree"})[2] == "f.scl:2: two"


def test_rule3_line_marker_of_a_dropped_message_is_ignored() -> None:
    log = (
        "Error: Error executing EValidator while parsing the source. Line: 1\n"
        "Error: Unable to generate the CFA due to errors in parsing the source file. Line: 1\n"
        "- bad token (3:2)\n"
    )
    assert classify(item(), log, {"f.scl": "one\ntwo\nthree"})[2] == "f.scl:3: three"


def test_rule3_lines_are_counted_with_splitlines() -> None:
    log = "Error: Control-flow declaration. Line: 3\n"
    assert classify(item(), log, {"f.scl": "l1\nl2\n"})[2] == ""  # 2 lines, not 3
    assert classify(item(), log, {"f.scl": "l1\nl2\nl3\n"})[2] == "f.scl:3: l3"
    two = "Error: Control-flow declaration. Line: 2\n"
    assert classify(item(), two, {"f.scl": "l1\nl2\n"})[2] == "f.scl:2: l2"
    assert classify(item(), two, {"f.scl": "a\r\n  b  \r\n"})[2] == "f.scl:2: b"


def test_rule3_construct_of_an_empty_line_ends_in_a_space() -> None:
    log = "Error: Control-flow declaration. Line: 2\n"
    assert classify(item(), log, {"FT_AVG.scl": "a\n\nc"})[2] == "FT_AVG.scl:2: "


def test_rule3_construct_empty_without_line_number_or_files_or_enough_lines() -> None:
    no_number = "Error: Control-flow declaration x\n"
    assert classify(item(), no_number, {"f.scl": "one\ntwo"})[2] == ""
    numbered = "Error: Control-flow declaration. Line: 9\n"
    assert classify(item(), numbered, {"f.scl": "one\ntwo"})[2] == ""
    assert classify(item(), numbered, {})[2] == ""
    assert classify(item(), numbered)[2] == ""
    assert classify(item(), numbered, None)[2] == ""


def test_rule3_scl_files_can_be_an_iterable_of_pairs() -> None:
    log = "Error: Control-flow declaration. Line: 2\n"
    pairs = iter([("b.scl", "b1\nb2"), ("a.scl", "a1")])
    assert classify(item(), log, pairs)[2] == "b.scl:2: b2"
    assert classify(item(), log, [("b.scl", "b1\nb2")])[2] == "b.scl:2: b2"


def test_construct_is_empty_for_other_outcomes() -> None:
    files = {"a.scl": "x\ny\nz"}
    assert classify(item(), "Timeout. [NuSMV execution]\nLine: 2", files)[2] == ""
    assert classify(item(), "x\nLine: 2", files)[2] == ""


# ----------------------------------------------------------------------------------- rule 4


@pytest.mark.parametrize(
    "log",
    [
        "Warning: The NuSMV backend execution has not been successful: Timeout. [NuSMV execution]",
        "Timeout. [NuSMV",
    ],
)
def test_rule4_nusmv_timeout_in_the_log(log: str) -> None:
    assert classify(item(), log) == ("nusmv_timeout", "", "")


def test_rule4_job_timeout_in_the_log() -> None:
    assert classify(item(), "PLCverif job timed out after 300 seconds") == ("nusmv_timeout", "", "")
    assert classify(item(), "Timed out. PLCverif job timed out after 5 seconds.\n")[0] == (
        "nusmv_timeout"
    )


def test_rule4_job_timeout_in_the_error_without_a_log() -> None:
    err = "PLCverif job timed out after 120 seconds"
    assert classify(item(error=err, returncode=None), None) == ("nusmv_timeout", "", "")


def test_rule4_job_timeout_in_the_error_with_a_log() -> None:
    err = "traceback ...\nPlcverifCliError: PLCverif job timed out after 7 seconds"
    assert classify(item(error=err), "no match here")[0] == "nusmv_timeout"


def test_rule4_needs_a_number_of_seconds() -> None:
    assert classify(item(), "PLCverif job timed out after")[0] == "other_error"
    assert classify(item(), "PLCverif job timed out after soon seconds")[0] == "other_error"
    assert classify(item(error="PLCverif job timed out after x seconds"), "log")[0] == "other_error"


def test_rule4_beats_empty_number_format_and_source_generation() -> None:
    log = "Timeout. [NuSMV execution]\ndoes not contain any content\nNumberFormatException: x\n"
    assert classify(item(returncode=1, error="e"), log)[0] == "nusmv_timeout"
    assert classify(item(returncode=1, error="PLCverif job timed out after 3 seconds"), None)[
        0
    ] == ("nusmv_timeout")


# ----------------------------------------------------------------------------------- rule 5


def test_rule5_empty_nusmv_output() -> None:
    log = "Error: The file 'x.smv.cex' does not contain any content.\n"
    assert classify(item(), log) == ("empty_nusmv_output", "", "")
    assert classify(item(), "...does not contain any content...")[0] == "empty_nusmv_output"


def test_rule5_beats_number_format() -> None:
    log = "NumberFormatException: x\ndoes not contain any content\n"
    assert classify(item(), log)[0] == "empty_nusmv_output"


# ----------------------------------------------------------------------------------- rule 6


def test_rule6_number_format_detail_starts_at_the_exception_name() -> None:
    log = 'Caused by: java.lang.NumberFormatException: For input string: "1e"\n  at Foo\n'
    assert classify(item(), log) == (
        "number_format",
        'NumberFormatException: For input string: "1e"',
        "",
    )


def test_rule6_the_last_occurrence_is_used() -> None:
    log = "NumberFormatException: first\nsomething\nNumberFormatException: second\ntail\n"
    assert classify(item(), log)[1] == "NumberFormatException: second"


def test_rule6_two_on_one_line_form_one_match_from_the_first() -> None:
    log = "NumberFormatException: a NumberFormatException: b\n"
    assert classify(item(), log)[1] == "NumberFormatException: a NumberFormatException: b"


def test_rule6_last_line_wins_even_when_it_has_two() -> None:
    log = "NumberFormatException: one\nx NumberFormatException: y NumberFormatException: z\nend\n"
    assert classify(item(), log)[1] == "NumberFormatException: y NumberFormatException: z"


def test_rule6_detail_is_cut_to_200_characters() -> None:
    log = "NumberFormatException: " + "9" * 400 + "\nnext line\n"
    detail = classify(item(), log)[1]
    assert len(detail) == 200
    assert detail == ("NumberFormatException: " + "9" * 400)[:200]


def test_rule6_detail_stops_at_the_end_of_the_line() -> None:
    log = "NumberFormatException\nnext\n"
    assert classify(item(), log)[1] == "NumberFormatException"
    assert classify(item(), "NumberFormatException: x")[1] == "NumberFormatException: x"


def test_rule6_beats_source_generation_and_other_error() -> None:
    log = "NumberFormatException: x"
    assert classify(item(returncode=2, error="e"), log)[0] == "number_format"


# ------------------------------------------------------------------------------------ rule 7


def test_rule7_source_generation_error_from_the_error_text() -> None:
    assert classify(item(error="Codesys4MutationError: boom", returncode=0), None) == (
        "source_generation_error",
        "Codesys4MutationError: boom",
        "",
    )


def test_rule7_detail_is_the_last_300_characters_of_the_error() -> None:
    error = "".join(chr(ord("a") + i % 26) for i in range(500))
    out, detail, construct = classify(item(error=error), None)
    assert out == "source_generation_error"
    assert detail == error[-300:]
    assert len(detail) == 300
    assert construct == ""


def test_rule7_uses_str_of_a_non_string_error() -> None:
    assert classify(item(error=ValueError("boom")), None)[1] == "boom"
    assert classify(item(error=12345), None) == ("source_generation_error", "12345", "")


def test_rule7_error_of_exactly_300_characters_is_complete() -> None:
    error = "e" * 300
    assert classify(item(error=error), None)[1] == error


def test_rule7_nonzero_return_code_without_error() -> None:
    assert classify(item(returncode=2), None) == ("source_generation_error", "exit code 2", "")
    assert classify(item(returncode=-1, error=""), None)[1:] == ("exit code -1", "")
    assert classify(item(returncode=3, error=None), None)[1] == "exit code 3"


def test_rule7_error_text_is_preferred_over_the_exit_code() -> None:
    assert classify(item(returncode=2, error="why"), None)[1] == "why"


@pytest.mark.parametrize("rc", [0, None])
def test_rule7_zero_or_missing_return_code_needs_an_error(rc: int | None) -> None:
    assert classify(item(returncode=rc, error=""), None)[0] == "other_error"
    assert classify(item(returncode=rc, error="x"), None)[0] == "source_generation_error"


def test_rule7_only_applies_without_a_log() -> None:
    assert classify(item(returncode=2, error="x"), "")[0] == "other_error"


# ------------------------------------------------------------------------------------ rule 8


@pytest.mark.parametrize(
    "it",
    [
        item(),
        item(status="live", rows=0, error=None, returncode=None),
        item(returncode=0, error=""),
    ],
)
def test_rule8_no_log_and_nothing_recorded(it: dict[str, Any]) -> None:
    assert classify(it, None) == (
        "other_error",
        "no PLCverif CLI log and no error recorded",
        "",
    )


# ------------------------------------------------------------------------------------ rule 9


def test_rule9_detail_is_the_error_messages_joined() -> None:
    log = "Error: first problem\nstuff\nError: second problem\n"
    assert classify(item(error="ignored"), log) == (
        "other_error",
        "first problem || second problem",
        "",
    )


def test_rule9_messages_include_the_ones_rule_3_would_drop() -> None:
    log = "Error: Error executing EValidator: x\nError: Unable to generate the CFA: y\n"
    out, detail, _ = classify(item(), log)
    assert out == "other_error"
    assert "EValidator" in detail
    assert " || " in detail


def test_rule9_detail_is_the_last_300_characters() -> None:
    long = "".join(chr(ord("a") + i % 26) for i in range(400))
    log = f"Error: {long}\n"
    assert classify(item(), log)[1] == long[-300:]


def test_rule9_without_error_lines_the_last_300_characters_of_the_error() -> None:
    error = "".join(chr(ord("a") + i % 26) for i in range(450))
    assert classify(item(error=error), "no error lines")[1] == error[-300:]


def test_rule9_missing_error_gives_the_text_none() -> None:
    assert classify(item(), "nothing here") == ("other_error", "None", "")
    assert classify(item(error=None, returncode=3), "nothing here")[1] == "None"


def test_rule9_without_error_lines_the_error_is_used() -> None:
    assert classify(item(error="plain failure"), "no error lines here") == (
        "other_error",
        "plain failure",
        "",
    )
    assert classify(item(error=ValueError("boom")), "x")[1] == "boom"


def test_rule9_nonzero_return_code_with_a_log_is_not_a_source_generation_error() -> None:
    assert classify(item(returncode=1, error="x"), "nothing special")[0] == "other_error"


def test_rule9_empty_log_string_is_a_log() -> None:
    assert classify(item(returncode=4), "")[0] == "other_error"


def test_rule9_is_the_fallback_for_a_clean_log() -> None:
    log = "PLCverif by CERN\nArguments: -job=verif\nProgram directory: x\n"
    out, _, construct = classify(item(status="live", rows=0, error=None), log)
    assert (out, construct) == ("other_error", "")


# --------------------------------------------------------------------------------- read_mutant_dir


def test_read_mutant_dir(tmp_path: Path) -> None:
    (tmp_path / "mutant-ab.cli.log").write_bytes(b"Exit code: 0 \xc3\xa9 \xff ok")
    (tmp_path / "A.scl").write_text("FB A\n", encoding="utf-8")
    (tmp_path / "test.scl").write_text("harness\n", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")
    (tmp_path / "A.scl.bak").write_text("x", encoding="utf-8")
    deps = tmp_path / "dependencies"
    deps.mkdir()
    (deps / "dep.scl").write_text("dep", encoding="utf-8")
    (deps / "other.cli.log").write_text("not this one", encoding="utf-8")

    log, scl = read_mutant_dir(str(tmp_path))
    assert log == "Exit code: 0 é � ok"
    assert scl == {"A.scl": "FB A\n", "test.scl": "harness\n"}


def test_read_mutant_dir_without_log_or_sources(tmp_path: Path) -> None:
    (tmp_path / "adapter_stdout.txt").write_text("trace", encoding="utf-8")
    assert read_mutant_dir(str(tmp_path)) == (None, {})


def test_read_mutant_dir_reads_utf8_whatever_the_locale(
    tmp_path: Path, windows_text_defaults: None
) -> None:
    (tmp_path / "m.cli.log").write_bytes("café ✓".encode())
    (tmp_path / "m.scl").write_bytes("(* ä *)".encode())
    log, scl = read_mutant_dir(str(tmp_path))
    assert log == "café ✓"
    assert scl == {"m.scl": "(* ä *)"}


def test_read_mutant_dir_empty_log_is_a_log(tmp_path: Path) -> None:
    (tmp_path / "x.cli.log").write_bytes(b"")
    assert read_mutant_dir(str(tmp_path)) == ("", {})


def test_read_mutant_dir_with_several_logs_returns_one_of_them(tmp_path: Path) -> None:
    (tmp_path / "a.cli.log").write_text("A", encoding="utf-8")
    (tmp_path / "b.cli.log").write_text("B", encoding="utf-8")
    assert read_mutant_dir(str(tmp_path))[0] in {"A", "B"}


# ------------------------------------------------------------------------------------ summarize


def test_summarize_empty_has_every_outcome_at_zero() -> None:
    assert summarize([]) == {**dict.fromkeys(OUTCOMES, 0), "inconclusive": 0}


def test_summarize_counts_outcomes_and_inconclusive() -> None:
    items: list[dict[str, Any]] = [
        {"outcome": "equivalent", "status": "equivalent", "rows": 0},
        {"outcome": "equivalent", "status": "equivalent", "rows": 3},
        {"outcome": "counterexample", "status": "live", "rows": 12},
        {"outcome": "counterexample", "status": "live", "rows": 2},
        {"outcome": "parse_error", "status": "live", "rows": 0},
        {"outcome": "nusmv_timeout", "status": "live", "rows": None},
        {"outcome": "other_error"},
        {"outcome": "source_generation_error", "status": "live"},
    ]
    assert summarize(items) == {
        "equivalent": 2,
        "counterexample": 2,
        "parse_error": 1,
        "nusmv_timeout": 1,
        "empty_nusmv_output": 0,
        "number_format": 0,
        "source_generation_error": 1,
        "other_error": 1,
        "inconclusive": 4,
    }


@pytest.mark.parametrize("missing", [{}, {"outcome": ""}, {"outcome": None}, {"status": "live"}])
def test_summarize_missing_or_empty_outcome_is_other_error(missing: dict[str, Any]) -> None:
    got = summarize([missing])
    assert got["other_error"] == 1
    assert sum(got[k] for k in OUTCOMES) == 1


def test_summarize_unknown_outcome_adds_a_key() -> None:
    got = summarize([{"outcome": "weird"}, {"outcome": "weird"}, {"outcome": "equivalent"}])
    assert got["weird"] == 2
    assert got["equivalent"] == 1
    assert set(got) == {*OUTCOMES, "weird", "inconclusive"}


def test_summarize_accepts_a_generator() -> None:
    assert (
        summarize({"outcome": "equivalent", "status": "equivalent"} for _ in range(3))["equivalent"]
        == 3
    )


def test_summarize_inconclusive_is_independent_of_the_outcome_name() -> None:
    items = [
        {"outcome": "counterexample", "status": "live", "rows": 0},  # falsy rows
        {"outcome": "equivalent", "status": "live", "rows": 0},  # status not equivalent
        {"outcome": "counterexample", "status": "equivalent", "rows": 0},  # equivalent status
        {"outcome": "x", "status": "live", "rows": 7},  # has rows
    ]
    assert summarize(items)["inconclusive"] == 2


_outcome = st.sampled_from([*OUTCOMES, "weird", "", None])
_item = st.fixed_dictionaries(
    {},
    optional={
        "outcome": _outcome,
        "status": st.sampled_from(["live", "equivalent", "killed"]),
        "rows": st.one_of(st.none(), st.integers(0, 20)),
    },
)


@given(st.lists(_item, max_size=30))
def test_summarize_invariants(items: list[dict[str, Any]]) -> None:
    got = summarize(items)
    assert all(got[o] >= 0 for o in OUTCOMES)
    assert sum(v for k, v in got.items() if k != "inconclusive") == len(items)
    assert got["inconclusive"] == sum(
        1 for i in items if i.get("status") != "equivalent" and not i.get("rows")
    )
    for name in {*OUTCOMES, "weird"}:
        assert got.get(name, 0) == sum(
            1 for i in items if (i.get("outcome") or "other_error") == name
        )


# ------------------------------------------------------------------------- recorded fixtures


def recorded() -> list[tuple[str, dict[str, Any], Path]]:
    out: list[tuple[str, dict[str, Any], Path]] = []
    for fixture in ("R1_g4ltl_ex4", "R2_gen_bit", "R3_ft_avg"):
        base = REFERENCE / fixture / "plcverif"
        for it in json.loads((base / "summary.json").read_text(encoding="utf-8")):
            out.append((fixture, it, base / it["id"]))
    return out


RECORDED = recorded()


def test_recorded_counts_per_fixture_and_outcome() -> None:
    counts: dict[str, dict[str, int]] = {}
    for fixture, it, _ in RECORDED:
        counts.setdefault(fixture, {}).setdefault(it["outcome"], 0)
        counts[fixture][it["outcome"]] += 1
    assert counts == {
        "R1_g4ltl_ex4": {"equivalent": 16, "counterexample": 39},
        "R2_gen_bit": {"nusmv_timeout": 1},
        "R3_ft_avg": {"parse_error": 3, "source_generation_error": 10},
    }


@pytest.mark.parametrize(
    ("fixture", "it", "folder"),
    [r for r in RECORDED if r[1]["outcome"] in {"equivalent", "counterexample", "nusmv_timeout"}],
    ids=lambda v: v["id"][:8] if isinstance(v, dict) else None,
)
def test_recorded_folders_classify_as_recorded(
    fixture: str, it: dict[str, Any], folder: Path
) -> None:
    log, scl = read_mutant_dir(str(folder))
    assert log is not None
    assert classify(it, log, scl) == (it["outcome"], it["detail"], it["construct"])


def test_recorded_r1_without_the_summary_status_is_still_a_counterexample_by_rows() -> None:
    cx = next(it for f, it, _ in RECORDED if it["outcome"] == "counterexample")
    assert classify({"rows": cx["rows"]}, "irrelevant log")[0] == "counterexample"


def test_recorded_r2_nusmv_timeout_is_found_in_the_log() -> None:
    [(_, _, folder)] = [r for r in RECORDED if r[0] == "R2_gen_bit"]
    log, _ = read_mutant_dir(str(folder))
    assert log is not None
    assert "Timeout during the execution of verification backend. (60 sec)" in log
    assert classify({"rows": 0, "status": "live"}, log) == ("nusmv_timeout", "", "")


PARSE_ERRORS = [r for r in RECORDED if r[1]["outcome"] == "parse_error"]


@pytest.mark.parametrize(
    ("fixture", "it", "folder"),
    PARSE_ERRORS,
    ids=lambda v: v["id"][:8] if isinstance(v, dict) else None,
)
def test_recorded_r3_parse_errors_have_the_recorded_outcome(
    fixture: str, it: dict[str, Any], folder: Path
) -> None:
    """Only ``outcome`` is comparable: detail and construct come from an older classifier."""
    log, scl = read_mutant_dir(str(folder))
    assert log is not None
    assert "dependencies" not in scl
    assert classify(it, log, scl)[0] == it["outcome"] == "parse_error"


@pytest.mark.parametrize(
    ("fixture", "it", "folder"),
    PARSE_ERRORS,
    ids=lambda v: v["id"][:8] if isinstance(v, dict) else None,
)
def test_recorded_r3_parse_errors_follow_the_rule_3_text(
    fixture: str, it: dict[str, Any], folder: Path
) -> None:
    """Detail and construct worked out by hand from the rule 3 text and the recorded log."""
    log, scl = read_mutant_dir(str(folder))
    assert log is not None
    lines = log.splitlines()
    kept = [
        ln.removeprefix("Error: ").strip()
        for ln in lines
        if ln.startswith("Error: ")
        and "Error executing EValidator" not in ln
        and "Unable to generate the CFA" not in ln
    ]
    dashes = [ln.removeprefix("- ") for ln in lines if ln.startswith("- ")]
    assert len(kept) == 1
    expected_detail = " || ".join([*kept, *dashes])[:600]
    first_position = re.search(r"\((\d+):\d+\)", dashes[0])
    assert first_position is not None
    n = int(first_position.group(1))
    name = next(k for k in sorted(scl) if k != "test.scl" and len(scl[k].splitlines()) >= n)
    expected_construct = f"{name}:{n}: {scl[name].splitlines()[n - 1].strip()[:160]}"
    got = classify(it, log, scl)
    assert got == ("parse_error", expected_detail, expected_construct)
    if it["id"].startswith("5d4dbbcd"):
        # the contract: (2:2) and line 2 of FT_AVG.scl, the first file by name
        assert n == 2
        assert name == "FT_AVG.scl"
        assert got[2].startswith("FT_AVG.scl:2:")
        assert got[1].endswith(
            "mismatched input 'ARRAY' expecting 'STRUCT' (2:2)."
            " [Control-flow declaration generation]"
        )


@pytest.mark.parametrize(
    ("fixture", "it", "folder"),
    [r for r in RECORDED if r[1]["outcome"] == "source_generation_error"],
    ids=lambda v: v["id"][:8] if isinstance(v, dict) else None,
)
def test_recorded_r3_source_generation_errors(
    fixture: str, it: dict[str, Any], folder: Path
) -> None:
    log, scl = read_mutant_dir(str(folder))
    assert (log, scl) == (None, {})
    assert (folder / "adapter_stdout.txt").is_file()
    got = classify(it, log, scl)
    assert got == ("source_generation_error", it["error"][-300:], "")
    assert got[1] == it["detail"]
    assert it["error"].endswith(got[1])


def test_recorded_summary_of_all_fixtures() -> None:
    got = summarize([it for _, it, _ in RECORDED])
    assert got["equivalent"] == 16
    assert got["counterexample"] == 39
    assert got["nusmv_timeout"] == 1
    assert got["parse_error"] == 3
    assert got["source_generation_error"] == 10
    assert got["other_error"] == 0
    assert got["inconclusive"] == 1 + 3 + 10


# ---------------------------------------------------------- clauses from the mutation triage


def test_out_t1_kept_messages_are_joined_by_a_space_before_line_is_searched() -> None:
    """Quirk (kept, copy-first): the number is not part of the first message."""
    log = "Error: parsing the source failed, Line:\nError: 2 more\n"
    assert classify(item(), log, {"a.scl": "l1\nl2\n"}) == (
        "parse_error",
        "parsing the source failed, Line: || 2 more",
        "a.scl:2: l2",
    )


def test_out_t1_a_line_marker_split_over_a_dropped_message_is_not_joined() -> None:
    log = (
        "Error: parsing the source failed, Line:\n"
        "Error: Error executing EValidator 2\n"
        "Error: 2 more\n"
    )
    # the dropped message is not among the kept ones, so the joined text is "... Line: 2 more"
    assert classify(item(), log, {"a.scl": "l1\nl2\n"})[2] == "a.scl:2: l2"


def test_out_t2_log_and_error_are_joined_by_a_space_for_the_timeout_rule() -> None:
    """Quirk (kept, copy-first): the message can be split between the log and the error."""
    got = classify({"error": "60 seconds"}, "x PLCverif job timed out after")
    assert got == ("nusmv_timeout", "", "")


def test_out_t2_the_joined_text_still_needs_a_number() -> None:
    assert classify({"error": "seconds"}, "x PLCverif job timed out after")[0] == "other_error"
    assert classify({"error": "5 seconds"}, "x PLCverif job timed out after")[0] == "nusmv_timeout"


def test_out_t2_a_split_message_needs_the_error_to_start_with_the_number() -> None:
    got = classify({"error": "x seconds"}, "PLCverif job timed out after")
    assert got[0] == "other_error"


class _Cp1252Open:
    """Replaces the module's ``open``: text files without an explicit encoding get cp1252."""

    def __init__(self) -> None:
        self.calls: list[tuple[Any, ...]] = []

    def __call__(self, file: Any, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        import builtins

        self.calls.append((file, mode, kwargs.get("encoding"), kwargs.get("errors")))
        if "b" not in mode and kwargs.get("encoding") is None:
            kwargs["encoding"] = "cp1252"
        return builtins.open(file, mode, *args, **kwargs)


def test_out_t3_log_and_scl_are_read_as_utf8_whatever_the_default_encoding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "m.cli.log").write_bytes("log é".encode())
    (tmp_path / "a.scl").write_bytes("scl é".encode())
    import mt4plc.plcverif.outcomes as module

    opener = _Cp1252Open()
    monkeypatch.setattr(module, "open", opener, raising=False)
    log, scl = read_mutant_dir(str(tmp_path))
    assert log == "log é"
    assert scl == {"a.scl": "scl é"}
    assert len(opener.calls) == 2  # the module used its (replaced) built-in open


def test_out_t3_invalid_bytes_become_the_replacement_character(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "m.cli.log").write_bytes(b"log \xff end")
    (tmp_path / "a.scl").write_bytes(b"x\xff y")
    import mt4plc.plcverif.outcomes as module

    monkeypatch.setattr(module, "open", _Cp1252Open(), raising=False)
    log, scl = read_mutant_dir(str(tmp_path))
    assert log == "log � end"
    assert scl == {"a.scl": "x� y"}
