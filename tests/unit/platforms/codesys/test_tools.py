"""The CODESYS tool settings from the environment and ``.env`` (plan §3.1)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from mt4plc.config.env import load_env
from mt4plc.errors import ConfigError
from mt4plc.platforms.codesys.tools import codesys_tools

SECRET = "pw-" + "for-tests"  # pragma: allowlist secret - a made-up test value


def _tools_dir(tmp_path: Path) -> dict[str, str]:
    c4 = tmp_path / "c4-cli.exe"
    c3 = tmp_path / "CODESYS 3.5.21.50" / "CODESYS" / "Common" / "CODESYS.exe"
    c3.parent.mkdir(parents=True)
    c4.write_bytes(b"")
    c3.write_bytes(b"")
    return {
        "MT4PLC_C4CLI": str(c4),
        "MT4PLC_CODESYS35": str(c3),
        "MT4PLC_PLC_SERVICE": "CODESYS Control Win V3 - x64",
    }


def _project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / ".git").mkdir()  # the repository root: the lookup stops here
    return folder


def test_tools_from_the_environment_and_login_only_in_the_child_env(tmp_path: Path) -> None:
    environ = {**_tools_dir(tmp_path), "PATH": "p", "MT4PLC_CODESYS_USER": "plc"}
    folder = _project(tmp_path)
    (folder / ".env").write_text(f"MT4PLC_CODESYS_PASSWORD={SECRET}\n", encoding="utf-8")
    tools = codesys_tools(load_env(folder, environ), {"PATH": "p", "OTHER": "o"})
    assert tools.c4cli == Path(environ["MT4PLC_C4CLI"])
    assert tools.codesys35 == Path(environ["MT4PLC_CODESYS35"])
    assert tools.plc_service == "CODESYS Control Win V3 - x64"
    assert tools.plc_systray is None
    assert tools.login
    assert dict(tools.child_env) == {
        "PATH": "p",
        "OTHER": "o",
        "MT4PLC_CODESYS_USER": "plc",
        "MT4PLC_CODESYS_PASSWORD": SECRET,
    }
    assert tools.secrets == (SECRET,)
    assert tools.redact(f"login failed for {SECRET}") == "login failed for ***"
    assert SECRET not in repr(tools)


def test_no_user_means_no_login_and_no_stale_login_in_the_child(tmp_path: Path) -> None:
    environ = {**_tools_dir(tmp_path), "MT4PLC_PLC_SYSTRAY": str(tmp_path / "tray.exe")}
    tools = codesys_tools(
        load_env(_project(tmp_path), environ),
        {
            "MT4PLC_CODESYS_USER": "old",
            "MT4PLC_CODESYS_PASSWORD": "old",  # pragma: allowlist secret - test value
        },
    )
    assert not tools.login
    assert dict(tools.child_env) == {}
    assert tools.secrets == ()
    assert tools.plc_systray == tmp_path / "tray.exe"


@pytest.mark.parametrize(
    ("missing", "what"),
    [
        ("MT4PLC_C4CLI", "c4-cli (CODESYS 4 compiler)"),
        ("MT4PLC_CODESYS35", "CODESYS 3.5"),
        ("MT4PLC_PLC_SERVICE", "the virtual PLC service"),
    ],
)
def test_a_missing_key_names_it(tmp_path: Path, missing: str, what: str) -> None:
    environ = _tools_dir(tmp_path)
    del environ[missing]
    with pytest.raises(ConfigError, match=rf"^{re.escape(what)}: set {missing} \(looked in "):
        codesys_tools(load_env(_project(tmp_path), environ), {})


def test_a_tool_path_that_is_not_a_file_is_refused(tmp_path: Path) -> None:
    environ = {**_tools_dir(tmp_path), "MT4PLC_C4CLI": str(tmp_path / "nowhere.exe")}
    with pytest.raises(ConfigError, match=r"MT4PLC_C4CLI names .*nowhere\.exe, which is not a"):
        codesys_tools(load_env(_project(tmp_path), environ), {})
