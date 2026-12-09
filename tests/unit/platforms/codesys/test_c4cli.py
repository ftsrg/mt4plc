"""Clean-room tests of ``mt4plc.platforms.codesys.c4cli``
(contract: docs/contracts/codesys-c4cli.md).

c4-cli is never started: ``subprocess.Popen`` (under ``subprocess.run`` and friends) is
replaced by a fake process that returns scripted bytes, so the stand-in "binary" is only a
file that exists.
Expected values come from the contract and from the recorded c4-cli logs.
"""

from __future__ import annotations

import dataclasses
import locale
import subprocess
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from mt4plc.platforms.codesys.c4cli import (
    Codesys4Cli,
    Codesys4CliError,
    Codesys4ValidationResult,
    classify_mutant_build_errors,
)
from mt4plc.platforms.codesys.layout import to_extended_path

OUTPUTS = Path(__file__).resolve().parents[3] / "fixtures" / "codesys_outputs"


def recorded(name: str) -> str:
    return (OUTPUTS / name).read_text(encoding="utf-8")


# ---------------------------------------------------------------------------- the fake process


class FakeC4:
    """Scripts what ``Popen`` of the c4-cli returns, and records how it was called."""

    def __init__(self) -> None:
        self.stdout = b""
        self.stderr = b""
        self.returncode = 0
        self.start_error: BaseException | None = None
        self.timeout_on_communicate = False
        self.popen_args: list[list[str]] = []
        self.popen_kwargs: list[dict[str, Any]] = []
        self.timeouts: list[float | None] = []

    @property
    def command(self) -> list[str]:
        assert len(self.popen_args) == 1
        return self.popen_args[0]


class _Process:
    def __init__(self, owner: FakeC4, args: Any, kwargs: dict[str, Any]) -> None:
        self.owner = owner
        self.args = args
        self.kwargs = kwargs
        self.returncode: int | None = None
        self.killed = False

    def __enter__(self) -> _Process:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def _text_mode(self) -> bool:
        k = self.kwargs
        return bool(
            k.get("text") or k.get("universal_newlines") or k.get("encoding") or k.get("errors")
        )

    def _convert(self, data: bytes) -> Any:
        if not self._text_mode():
            return data
        encoding = self.kwargs.get("encoding") or locale.getpreferredencoding(False)
        errors = self.kwargs.get("errors") or "strict"
        return data.decode(encoding, errors).replace("\r\n", "\n").replace("\r", "\n")

    def communicate(self, input: Any = None, timeout: float | None = None) -> tuple[Any, Any]:
        self.owner.timeouts.append(timeout)
        if self.owner.timeout_on_communicate and not self.killed:
            raise subprocess.TimeoutExpired(self.args, timeout or 0)
        self.returncode = self.owner.returncode
        return self._convert(self.owner.stdout), self._convert(self.owner.stderr)

    def kill(self) -> None:
        self.killed = True

    def terminate(self) -> None:
        self.killed = True

    def wait(self, timeout: float | None = None) -> int:
        self.returncode = self.owner.returncode
        return self.returncode

    def poll(self) -> int | None:
        return self.returncode


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeC4:
    owner = FakeC4()

    def popen(args: Any, *positional: Any, **kwargs: Any) -> _Process:
        if owner.start_error is not None:
            raise owner.start_error
        owner.popen_args.append([str(a) for a in args])
        owner.popen_kwargs.append(kwargs)
        return _Process(owner, args, kwargs)

    monkeypatch.setattr(subprocess, "Popen", popen)
    return owner


@pytest.fixture
def setup(tmp_path: Path) -> dict[str, Path]:
    binary = tmp_path / "bin dir" / "c4-cli.exe"
    binary.parent.mkdir()
    binary.write_bytes(b"stand-in")
    app = tmp_path / "proj" / "Application.iecapp^"
    app.mkdir(parents=True)
    return {
        "binary": binary,
        "app": app,
        "target": tmp_path / "out" / "target",
        "log": tmp_path / "logs" / "x" / "c.log",
    }


def run(setup: dict[str, Path], **kwargs: Any) -> Codesys4ValidationResult:
    cli = Codesys4Cli(setup["binary"], **kwargs.pop("cli", {}))
    return cli.compile(setup["app"], setup["target"], setup["log"], **kwargs)


# ---------------------------------------------------------------------------- compile: the command


