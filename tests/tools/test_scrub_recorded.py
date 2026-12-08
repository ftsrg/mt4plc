"""tools/scrub_recorded.py: personal profile paths out of recorded outputs, line lengths kept."""

from __future__ import annotations

from pathlib import Path

from tools.scrub_recorded import FIXTURES, main, scrub


def test_scrub_replaces_the_user_name_with_as_many_x() -> None:
    text = "C:\\Users\\jdoe\\c4-ws\\a.log and /Users/Ann/x and C:\\users\\bob\\y\n"
    assert scrub(text) == "C:\\Users\\xxxx\\c4-ws\\a.log and /Users/xxx/x and C:\\users\\xxx\\y\n"


def test_scrub_finds_a_name_split_by_a_wrap_and_keeps_every_line_length() -> None:
    text = "path C:\\Users\\jd\noe\\c4-ws\\x (1, 0, length: 2)\r\nnext\n"
    scrubbed = scrub(text)
    assert scrubbed == "path C:\\Users\\xx\nxx\\c4-ws\\x (1, 0, length: 2)\r\nnext\n"
    assert [len(line) for line in scrubbed.split("\n")] == [len(x) for x in text.split("\n")]


def test_scrub_leaves_other_text_alone() -> None:
    text = "C:\\Program Files\\CODESYS-4\\c4-cli.exe\nBuild complete -- 0 errors\n"
    assert scrub(text) == text


def test_main_copies_into_the_fixtures_only(tmp_path: Path) -> None:
    source = tmp_path / "in.log"
    source.write_bytes(b"C:\\Users\\jdoe\\x\r\n\xff\n")
    assert main([str(source), str(tmp_path / "out.log")]) == 2
    assert main([str(source)]) == 2
    destination = FIXTURES / "scrub_selftest" / "out.log"
    try:
        assert main([str(source), str(destination)]) == 0
        assert destination.read_bytes() == b"C:\\Users\\xxxx\\x\r\n\\xff\n"
    finally:
        destination.unlink(missing_ok=True)
        destination.parent.rmdir()
