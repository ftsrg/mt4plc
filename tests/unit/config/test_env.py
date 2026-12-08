"""config/env.py: settings from the environment and .env files (plan §3.1 lookup order).

Expected values follow the module docstring's rules, worked out by hand for each input.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from mt4plc.config.env import ENV_FILE, NUSMV, PLCVERIF, env_files, lookup, parse_dotenv, repo_root

if TYPE_CHECKING:
    from pathlib import Path


def test_the_tool_keys_are_the_ones_in_env_example() -> None:
    assert (PLCVERIF, NUSMV) == ("MT4PLC_PLCVERIF", "MT4PLC_NUSMV")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("A=1\nB = two words \n", {"A": "1", "B": "two words"}),
        ("# comment\n\n   # indented comment\nC=3", {"C": "3"}),
        ("export D=4\n", {"D": "4"}),
        ('E="C:\\Program Files\\x.exe"\n', {"E": "C:\\Program Files\\x.exe"}),
        ("F='a # not a comment'\n", {"F": "a # not a comment"}),
        ("G=value # a comment\nH=a#b\n", {"G": "value", "H": "a#b"}),
        ("I=\n", {"I": ""}),
        ('J="unbalanced\nnot a line\n9X=1\n', {"J": '"unbalanced'}),
        ("K='a\"\n", {"K": "'a\""}),  # the quotes differ: kept as written
        ("P='\"'\n", {"P": '"'}),  # single quotes around a double quote
        ("L=1\r\nM=2\r\n", {"L": "1", "M": "2"}),
        ("N=1\nN=2\n", {"N": "2"}),  # the last one wins
        ('O=""\n', {"O": ""}),
        ("#A=1\n  #B=2\n", {}),  # a comment that looks like a setting
        ("not a line\nQ=1\n", {"Q": "1"}),  # a line that is no setting is skipped, not the end
        ("R=XyX\n", {"R": "XyX"}),  # only quotes are removed, not other equal end characters
        # review fix: a quoted value followed by a comment loses the quotes and the comment
        ('S="C:\\x\\y.exe"  # note\n', {"S": "C:\\x\\y.exe"}),
        ("T='p#ss \"w'#c\n", {"T": 'p#ss "w'}),
        ('U="a" b\n', {"U": '"a" b'}),  # text after the quotes that is no comment: as written
        ('V="a"b"  # c\n', {"V": 'a"b'}),  # the shortest quoted part with only a comment after
        # review fix: a leading UTF-8 byte order mark is not part of the first key
        ("\ufeffW=1\nX=2\n", {"W": "1", "X": "2"}),
        ("Y=\ufeff1\n", {"Y": "\ufeff1"}),  # only a leading one is dropped
        ("S=value   # c\n", {"S": "value"}),  # the spaces before the comment go
        ("T=a # b # c\n", {"T": "a"}),  # the first " #" starts the comment
    ],
)
def test_parse_dotenv(text: str, expected: dict[str, str]) -> None:
    assert parse_dotenv(text) == expected


def test_repo_root_is_the_nearest_folder_with_git(tmp_path: Path) -> None:
    inner = tmp_path / "repo" / "a" / "b"
    inner.mkdir(parents=True)
    assert repo_root(inner) is None
    (tmp_path / "repo" / ".git").mkdir()
    assert repo_root(inner) == tmp_path / "repo"
    (tmp_path / "repo" / "a" / ".git").write_text("gitdir: elsewhere")  # a worktree: a file
    assert repo_root(inner) == tmp_path / "repo" / "a"
    assert repo_root(tmp_path / "repo") == tmp_path / "repo"


def test_env_files_project_then_repo_root(tmp_path: Path) -> None:
    project = tmp_path / "repo" / "proj"
    project.mkdir(parents=True)
    assert env_files(project) == (project.resolve() / ".env",)
    (tmp_path / "repo" / ".git").mkdir()
    assert env_files(project) == (
        project.resolve() / ".env",
        (tmp_path / "repo").resolve() / ".env",
    )
    # the project folder is the repo root: one file
    assert env_files(tmp_path / "repo") == ((tmp_path / "repo").resolve() / ".env",)


def test_lookup_order(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    project = root / "proj"
    project.mkdir(parents=True)
    (root / ".git").mkdir()
    (root / ".env").write_text("X=root\nY=root\nZ=root\n", encoding="utf-8")
    (project / ".env").write_text("X=project\nY=\n", encoding="utf-8")
    environ = {"X": "environment", "Y": ""}
    assert lookup("X", project, environ) == "environment"
    assert lookup("X", project, {}) == "project"
    # empty in the environment and in the project's .env: the repo root's value
    assert lookup("Y", project, environ) == "root"
    assert lookup("Z", project, environ) == "root"
    assert lookup("W", project, environ) is None


def test_lookup_reads_the_repo_root_when_the_project_has_no_env_file(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    project = root / "proj"
    project.mkdir(parents=True)
    (root / ".git").mkdir()
    (root / ENV_FILE).write_text("X=root\n", encoding="utf-8")
    assert lookup("X", project, {}) == "root"


@pytest.mark.usefixtures("windows_text_defaults")
def test_lookup_reads_env_files_as_utf8(tmp_path: Path) -> None:
    (tmp_path / ENV_FILE).write_bytes("X=C:\\Programme\\Prüfung\n".encode())
    assert lookup("X", tmp_path, {}) == "C:\\Programme\\Prüfung"


def test_lookup_reads_a_file_with_a_byte_order_mark(tmp_path: Path) -> None:
    # What Windows PowerShell 5.1 `Out-File` writes: UTF-8 with BOM, CRLF.
    (tmp_path / ENV_FILE).write_bytes(b'\xef\xbb\xbfMT4PLC_NUSMV="C:\\n\\NuSMV.exe"  # x\r\n')
    assert lookup(NUSMV, tmp_path, {}) == "C:\\n\\NuSMV.exe"


def test_lookup_without_env_files(tmp_path: Path) -> None:
    assert lookup("X", tmp_path, {}) is None
    assert lookup("X", tmp_path, {"X": "v"}) == "v"


def test_lookup_reads_the_process_environment_by_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MT4PLC_TEST_ONLY_SETTING", "from-os")
    assert lookup("MT4PLC_TEST_ONLY_SETTING", tmp_path) == "from-os"
