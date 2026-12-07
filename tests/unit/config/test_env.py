"""Machine settings from the environment and ``.env`` files (plan §3.1)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from mt4plc.config.env import Env, env_files, load_env, parse_dotenv, redact
from mt4plc.errors import ConfigError

if TYPE_CHECKING:
    from pathlib import Path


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
    ["not a gitdir line\n", "gitdir: /somewhere/else/.git\n", "gitdir: /x/modules/wt\n"],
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
