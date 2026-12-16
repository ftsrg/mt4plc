"""tools/check_pragmas.py: pragmas need a reason on the same line (plan §6.2)."""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.check_pragmas import Finding, check_source, has_reason, main

# The pragma text is assembled so this file does not contain bare pragmas itself.
COVER = "# pragma" + ": no cover"
MUTATE = "# pragma" + ": no mutate"


@pytest.mark.parametrize(
    ("line", "ok"),
    [
        (f"x = 1  {COVER}", False),
        (f"x = 1  {COVER} -", False),
        (f"x = 1  {COVER} - windows", False),  # one word is not a reason
        (f"x = 1  {COVER} - only on Windows", True),
        (f"x = 1  {COVER}: only on Windows", True),
        (f"x = 1  {MUTATE}", False),
        (f"x = 1  {MUTATE} (equivalent: see exclusions #3)", True),
        (f"x = 1  {MUTATE} 12 34", False),  # numbers are not words
        ("x = 1  # PRAGMA: NO COVER", False),
        ("x = 1  # pragma: no  mutate", False),
        ("x = 1  # pragma: no branch", True),  # not one of the two checked pragmas
        ("x = 1  # an ordinary comment", True),
    ],
)
def test_lines(line: str, ok: bool) -> None:
    assert (check_source(line + "\n", "f.py") == []) is ok


#  Spellings the tools accept, so the check must see them too (review finding 10):
#  * coverage.py's default exclusion is the regex
#    #\s*(pragma|PRAGMA)[:\s]?\s*(no|NO)\s*(cover|COVER)
#    (coverage.config.DEFAULT_EXCLUDE, coverage 7.18): the colon is optional, and so is the space
#    between "no" and "cover";
#  * mutmut 3 (mutation/pragma_handling.py) takes a comment that contains "# pragma:" and
#    "no mutate" anywhere, so "no mutate" need not follow the colon directly.
P = "# pragma"
TOOL_SPELLINGS = [
    f"x = 1  {P} no cover",
    f"x = 1  {P}:nocover",
    f"x = 1  {P}nocover",
    f"x = 1  #{P[2:]}: no cover",
    f"x = 1  {P}: NO COVER",
    f"x = 1  {P}: no branch, no mutate",
    f"x = 1  {P}: no cover, no mutate - one",
]


@pytest.mark.parametrize("line", TOOL_SPELLINGS)
def test_every_spelling_the_tools_accept_needs_a_reason(line: str) -> None:
    assert check_source(line + "\n", "f.py") != []
    assert check_source(line + " - reached only on Windows\n", "f.py") == []


def test_both_pragmas_on_one_line_are_both_reported() -> None:
    line = f"x = 1  {P}: no cover, no mutate\n"
    assert check_source(line, "f.py") == [Finding("f.py", 1, "cover"), Finding("f.py", 1, "mutate")]


def test_findings_name_the_file_line_and_kind() -> None:
    text = f"a = 1\nb = 2  {MUTATE}\nc = 3  {COVER} - two words\n"
    assert check_source(text, "src/x.py") == [Finding("src/x.py", 2, "mutate")]
    assert str(Finding("src/x.py", 2, "mutate")) == (
        "src/x.py:2: '# pragma: no mutate' needs a reason on the same line"
    )


def test_pragmas_inside_strings_are_ignored() -> None:
    text = f's = "{COVER}"\n'
    assert check_source(text, "f.py") == []


def test_invalid_python_is_checked_line_by_line() -> None:
    text = f'x = """unterminated\ny = 1  {COVER}\n'
    assert check_source(text, "f.py") == [Finding("f.py", 2, "cover")]


def test_has_reason() -> None:
    assert has_reason(" - two words")
    assert not has_reason(" ()")
    assert not has_reason("")


def test_main(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    good = tmp_path / "pkg" / "good.py"
    good.parent.mkdir()
    good.write_text(f"x = 1  {COVER} - reached only on Windows\n", encoding="utf-8")
    skipped = tmp_path / "pkg" / "generated" / "parser.py"
    skipped.parent.mkdir()
    skipped.write_text(f"x = 1  {COVER}\n", encoding="utf-8")
    (tmp_path / "pkg" / "notes.txt").write_text(f"{COVER}\n", encoding="utf-8")
    assert main([str(tmp_path / "pkg")]) == 0
    bad = tmp_path / "pkg" / "bad.py"
    bad.write_text(f"x = 1  {MUTATE}\n", encoding="utf-8")
    assert main([str(tmp_path / "pkg")]) == 1
    out = capsys.readouterr().out
    assert "bad.py:1: '# pragma: no mutate' needs a reason" in out
    assert out.endswith("1 pragma(s) without a reason (plan §6.2)\n")
    assert main([str(good)]) == 0


def test_the_repository_is_clean() -> None:
    repo = Path(__file__).resolve().parents[2]
    assert main([str(repo / name) for name in ("src", "tests", "tools")]) == 0
