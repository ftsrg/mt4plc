"""Clean-room tests of the c4cli's "Mutation triage clauses (checkpoint 3)": C-U1.

docs/contracts/codesys-c4cli.md. ``subprocess.run`` is replaced by a fake that decodes the bytes of
the tool's output with the ``encoding`` it is given, or with cp1252 when it is given none (what a
Windows machine would do), so the test means the same on Windows and on POSIX.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from mt4plc.platforms.codesys.c4cli import Codesys4Cli


class Decoding:
    """A ``subprocess.run`` that returns the given bytes decoded as the call asks."""

    def __init__(self, stdout: bytes, stderr: bytes = b"", returncode: int = 0) -> None:
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode
        self.kwargs: list[dict[str, Any]] = []

    def __call__(self, command: Any, *args: Any, **kwargs: Any) -> subprocess.CompletedProcess[Any]:
        self.kwargs.append(kwargs)
        text_mode = bool(kwargs.get("text") or kwargs.get("encoding") or kwargs.get("errors"))
        if not text_mode:
            return subprocess.CompletedProcess(command, self.returncode, self.stdout, self.stderr)
        encoding = kwargs.get("encoding") or "cp1252"
        errors = kwargs.get("errors") or "strict"
        return subprocess.CompletedProcess(
            command,
            self.returncode,
            self.stdout.decode(encoding, errors),
            self.stderr.decode(encoding, errors),
        )


def compile_with(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake: Decoding) -> Any:
    binary = tmp_path / "c4-cli.exe"
    binary.write_bytes(b"stand-in")
    app = tmp_path / "proj" / "Application.iecapp^"
    app.mkdir(parents=True)
    monkeypatch.setattr(subprocess, "run", fake)
    return Codesys4Cli(binary).compile(app, tmp_path / "out", tmp_path / "logs" / "c.log")


LINE = "error: Prüfung fehlgeschlagen"


def test_cu1_a_non_ascii_diagnostic_on_stdout_keeps_its_characters(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = Decoding((LINE + "\n").encode("utf-8"), returncode=1)
    result = compile_with(tmp_path, monkeypatch, fake)
    assert result.diagnostics == (LINE,)  # `ü`, not `Ã¼`
    assert LINE in result.stdout
    assert "Ã" not in result.stdout


def test_cu1_a_non_ascii_diagnostic_on_stderr_keeps_its_characters(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = Decoding(b"", (LINE + "\n").encode("utf-8"), returncode=1)
    result = compile_with(tmp_path, monkeypatch, fake)
    assert result.diagnostics == (LINE,)
    assert result.stderr.strip() == LINE
    assert result.success is False


def test_cu1_the_log_file_holds_the_text_as_utf8(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = Decoding((LINE + "\n").encode("utf-8"), returncode=1)
    compile_with(tmp_path, monkeypatch, fake)
    assert LINE.encode("utf-8") in (tmp_path / "logs" / "c.log").read_bytes()


def test_cu1_undecodable_bytes_become_replacement_characters(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The contract: "output decoded as UTF-8 with replacement".
    fake = Decoding(b"error: bad \xff byte\n", returncode=1)
    result = compile_with(tmp_path, monkeypatch, fake)
    assert result.diagnostics == ("error: bad � byte",)
