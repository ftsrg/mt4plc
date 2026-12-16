"""config/env.py: settings from the environment and .env files (plan §3.1 lookup order).

Expected values follow the module docstring's rules, worked out by hand for each input.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from mt4plc.config.env import (
    ENV_FILE,
    NUSMV,
    PLCVERIF,
    Env,
    env_files,
    load_env,
    lookup,
    parse_dotenv,
    redact,
    repo_root,
)
from mt4plc.errors import ConfigError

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


# Phase 4: the Env mapping, load_env, linked worktrees, redact.


def test_parse_dotenv_reads_plain_quoted_and_exported_values() -> None:
    text = (
        "# a comment\n"
        "\n"
        "A=1\n"
        "export B = two words \n"
        "C='quoted # not a comment'\n"
        'D="x=y"\n'
        "E=value # trailing comment\n"
        "not a setting\n"
        "F=\n"
        "A=3\n"
    )
    assert parse_dotenv(text) == {
        "A": "3",
        "B": "two words",
        "C": "quoted # not a comment",
        "D": "x=y",
        "E": "value",
        "F": "",
    }


def test_parse_dotenv_keeps_a_hash_without_a_space_before_it() -> None:
    assert parse_dotenv("P=ab#cd\n") == {"P": "ab#cd"}


def test_parse_dotenv_keeps_a_single_quote_character() -> None:
    assert parse_dotenv("Q='\n") == {"Q": "'"}


def test_parse_dotenv_ignores_crlf_line_endings() -> None:
    assert parse_dotenv("A=1\r\nB=2\r\n") == {"A": "1", "B": "2"}


def test_env_takes_the_first_non_empty_value() -> None:
    env = Env(({"A": "", "B": "env"}, {"A": "file", "B": "other", "C": "c"}))
    assert env["A"] == "file"
    assert env["B"] == "env"
    assert env["C"] == "c"
    assert sorted(env) == ["A", "B", "C"]
    assert len(env) == 3
    with pytest.raises(KeyError):
        env["D"]


def test_env_iteration_skips_keys_that_are_empty_everywhere() -> None:
    env = Env(({"A": ""}, {"A": "", "B": "1"}))
    assert list(env) == ["B"]
    assert len(env) == 1


def test_require_names_the_key_and_where_it_looked() -> None:
    env = Env(({},), ("the environment", "x/.env"))
    with pytest.raises(
        ConfigError, match=r"c4-cli: set MT4PLC_C4CLI \(looked in the environment, x/.env\)"
    ):
        env.require("MT4PLC_C4CLI", "c4-cli")
    assert Env(({"K": "v"},)).require("K", "k") == "v"


def test_require_without_source_names_says_the_environment() -> None:
    with pytest.raises(ConfigError, match=r"looked in the environment\)"):
        Env().require("K", "k")


def test_env_files_project_folder_then_repo_root(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    project = tmp_path / "a" / "b"
    project.mkdir(parents=True)
    assert env_files(project) == (project / ".env", tmp_path / ".env")


def test_env_files_without_a_repo_is_only_the_project_folder(tmp_path: Path) -> None:
    project = tmp_path / "p"
    project.mkdir()
    files = env_files(project)
    assert files[0] == project / ".env"
    # No .git above tmp_path is assumed; if the machine has one, it comes after the project folder.
    assert all(f.name == ".env" for f in files)


def test_env_files_project_folder_is_the_repo_root(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    assert env_files(tmp_path) == (tmp_path / ".env",)


def test_env_files_linked_worktree_adds_the_main_working_tree(tmp_path: Path) -> None:
    main = tmp_path / "main"
    (main / ".git" / "worktrees" / "wt").mkdir(parents=True)
    worktree = tmp_path / "wt"
    worktree.mkdir()
    (worktree / ".git").write_text(
        f"gitdir: {main / '.git' / 'worktrees' / 'wt'}\n", encoding="utf-8"
    )
    project = worktree / "proj"
    project.mkdir()
    assert env_files(project) == (project / ".env", worktree / ".env", main / ".env")


def test_env_files_linked_worktree_with_a_relative_gitdir(tmp_path: Path) -> None:
    main = tmp_path / "main"
    (main / ".git" / "worktrees" / "wt").mkdir(parents=True)
    worktree = tmp_path / "wt"
    worktree.mkdir()
    (worktree / ".git").write_text("gitdir: ../main/.git/worktrees/wt\n", encoding="utf-8")
    files = env_files(worktree)
    assert files[0] == worktree / ".env"
    assert files[1].resolve() == (main / ".env").resolve()
    assert len(files) == 2


@pytest.mark.parametrize(
    "content",
    [
        "not a gitdir line\n",
        "gitdir: /somewhere/else/.git\n",
        "gitdir: /x/modules/wt\n",
        "gitdir: /x/.git/modules/sub\n",  # a submodule: no main working tree
    ],
)
def test_env_files_git_file_that_is_not_a_worktree_link(tmp_path: Path, content: str) -> None:
    (tmp_path / ".git").write_text(content, encoding="utf-8")
    assert env_files(tmp_path) == (tmp_path / ".env",)


def test_load_env_order_environment_project_repo(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    project = tmp_path / "proj"
    project.mkdir()
    (tmp_path / ".env").write_text("A=repo\nB=repo\nC=repo\n", encoding="utf-8")
    (project / ".env").write_text("A=project\nB=project\n", encoding="utf-8")
    env = load_env(project, environ={"A": "environment"})
    assert (env["A"], env["B"], env["C"]) == ("environment", "project", "repo")
    assert env.names == ("the environment", str(project / ".env"), str(tmp_path / ".env"))


def test_load_env_reads_utf8(tmp_path: Path, windows_text_defaults: None) -> None:
    (tmp_path / ".git").mkdir()
    (tmp_path / ".env").write_bytes("NAME=ő\n".encode())
    assert load_env(tmp_path, environ={})["NAME"] == "ő"


def test_load_env_defaults_to_the_process_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".git").mkdir()
    monkeypatch.setenv("MT4PLC_TEST_ONLY_KEY", "from-process")
    assert load_env(tmp_path)["MT4PLC_TEST_ONLY_KEY"] == "from-process"


def test_load_env_unreadable_file_is_a_config_error(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    (tmp_path / ".env").mkdir()  # a folder where the file should be
    with pytest.raises(ConfigError, match=r"cannot read .*\.env"):
        load_env(tmp_path, environ={})


def test_redact_replaces_every_secret_longest_first() -> None:
    assert redact("user pw pwlong pw", ["pw", "pwlong", ""]) == "user *** *** ***"
    assert redact("nothing here", []) == "nothing here"


# ---------------------------------------------------------------------- mutation triage (phase 4)


def test_env_missing_key_is_a_key_error_naming_the_key() -> None:
    with pytest.raises(KeyError) as error:
        Env(({"A": "1"},))["MISSING"]
    assert error.value.args == ("MISSING",)


def test_env_files_linked_worktree_gitdir_is_read_as_utf8(
    tmp_path: Path, windows_text_defaults: None
) -> None:
    main = tmp_path / "Jörg"
    (main / ".git" / "worktrees" / "wt").mkdir(parents=True)
    worktree = tmp_path / "wt"
    worktree.mkdir()
    gitdir = f"gitdir: {main / '.git' / 'worktrees' / 'wt'}\n"
    (worktree / ".git").write_bytes(gitdir.encode("utf-8"))
    assert env_files(worktree) == (worktree / ENV_FILE, main / ENV_FILE)


def test_load_env_unreadable_file_names_the_os_reason_only(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    (tmp_path / ENV_FILE).mkdir()  # a folder where the file should be
    with pytest.raises(ConfigError) as error:
        load_env(tmp_path, environ={})
    message = str(error.value)
    assert message.startswith(f"cannot read {tmp_path / ENV_FILE}: ")
    assert "Errno" not in message  # the reason (strerror), not the exception's text


def test_redact_longest_first_also_against_the_alphabet() -> None:
    # "b" sorts after "ab"; longest first must still replace "ab" before "b".
    assert redact("ab", ["b", "ab"]) == "***"
