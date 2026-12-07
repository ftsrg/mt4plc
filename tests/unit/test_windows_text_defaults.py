"""The ``windows_text_defaults`` fixture (tests/conftest.py) really changes pathlib's defaults."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path


def test_defaults_are_the_ansi_code_page_and_crlf(
    tmp_path: Path, windows_text_defaults: None
) -> None:
    path = tmp_path / "f.txt"
    path.write_text("ä\n")
    assert path.read_bytes() == b"\xe4\r\n"  # cp1252 "ä", CRLF
    assert path.read_text() == "ä\n"  # reading translates CRLF back


def test_explicit_arguments_win(tmp_path: Path, windows_text_defaults: None) -> None:
    path = tmp_path / "f.txt"
    path.write_text("ä\n", encoding="utf-8", newline="\n")
    assert path.read_bytes() == b"\xc3\xa4\n"
    assert path.read_text(encoding="utf-8") == "ä\n"
    path.write_bytes(b"a\n")
    assert path.read_bytes() == b"a\n"