class TestCommand:
    def test_the_command_line(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        run(setup)
        assert [Path(fake.command[0]), *fake.command[1:3]] == [
            setup["binary"],
            "bootapp",
            "compile",
        ]
        assert Path(fake.command[3]) == setup["app"]
        assert Path(fake.command[4]) == setup["target"]
        assert len(fake.command) == 5

    def test_extra_args_follow_the_target(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        run(setup, extra_args=("--a", "b c"))
        assert fake.command[5:] == ["--a", "b c"]
        assert len(fake.command) == 7

    def test_extra_args_may_be_a_list(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        run(setup, extra_args=["-x"])
        assert fake.command[-1] == "-x"

    def test_str_paths_are_accepted(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        cli = Codesys4Cli(str(setup["binary"]))
        cli.compile(str(setup["app"]), str(setup["target"]), str(setup["log"]))
        assert Path(fake.command[3]) == setup["app"]

    def test_extended_paths_are_passed_without_the_prefix(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        cli = Codesys4Cli(setup["binary"])
        cli.compile(to_extended_path(setup["app"]), to_extended_path(setup["target"]), setup["log"])
        assert not fake.command[3].startswith("\\\\?\\")
        assert not fake.command[4].startswith("\\\\?\\")
        assert not fake.command[3].startswith("//?/")
        assert Path(fake.command[3]) == setup["app"]

    def test_the_timeout_is_passed_on(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        run(setup, cli={"timeout_seconds": 17})
        assert fake.timeouts == [17]

    def test_the_default_timeout_is_300_seconds(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        run(setup)
        assert fake.timeouts == [300]

    def test_the_output_is_captured_not_shown(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        run(setup)
        kw = fake.popen_kwargs[0]
        assert kw.get("stdout") == subprocess.PIPE
        assert kw.get("stderr") == subprocess.PIPE


class TestPreconditions:
    def test_binary_missing(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        setup["binary"].unlink()
        with pytest.raises(Codesys4CliError, match="CODESYS 4 CLI not found"):
            run(setup)
        assert fake.popen_args == []

    def test_binary_is_a_folder(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        setup["binary"].unlink()
        setup["binary"].mkdir()
        with pytest.raises(Codesys4CliError, match="CODESYS 4 CLI not found"):
            run(setup)

    def test_application_missing(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        setup["app"].rmdir()
        with pytest.raises(Codesys4CliError, match="CODESYS 4 application directory not found"):
            run(setup)
        assert fake.popen_args == []

    def test_application_is_a_file(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        setup["app"].rmdir()
        setup["app"].write_text("x")
        with pytest.raises(Codesys4CliError, match="CODESYS 4 application directory not found"):
            run(setup)

    def test_error_class(self) -> None:
        assert issubclass(Codesys4CliError, RuntimeError)

    def test_target_and_log_folders_are_created(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        assert not setup["target"].exists()
        assert not setup["log"].parent.exists()
        run(setup)
        assert setup["target"].is_dir()
        assert setup["log"].parent.is_dir()
        assert setup["log"].is_file()

    def test_existing_target_folder_is_fine(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        setup["target"].mkdir(parents=True)
        run(setup)


class TestFailureToRun:
    @pytest.mark.parametrize(
        "exc", [FileNotFoundError("gone"), PermissionError("denied"), OSError("bad exe")]
    )
    def test_start_failure(self, fake: FakeC4, setup: dict[str, Path], exc: OSError) -> None:
        fake.start_error = exc
        with pytest.raises(Codesys4CliError, match="CODESYS 4 CLI compilation failed to complete"):
            run(setup)

    def test_timeout(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        fake.timeout_on_communicate = True
        with pytest.raises(Codesys4CliError, match="CODESYS 4 CLI compilation failed to complete"):
            run(setup, cli={"timeout_seconds": 5})


# ---------------------------------------------------------------------------- compile: the result


class TestResult:
    def test_fields(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        fake.stdout = b"out line\n"
        fake.stderr = b"err line\n"
        fake.returncode = 3
        result = run(setup)
        assert isinstance(result, Codesys4ValidationResult)
        assert result.exit_code == 3
        assert result.stdout.strip() == "out line"
        assert result.stderr.strip() == "err line"
        assert result.log_path == to_extended_path(setup["log"])
        assert result.success is False

    def test_the_result_is_frozen(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        result = run(setup)
        with pytest.raises(dataclasses.FrozenInstanceError):
            result.success = False  # type: ignore[misc]

    def test_a_recorded_successful_compile(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        fake.stdout = recorded("c4cli_r6_harness_ok.log").encode("utf-8")
        fake.returncode = 0
        result = run(setup)
        assert result.success is True
        assert result.exit_code == 0
        assert result.diagnostics == ()  # only plural "errors"/"warnings", never a whole word

    def test_recorded_gate_failure_with_type_errors(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        fake.stdout = recorded("c4cli_r6_gate_type_errors.log").encode("utf-8")
        fake.returncode = 1
        result = run(setup)
        assert result.success is False
        assert result.exit_code == 1
        assert result.diagnostics == ()  # only plural "errors"/"warnings", never a whole word

    def test_recorded_probe_errors(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        fake.stdout = recorded("c4cli_r6_probe_errors.log").encode("utf-8")
        fake.returncode = 1
        result = run(setup)
        assert result.success is False
        assert result.diagnostics == ()  # only plural "errors"/"warnings", never a whole word

    def test_recorded_old_tool_type_errors(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        text = recorded("c4cli_r4_gate_type_errors.log")
        fake.stdout = text.encode("utf-8")
        fake.returncode = 1
        result = run(setup)
        assert result.success is False
        assert result.exit_code == 1
        assert result.diagnostics == ()

    def test_invalid_utf8_is_replaced(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        fake.stdout = b"before \xff\xfe after\n"
        fake.stderr = b"x \xc3 y\n"
        result = run(setup)
        assert result.stdout.strip() == "before \ufffd\ufffd after"
        assert result.stderr.strip() == "x \ufffd y"

    def test_utf8_text_is_decoded(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        fake.stdout = "co\u267be \u00e1rv\u00edzt\u0171r\u0151\n".encode()
        result = run(setup)
        assert result.stdout.strip() == "co\u267be \u00e1rv\u00edzt\u0171r\u0151"


class TestSuccessAndDiagnostics:
    @pytest.mark.parametrize(
        ("stdout", "stderr", "code", "success", "diagnostics"),
        [
            (b"all fine\n", b"", 0, True, ()),
            (b"all fine\n", b"", 1, False, ()),
            (b"all fine\n", b"", 255, False, ()),
            (b"Error: broken\n", b"", 0, False, ("Error: broken",)),
            (b"ERROR in x\n", b"", 0, False, ("ERROR in x",)),
            (b"a Fatal problem\n", b"", 0, False, ("a Fatal problem",)),
            (b"FATAL\n", b"", 0, False, ("FATAL",)),
            (b"Warning: careful\n", b"", 0, True, ("Warning: careful",)),
            (b"WARNING\n", b"", 0, True, ("WARNING",)),
            (b"fine\n", b"stderr error here\n", 0, False, ("stderr error here",)),
            (b"fine\n", b"stderr warning here\n", 0, True, ("stderr warning here",)),
            (b"  padded error line \t\n", b"", 0, False, ("padded error line",)),
            (b"1 error\r\nok\r\n", b"", 0, False, ("1 error",)),
        ],
    )
    def test_success_and_diagnostics(
        self,
        fake: FakeC4,
        setup: dict[str, Path],
        stdout: bytes,
        stderr: bytes,
        code: int,
        success: bool,
        diagnostics: tuple[str, ...],
    ) -> None:
        fake.stdout, fake.stderr, fake.returncode = stdout, stderr, code
        result = run(setup)
        assert result.success is success
        assert result.diagnostics == diagnostics

    def test_diagnostics_keep_the_output_order_stdout_first(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        fake.stdout = b"warning one\nnoise\nerror two\n"
        fake.stderr = b"fatal three\n"
        fake.returncode = 1
        assert run(setup).diagnostics == ("warning one", "error two", "fatal three")

    def test_build_complete_with_zero_errors_alone_is_a_success(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        fake.stdout = b"Build complete -- 0 errors, 0 warnings\n"
        result = run(setup)
        assert result.success is True

    def test_build_complete_with_zero_errors_clears_the_error_lines(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        fake.stdout = (
            b"Error: spurious\nBuild complete -- 0 errors, 0 warnings : Ready for download\n"
        )
        fake.stderr = b"fatal: spurious too\n"
        assert run(setup).success is True

    def test_the_clearing_line_may_come_first(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        fake.stdout = b"Build complete -- 0 errors, 0 warnings\nError: later\n"
        assert run(setup).success is True

    def test_a_zero_error_build_with_a_nonzero_exit_code_is_a_failure(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        fake.stdout = b"Build complete -- 0 errors, 0 warnings\n"
        fake.returncode = 1
        assert run(setup).success is False

    def test_future_versions_notice_does_not_count_as_an_error(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        fake.stdout = b"Note: this error will be reported in future versions\n"
        assert run(setup).success is True

    def test_a_real_error_next_to_the_notice_still_fails(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        fake.stdout = b"Note: error will be reported in future versions\nError: real\n"
        assert run(setup).success is False


# ---------------------------------------------------------------------------- compile: the log


class TestLog:
    def read(self, setup: dict[str, Path]) -> list[str]:
        return setup["log"].read_bytes().decode("utf-8").splitlines()

    def test_layout(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        fake.stdout = b"o1\no2"
        fake.stderr = b"e1\ne2"
        fake.returncode = 7
        run(setup, extra_args=("--flag",))
        lines = self.read(setup)
        assert lines[0].startswith("Command: ")
        assert lines[1:] == [
            "Exit code: 7",
            "",
            "STDOUT",
            "o1",
            "o2",
            "",
            "STDERR",
            "e1",
            "e2",
        ] or (lines[1:] == ["Exit code: 7", "", "STDOUT", "o1", "o2", "", "STDERR", "e1", "e2", ""])

    def test_the_command_line_names_binary_and_arguments(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        run(setup, extra_args=("--flag",))
        first = self.read(setup)[0]
        for part in (
            "bootapp",
            "compile",
            "--flag",
            str(setup["app"]),
            str(setup["target"]),
            "c4-cli.exe",
        ):
            assert part in first

    def test_empty_streams(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        run(setup)
        lines = self.read(setup)
        assert lines[1:4] == ["Exit code: 0", "", "STDOUT"]
        assert "STDERR" in lines
        assert lines.index("STDERR") > lines.index("STDOUT")

    def test_log_matches_the_recorded_log_format(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        """The recorded run log (``c4cli_r6_gate_type_errors.log``) is in the contract's format."""
        body = recorded("c4cli_r6_harness_ok.log").rstrip("\n")
        fake.stdout = body.encode("utf-8")
        fake.returncode = 1
        run(setup)
        recorded_gate = recorded("c4cli_r6_gate_type_errors.log").splitlines()
        mine = self.read(setup)
        # the same four-part skeleton as the recorded file
        for lines in (recorded_gate, mine):
            assert lines[0].startswith("Command: ")
            assert lines[1] == "Exit code: 1"
            assert lines[2] == ""
            assert lines[3] == "STDOUT"
            assert "STDERR" in lines
        assert mine[4 : 4 + len(body.splitlines())] == body.splitlines()

    def test_the_log_is_written_as_utf8(
        self, fake: FakeC4, setup: dict[str, Path], windows_text_defaults: None
    ) -> None:
        fake.stdout = "co\u267be \u00e1\nline2\n".encode()
        run(setup)
        assert "co♻e á" in setup["log"].read_bytes().decode("utf-8")

    def test_the_log_is_overwritten_by_the_next_run(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        fake.stdout = b"first run\n"
        run(setup)
        fake.stdout = b"second run\n"
        fake.popen_args.clear()
        run(setup)
        text = setup["log"].read_text(encoding="utf-8")
        assert "second run" in text
        assert "first run" not in text


# ---- classify_mutant_build_errors


def lines(*parts: str) -> str:
    return "\n".join(parts) + "\n"


class TestClassify:
    def test_empty(self) -> None:
        assert classify_mutant_build_errors("") == (set(), ())

    def test_returns_a_set_and_a_tuple(self) -> None:
        mapped, unmapped = classify_mutant_build_errors("error: x Mut_m_0123abcd\n")
        assert isinstance(mapped, set)
        assert isinstance(unmapped, tuple)

    def test_an_error_block_with_an_id(self) -> None:
        text = lines("Error: bad thing", "in FB_Mut_m_0123abcd.fb.st (3, 4)")
        assert classify_mutant_build_errors(text) == ({"m_0123abcd"}, ())

    def test_an_error_block_without_an_id_is_unmapped_by_its_first_line(self) -> None:
        text = lines("   Error: something odd   ", "path without id", "more")
        assert classify_mutant_build_errors(text) == (set(), ("Error: something odd",))

    @pytest.mark.parametrize(
        "word", ["error", "fatal", "expected", "not defined", "unknown", "invalid", "failed"]
    )
    def test_every_start_word(self, word: str) -> None:
        text = lines(f"something {word} here", "FB_Mut_m_aaaa1111.fb.st")
        assert classify_mutant_build_errors(text) == ({"m_aaaa1111"}, ())

    def test_lines_before_the_first_block_are_ignored(self) -> None:
        text = lines("Typify code...", "FB_Mut_m_aaaa1111 mentioned early", "Error: later")
        assert classify_mutant_build_errors(text) == (set(), ("Error: later",))

    def test_a_new_start_line_starts_a_new_block(self) -> None:
        text = lines(
            "Error: first",
            "FB_Mut_m_aaaa1111.st",
            "Identifier 'x' not defined",
            "FB_Mut_m_bbbb2222.st",
        )
        assert classify_mutant_build_errors(text) == ({"m_aaaa1111", "m_bbbb2222"}, ())

    def test_each_block_is_judged_on_its_own(self) -> None:
        text = lines(
            "Error: first",
            "FB_Mut_m_aaaa1111.st",
            "Error: second without id",
            "Error: third",
            "FB_Mut_m_cccc3333.st",
        )
        mapped, unmapped = classify_mutant_build_errors(text)
        assert mapped == {"m_aaaa1111", "m_cccc3333"}
        assert unmapped == ("Error: second without id",)

    def test_unmapped_keep_report_order(self) -> None:
        text = lines("Error: one", "Error: two", "Error: three")
        assert classify_mutant_build_errors(text) == (
            set(),
            ("Error: one", "Error: two", "Error: three"),
        )

    def test_all_ids_of_a_block_are_mapped(self) -> None:
        text = lines("Error: x Mut_m_aaaa1111;", "also Mut_m_bbbb2222; Mut_m_cccc3333;")
        assert classify_mutant_build_errors(text) == (
            {"m_aaaa1111", "m_bbbb2222", "m_cccc3333"},
            (),
        )

    def test_the_same_id_twice_is_one_entry(self) -> None:
        text = lines("Error: a Mut_m_aaaa1111", "Error: b Mut_m_aaaa1111")
        assert classify_mutant_build_errors(text) == ({"m_aaaa1111"}, ())

    def test_upper_case_ids_are_lower_cased(self) -> None:
        text = lines("Error: x Mut_m_AAAA1111")
        assert classify_mutant_build_errors(text) == ({"m_aaaa1111"}, ())

    def test_an_id_wrapped_over_lines_is_joined(self) -> None:
        """c4-cli wraps at 80 columns, so an id can be cut in two (whitespace is removed first)."""
        text = lines(
            "Error: x",
            "C:\\a\\b\\Mutants\\FB_Valve_Mut_m_ed13",
            "1edd.fb.st^\\Call.meth.st (12, 0)",
        )
        assert classify_mutant_build_errors(text) == ({"m_ed131edd"}, ())

    def test_short_or_long_ids_are_no_ids(self) -> None:
        mapped, unmapped = classify_mutant_build_errors(lines("Error: x Mut_m_aaaa111"))
        assert mapped == set()
        assert unmapped == ("Error: x Mut_m_aaaa111",)

    def test_non_hex_ids_are_no_ids(self) -> None:
        mapped, unmapped = classify_mutant_build_errors(lines("Error: x Mut_m_gggghhhh"))
        assert mapped == set()
        assert len(unmapped) == 1

    @pytest.mark.parametrize(
        "end",
        [
            "Compile complete -- 1 errors",
            "Build complete -- 2 errors, 0 warnings",
            "Compilation failed: 00:00:04",
        ],
    )
    def test_an_end_line_ends_the_block(self, end: str) -> None:
        text = lines("Error: x Mut_m_aaaa1111", end, "stray text Mut_m_bbbb2222")
        mapped, _ = classify_mutant_build_errors(text)
        assert mapped == {"m_aaaa1111"}

    def test_end_lines_are_matched_at_the_start_of_the_line(self) -> None:
        text = lines("Error: x", "  note: build complete -- but this goes on", "Mut_m_aaaa1111")
        # not at the start of the line, so the block goes on
        assert classify_mutant_build_errors(text)[0] == {"m_aaaa1111"}

    def test_the_future_versions_notice_is_skipped(self) -> None:
        text = lines("Warning: error will be reported in future versions of Mut_m_aaaa1111")
        assert classify_mutant_build_errors(text) == (set(), ())

    def test_the_notice_inside_a_block_adds_nothing(self) -> None:
        text = lines("Error: x", "error will be reported in future versions Mut_m_aaaa1111", "tail")
        assert classify_mutant_build_errors(text) == (set(), ("Error: x",))

    def test_recorded_type_errors_start_no_block(self) -> None:
        """Contract: c4-cli type errors (`Cannot convert type ...`) start no block."""
        for name in ("c4cli_r6_gate_type_errors.log", "c4cli_r4_gate_type_errors.log"):
            assert classify_mutant_build_errors(recorded(name)) == (set(), ())

    def test_recorded_probe_errors_are_blocks_by_their_start_words(self) -> None:
        mapped, unmapped = classify_mutant_build_errors(recorded("c4cli_r6_probe_errors.log"))
        assert mapped == set()
        expected = tuple(f"Identifier 'G{i}' not defined" for i in range(1, 8)) + tuple(
            f"Program name, function or function block instance expected instead of 'v.A{i}'"
            for i in (1, 2, 3)
        )
        assert unmapped == expected

    def test_a_clean_build_has_nothing(self) -> None:
        assert classify_mutant_build_errors(recorded("c4cli_r6_harness_ok.log")) == (set(), ())


# TestClassify: module level, not a method (Hypothesis fails a method run from
# several instances, as mutmut's repeated in-process pytest runs do).
@given(
    hexes=st.lists(
        st.text(alphabet="0123456789abcdef", min_size=8, max_size=8),
        min_size=1,
        max_size=4,
        unique=True,
    ),
    cuts=st.lists(st.integers(min_value=0, max_value=20), max_size=6),
)
def test_ids_survive_arbitrary_wrapping(hexes: list[str], cuts: list[int]) -> None:
    body = " ".join(f"FB_Mut_m_{h}.fb.st" for h in hexes)
    pieces: list[str] = []
    last = 0
    for c in sorted(set(cuts)):
        cut = min(c, len(body))
        if cut > last:
            pieces.append(body[last:cut])
            last = cut
    pieces.append(body[last:])
    # cutting inside a hex id; any whitespace we add is removed again by the classifier
    text = "Error: build failed\n" + "\n".join(p for p in pieces if p) + "\n"
    mapped, unmapped = classify_mutant_build_errors(text)
    assert mapped == {f"m_{h}" for h in hexes}
    assert unmapped == ()


# TestClassify: module level, not a method (Hypothesis fails a method run from
# several instances, as mutmut's repeated in-process pytest runs do).
@given(lead=st.text(alphabet=" ", max_size=8), n=st.integers(min_value=1, max_value=4))
def test_unmapped_lines_are_stripped(lead: str, n: int) -> None:
    text = "".join(f"{lead}Error: no id {i}  \n" for i in range(n))
    assert classify_mutant_build_errors(text) == (
        set(),
        tuple(f"Error: no id {i}" for i in range(n)),
    )


# ---------------------------------------------------------------------------- documented rules
# (contract after the clean-room review: whole-word matching, success rules, log path, LF log)


class TestWholeWordDiagnostics:
    @pytest.mark.parametrize(
        "line",
        [
            "Build complete -- 3 errors, 0 warnings : No download possible",
            "Build complete -- 0 errors, 0 warnings : Ready for download",
            "5 errors found",
            "2 warnings",
            "terrorism and unwarned fatalism",
        ],
    )
    def test_plurals_and_embedded_words_are_not_diagnostics(
        self, fake: FakeC4, setup: dict[str, Path], line: str
    ) -> None:
        fake.stdout = f"{line}\n".encode()
        assert run(setup).diagnostics == ()

    @pytest.mark.parametrize(
        "line",
        [
            "Build complete -- 1 error, 0 warnings",
            "an Error occurred",
            "ERROR: x",
            "(fatal)",
            "fatal.",
            "warning: x",
            "some-warning-here",
            "error",
        ],
    )
    def test_whole_words_are_diagnostics(
        self, fake: FakeC4, setup: dict[str, Path], line: str
    ) -> None:
        fake.stdout = f"{line}\n".encode()
        assert run(setup).diagnostics == (line,)

    def test_a_line_with_one_error_and_plural_warnings_is_a_diagnostic(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        fake.stdout = b"Build complete -- 1 error, 0 warnings\n"
        result = run(setup)
        assert result.diagnostics == ("Build complete -- 1 error, 0 warnings",)
        assert result.success is False

    def test_stdout_then_stderr_each_line_in_order(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        fake.stdout = b"error a\nplain\nwarning b"
        fake.stderr = b"fatal c\n"
        assert run(setup).diagnostics == ("error a", "warning b", "fatal c")

    def test_the_last_stdout_line_without_a_newline_is_kept_apart_from_stderr(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        fake.stdout = b"warning one"
        fake.stderr = b"warning two"
        assert run(setup).diagnostics == ("warning one", "warning two")


class TestSuccessRules:
    def test_exit_0_with_only_a_plural_errors_line_is_a_success(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        fake.stdout = b"Build complete -- 3 errors, 0 warnings : No download possible\n"
        fake.returncode = 0
        result = run(setup)
        assert result.success is True
        assert result.diagnostics == ()

    @pytest.mark.parametrize("code", [1, 2, 5, 255, -1])
    def test_any_non_zero_exit_is_a_failure(
        self, fake: FakeC4, setup: dict[str, Path], code: int
    ) -> None:
        fake.stdout = b"Build complete -- 0 errors, 0 warnings\n"
        fake.returncode = code
        assert run(setup).success is False

    @pytest.mark.parametrize(
        "marker",
        [
            "Build complete -- 0 errors",
            "BUILD COMPLETE -- 0 ERRORS",
            "build complete -- 0 errors, 0 warnings",
        ],
    )
    def test_the_zero_errors_line_is_matched_case_insensitively_anywhere(
        self, fake: FakeC4, setup: dict[str, Path], marker: str
    ) -> None:
        fake.stdout = f"Error: spurious\nxx {marker} yy\nfatal: also\n".encode()
        result = run(setup)
        assert result.success is True
        assert result.diagnostics[0] == "Error: spurious"  # still reported as diagnostics

    def test_only_a_zero_error_count_clears(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        fake.stdout = b"Error: real\nBuild complete -- 10 errors, 0 warnings\n"
        assert run(setup).success is False

    def test_a_zero_errors_line_does_not_make_a_non_zero_exit_a_success(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        fake.stdout = b"Error: x\nBuild complete -- 0 errors\n"
        fake.returncode = 1
        assert run(setup).success is False

    def test_the_future_versions_line_is_a_diagnostic_but_never_an_error(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        line = "Note: error will be reported in future versions"
        fake.stdout = f"{line}\n".encode()
        result = run(setup)
        assert result.diagnostics == (line,)
        assert result.success is True

    def test_fatal_alone_fails_and_warning_alone_does_not(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        fake.stdout = b"warning: only\n"
        assert run(setup).success is True
        fake.popen_args.clear()
        fake.stdout = b"fatal: only\n"
        assert run(setup).success is False


class TestLogPathAndLogLines:
    def test_the_result_log_path_is_the_extended_path(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        result = run(setup)
        assert result.log_path == to_extended_path(setup["log"])

    def test_the_log_has_lf_line_endings_also_on_windows(
        self, fake: FakeC4, setup: dict[str, Path], windows_text_defaults: None
    ) -> None:
        fake.stdout = b"line1\nline2\n"
        fake.stderr = b"err\n"
        run(setup)
        raw = setup["log"].read_bytes()
        assert b"\r" not in raw
        assert b"STDOUT\nline1\nline2" in raw


class TestClassifyDocumentedRules:
    @pytest.mark.parametrize(
        "word", ["errors", "failures", "unknowns", "invalidate", "terror", "prefailed"]
    )
    def test_a_keyword_must_be_a_whole_word(self, word: str) -> None:
        assert classify_mutant_build_errors(f"x {word} y Mut_m_aaaa1111\n") == (set(), ())

    @pytest.mark.parametrize(
        "word", ["ERROR", "Fatal", "EXPECTED", "Not Defined", "UNKNOWN", "Invalid", "Failed"]
    )
    def test_keywords_are_case_insensitive(self, word: str) -> None:
        text = f"a {word} b\nFB_Mut_m_aaaa1111.st\n"
        assert classify_mutant_build_errors(text) == ({"m_aaaa1111"}, ())

    @pytest.mark.parametrize(
        "end",
        ["compile complete", "Build Complete -- 0", "  COMPILATION FAILED: x", "\tbuild complete"],
    )
    def test_end_lines_match_after_spaces_case_insensitively(self, end: str) -> None:
        text = f"Error: x Mut_m_aaaa1111\n{end}\nMut_m_bbbb2222 after\n"
        assert classify_mutant_build_errors(text) == ({"m_aaaa1111"}, ())

    def test_an_end_line_with_a_keyword_starts_no_block(self) -> None:
        text = "Build complete -- 1 error, 0 warnings\nCompilation failed: 00:00:04\n"
        assert classify_mutant_build_errors(text) == (set(), ())

    def test_lines_after_an_end_line_extend_nothing_until_the_next_keyword(self) -> None:
        text = "\n".join(
            [
                "Error: first Mut_m_aaaa1111",
                "Build complete -- 1 error",
                "Mut_m_bbbb2222 stray",
                "more Mut_m_cccc3333",
                "Error: second",
                "Mut_m_dddd4444",
            ]
        )
        assert classify_mutant_build_errors(text) == ({"m_aaaa1111", "m_dddd4444"}, ())

    def test_the_future_versions_line_neither_starts_ends_nor_extends(self) -> None:
        note = "warning: error will be reported in future versions Mut_m_9999aaaa"
        text = f"Error: x\n{note}\nMut_m_aaaa1111 still in the block\n"
        assert classify_mutant_build_errors(text) == ({"m_aaaa1111"}, ())
        assert classify_mutant_build_errors(f"{note}\nMut_m_bbbb2222\n") == (set(), ())

    def test_an_id_followed_by_a_hex_digit_is_no_id(self) -> None:
        mapped, unmapped = classify_mutant_build_errors("Error: Mut_m_0000000ab\n")
        assert mapped == set()
        assert unmapped == ("Error: Mut_m_0000000ab",)

    @pytest.mark.parametrize("tail", [".fb.st", "g", "_x", ")", ",", "-", "G"])
    def test_an_id_followed_by_anything_else_is_an_id(self, tail: str) -> None:
        assert classify_mutant_build_errors(f"Error: FB_Mut_m_0000000a{tail}\n") == (
            {"m_0000000a"},
            (),
        )

    def test_ids_are_matched_case_insensitively_and_lower_cased(self) -> None:
        assert classify_mutant_build_errors("Error: MUT_M_0000000A.x\n") == ({"m_0000000a"}, ())

    def test_a_helper_prefix_before_mut_matches(self) -> None:
        assert classify_mutant_build_errors("Error: GEN_HMut_m_0000000a.fb.st\n") == (
            {"m_0000000a"},
            (),
        )

    def test_an_id_split_by_whitespace_in_the_middle_of_the_prefix(self) -> None:
        text = "Error: x\nFB_Mu\nt_m_0000\n000a.fb.st\n"
        assert classify_mutant_build_errors(text) == ({"m_0000000a"}, ())


# ------------------------------------------------------------------ mutation triage clauses


def log_after_the_command_line(setup: dict[str, Path]) -> str:
    text = setup["log"].read_bytes().decode("utf-8")
    first, _, rest = text.partition("\n")
    assert first.startswith("Command: ")
    return rest


class TestCT1EmptyStreams:
    def test_empty_streams_are_empty_strings_in_the_result(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        result = run(setup)
        assert result.stdout == ""
        assert result.stderr == ""
        assert result.diagnostics == ()

    def test_an_empty_stdout_leaves_its_log_section_empty(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        fake.stderr = b"some stderr"
        fake.returncode = 3
        result = run(setup)
        assert result.stdout == ""
        assert result.stderr == "some stderr"
        assert log_after_the_command_line(setup) == (
            "Exit code: 3\n\nSTDOUT\n\n\nSTDERR\nsome stderr"
        )

    def test_both_streams_empty(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        run(setup)
        assert log_after_the_command_line(setup) == "Exit code: 0\n\nSTDOUT\n\n\nSTDERR\n"

    def test_an_empty_stderr_leaves_its_log_section_empty(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        fake.stdout = b"out text"
        result = run(setup)
        assert result.stderr == ""
        assert result.stdout == "out text"
        assert log_after_the_command_line(setup) == "Exit code: 0\n\nSTDOUT\nout text\n\nSTDERR\n"

    def test_the_streams_are_c4clis_as_decoded(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        fake.stdout = "co♻e\n".encode()
        fake.stderr = "árv\n".encode()
        result = run(setup)
        assert result.stdout == "co♻e\n"
        assert result.stderr == "árv\n"

    def test_the_command_line_is_the_first_log_line(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        run(setup)
        first = setup["log"].read_bytes().decode("utf-8").split("\n")[0]
        assert first.startswith("Command: ")
        assert first[len("Command: ") :].strip()


class TestCT2JoiningStdoutAndStderr:
    def test_stdout_without_a_final_newline_and_an_empty_stderr(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        fake.stdout = b"x.st: error E1"
        assert run(setup).diagnostics == ("x.st: error E1",)

    def test_an_empty_stdout_and_a_stderr_line(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        fake.stderr = b"y.st: warning W1"
        assert run(setup).diagnostics == ("y.st: warning W1",)

    def test_both_non_empty_without_final_newlines_stay_separate_lines(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        fake.stdout = b"x.st: error E1"
        fake.stderr = b"y.st: warning W1"
        assert run(setup).diagnostics == ("x.st: error E1", "y.st: warning W1")

    def test_both_non_empty_with_final_newlines(self, fake: FakeC4, setup: dict[str, Path]) -> None:
        fake.stdout = b"x.st: error E1\n"
        fake.stderr = b"y.st: warning W1\n"
        assert run(setup).diagnostics == ("x.st: error E1", "y.st: warning W1")

    def test_nothing_is_added_when_a_stream_is_empty(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        fake.stdout = b""
        fake.stderr = b""
        assert run(setup).diagnostics == ()
        fake.stdout = b"plain\n"
        assert run(setup).diagnostics == ()

    def test_a_word_split_over_the_end_of_stdout_does_not_join_with_stderr(
        self, fake: FakeC4, setup: dict[str, Path]
    ) -> None:
        fake.stdout = b"fine err"
        fake.stderr = b"or at the start"
        assert run(setup).diagnostics == ()
