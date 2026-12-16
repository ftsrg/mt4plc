"""textfile.py: the encoding and the long-path form."""

from __future__ import annotations

from pathlib import Path

import pytest

from mt4plc import textfile
from mt4plc.textfile import ENCODING, ENCODING_SIG, extended_path, long_path

PREFIX = "\\\\?\\"


def test_the_encoding_is_utf8() -> None:
    assert ENCODING == "utf-8"


def test_the_encoding_for_files_with_a_byte_order_mark_is_utf8_sig() -> None:
    assert ENCODING_SIG == "utf-8-sig"


@pytest.mark.parametrize(
    ("absolute", "windows", "expected"),
    [
        (r"C:\p\a", True, PREFIX + r"C:\p\a"),
        (PREFIX + r"C:\p\a", True, PREFIX + r"C:\p\a"),  # not twice
        (r"\\server\share\p", True, PREFIX + r"UNC\server\share\p"),
        (PREFIX + r"UNC\server\share\p", True, PREFIX + r"UNC\server\share\p"),
        (r"\\server\share\p", False, r"\\server\share\p"),
        (r"C:\p\a", False, r"C:\p\a"),
        ("/home/a", False, "/home/a"),
    ],
)
def test_the_extended_length_prefix_is_added_once_on_windows(
    absolute: str, windows: bool, expected: str
) -> None:
    assert extended_path(absolute, windows=windows) == expected


def test_a_long_path_is_absolute_and_prefixed_only_on_windows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(textfile, "WINDOWS", True)
    assert str(long_path(tmp_path)) == PREFIX + str(tmp_path.resolve())
    monkeypatch.setattr(textfile, "WINDOWS", False)
    assert str(long_path(tmp_path)) == str(tmp_path.resolve())


def test_a_relative_path_becomes_absolute(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(textfile, "WINDOWS", False)
    monkeypatch.chdir(tmp_path)
    assert long_path(Path("sub") / "x.txt") == tmp_path.resolve() / "sub" / "x.txt"


def test_a_file_below_260_characters_and_beyond_can_be_written(tmp_path: Path) -> None:
    deep = tmp_path.joinpath(*["d" * 40] * 8)  # well over 260 characters
    assert len(str(deep)) > 260
    target = long_path(deep) / "x.txt"
    target.parent.mkdir(parents=True)
    target.write_text("ok", encoding=ENCODING)
    assert target.read_text(encoding=ENCODING) == "ok"
