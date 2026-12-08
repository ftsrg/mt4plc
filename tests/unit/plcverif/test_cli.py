"""plcverif/cli.py against docs/contracts/plcverif.cli.md (clean-room: written from the contract).

Expected values come from the contract (argv order, error messages, log layout) and from the
recorded ``mutant-*.cli.log`` files under tests/fixtures/reference. The process boundary is faked
by replacing ``subprocess.run``: the fake behaves like the real one (text mode decodes the raw
bytes with the requested encoding and error handler, binary mode returns bytes).
"""

from __future__ import annotations

import locale
import re
import subprocess
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from mt4plc.plcverif.cli import PlcverifCli, PlcverifCliError, PlcverifRunResult

if TYPE_CHECKING:
    from collections.abc import Callable

REFERENCE = Path(__file__).resolve().parents[2] / "fixtures" / "reference"

KWARGS: dict[str, Any] = {
    "job_id": "job1",
    "source_files": ["a.scl", "b.scl"],
    "output_dir": "out",
}


def cli(binary: str | Path = "plcverif-clic.exe", **kw: Any) -> PlcverifCli:
    return PlcverifCli(binary, **kw)


# ---------------------------------------------------------------------------------- build_command


def test_build_command_minimal_order() -> None:
    """Contract steps 1-8, 10, 11, 13 (no nusmv_binary, no entry_pou, no extra_args)."""
    argv = cli("C:/tools/plcverif-clic.exe").build_command(**KWARGS)
    assert argv == (
        str(Path("C:/tools/plcverif-clic.exe")),
        "-id=job1",
        "-job=verif",
        "-lf=step7",
        "-job.backend=nusmv",
        "-job.req=pattern",
        f"-output={Path('out')}",
        f"-sourcefiles={{{Path('a.scl')}, {Path('b.scl')}}}",
        "-job.backend.timeout=60",
        "-job.req.pattern_id=pattern-invariant",
        "-job.req.pattern_params.1=instance.outputs_match",
        "-job.reporters={html}",
    )
    assert isinstance(argv, tuple)


def test_build_command_every_option_in_documented_order() -> None:
    argv = cli("plcverif-clic.exe").build_command(
        job_id="j",
        source_files=[Path("x/o.scl"), "x/m.scl", Path("x/test.scl")],
        output_dir=Path("res"),
        backend="spin",
        requirement="pattern",
        nusmv_binary="tools/NuSMV.exe",
        pattern_id="pattern-reachability",
        pattern_params="instance.ok",
        entry_pou="aggr",
        nusmv_timeout=7,
        extra_args=("-x=1", "--flag"),
    )
    assert argv == (
        str(Path("plcverif-clic.exe")),
        "-id=j",
        "-job=verif",
        "-lf=step7",
        "-job.backend=spin",
        "-job.req=pattern",
        f"-output={Path('res')}",
        f"-sourcefiles={{{Path('x/o.scl')}, {Path('x/m.scl')}, {Path('x/test.scl')}}}",
        f"-job.backend.binary_path={Path('tools/NuSMV.exe')}",
        "-job.backend.timeout=7",
        "-job.req.pattern_id=pattern-reachability",
        "-job.req.pattern_params.1=instance.ok",
        "-lf.entry=aggr",
        "-job.reporters={html}",
        "-x=1",
        "--flag",
    )


def test_build_command_non_pattern_requirement_has_no_pattern_arguments() -> None:
    argv = cli().build_command(requirement="assertion", **KWARGS)
    assert "-job.req=assertion" in argv
    assert not any(a.startswith("-job.req.pattern") for a in argv)
    assert argv[-1] == "-job.reporters={html}"
    assert argv[-2] == "-job.backend.timeout=60"


def test_build_command_single_source_file() -> None:
    argv = cli().build_command(job_id="j", source_files=["only.scl"], output_dir="o")
    assert f"-sourcefiles={{{Path('only.scl')}}}" in argv


def test_build_command_paths_are_normalised_through_path() -> None:
    argv = cli().build_command(
        job_id="j",
        source_files=["a/./b//c.scl"],
        output_dir="o/./p/",
        nusmv_binary="n//NuSMV",
    )
    assert f"-output={Path('o/./p/')}" in argv
    assert f"-sourcefiles={{{Path('a/./b//c.scl')}}}" in argv
    assert f"-job.backend.binary_path={Path('n//NuSMV')}" in argv


def test_build_command_extra_args_unchanged_and_last() -> None:
    extra = ["-a b", "", "-job.reporters={html}", "x"]
    argv = cli().build_command(extra_args=extra, entry_pou="aggr", **KWARGS)
    assert argv[-4:] == tuple(extra)
    assert argv[-5] == "-job.reporters={html}"
    assert argv[-6] == "-lf.entry=aggr"


def test_build_command_does_not_touch_the_file_system(tmp_path: Path) -> None:
    out = tmp_path / "not" / "created"
    cli(tmp_path / "missing.exe").build_command(
        job_id="j", source_files=[tmp_path / "nofile.scl"], output_dir=out
    )
    assert not out.exists()
    assert not (tmp_path / "missing.exe").exists()


def test_build_command_does_not_strip_a_padded_job_id() -> None:
    argv = cli().build_command(job_id=" j ", source_files=["a"], output_dir="o")
    assert "-id= j " in argv


@pytest.mark.parametrize("job_id", ["", " ", "\t\n  "])
def test_blank_job_id(job_id: str) -> None:
    with pytest.raises(ValueError, match=r"^PLCverif job ID must not be empty$"):
        cli().build_command(job_id=job_id, source_files=["a"], output_dir="o")


def test_no_source_files() -> None:
    with pytest.raises(ValueError, match=r"^At least one PLCverif source file is required$"):
        cli().build_command(job_id="j", source_files=[], output_dir="o")


@pytest.mark.parametrize("backend", ["", "  "])
def test_blank_backend(backend: str) -> None:
    with pytest.raises(ValueError, match=r"^PLCverif backend must not be empty$"):
        cli().build_command(backend=backend, **KWARGS)


@pytest.mark.parametrize("requirement", ["", " \t"])
def test_blank_requirement(requirement: str) -> None:
    with pytest.raises(ValueError, match=r"^PLCverif requirement must not be empty$"):
        cli().build_command(requirement=requirement, **KWARGS)


@pytest.mark.parametrize("timeout", [0, -1, -60])
def test_non_positive_nusmv_timeout(timeout: int) -> None:
    with pytest.raises(ValueError, match=r"^NuSMV timeout must be greater than zero$"):
        cli().build_command(nusmv_timeout=timeout, **KWARGS)


def test_nusmv_timeout_one_is_accepted() -> None:
    assert "-job.backend.timeout=1" in cli().build_command(nusmv_timeout=1, **KWARGS)


def test_checks_are_made_in_the_documented_order() -> None:
    """job_id, source_files, backend, requirement, nusmv_timeout; first failing check wins."""
    everything_wrong: dict[str, Any] = {
        "job_id": " ",
        "source_files": [],
        "output_dir": "o",
        "backend": "",
        "requirement": "",
        "nusmv_timeout": 0,
    }
    expected = [
        "PLCverif job ID must not be empty",
        "At least one PLCverif source file is required",
        "PLCverif backend must not be empty",
        "PLCverif requirement must not be empty",
        "NuSMV timeout must be greater than zero",
    ]
    for message in expected:
        with pytest.raises(ValueError, match=re.escape(message)):
            cli().build_command(**everything_wrong)
        # fix the check that just fired, so the next one is reached
        if "job ID" in message:
            everything_wrong["job_id"] = "j"
        elif "source file" in message:
            everything_wrong["source_files"] = ["a"]
        elif "backend" in message:
            everything_wrong["backend"] = "nusmv"
        elif "requirement" in message:
            everything_wrong["requirement"] = "pattern"


def test_constructor_defaults_and_attributes() -> None:
    c = PlcverifCli("some/where/plcverif-clic.exe")
    assert c.binary_path == Path("some/where/plcverif-clic.exe")
    assert isinstance(c.binary_path, Path)
    assert c.timeout_seconds == 300
    assert PlcverifCli(Path("x"), timeout_seconds=5).timeout_seconds == 5


_name = st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789_-", min_size=1, max_size=8)


@given(
    job_id=_name,
    sources=st.lists(_name, min_size=1, max_size=4),
    out=_name,
    backend=_name,
    requirement=_name,
    nusmv=st.none() | _name,
    pattern_id=_name,
    params=_name,
    entry=st.none() | _name,
    timeout=st.integers(min_value=1, max_value=10_000),
    extra=st.lists(_name, max_size=3),
)
def test_build_command_structure_invariants(
    job_id: str,
    sources: list[str],
    out: str,
    backend: str,
    requirement: str,
    nusmv: str | None,
    pattern_id: str,
    params: str,
    entry: str | None,
    timeout: int,
    extra: list[str],
) -> None:
    argv = cli("bin").build_command(
        job_id=job_id,
        source_files=sources,
        output_dir=out,
        backend=backend,
        requirement=requirement,
        nusmv_binary=nusmv,
        pattern_id=pattern_id,
        pattern_params=params,
        entry_pou=entry,
        nusmv_timeout=timeout,
        extra_args=extra,
    )
    expected = [
        str(Path("bin")),
        f"-id={job_id}",
        "-job=verif",
        "-lf=step7",
        f"-job.backend={backend}",
        f"-job.req={requirement}",
        f"-output={Path(out)}",
        "-sourcefiles={" + ", ".join(str(Path(s)) for s in sources) + "}",
    ]
    if nusmv is not None:
        expected.append(f"-job.backend.binary_path={Path(nusmv)}")
    expected.append(f"-job.backend.timeout={timeout}")
    if requirement == "pattern":
        expected += [f"-job.req.pattern_id={pattern_id}", f"-job.req.pattern_params.1={params}"]
    if entry is not None:
        expected.append(f"-lf.entry={entry}")
    expected.append("-job.reporters={html}")
    expected += extra
    assert argv == tuple(expected)


# ---------------------------------------------------------------------------------- fake process


class FakeRun:
    """Stands in for ``subprocess.run``; behaves like it for the text/binary modes."""

    def __init__(
        self,
        stdout: bytes = b"",
        stderr: bytes = b"",
        returncode: int = 0,
        *,
        raises: BaseException | None = None,
    ) -> None:
        self.stdout, self.stderr, self.returncode, self.raises = stdout, stderr, returncode, raises
        self.calls: list[tuple[Any, dict[str, Any]]] = []

    def __call__(self, args: Any, **kwargs: Any) -> subprocess.CompletedProcess[Any]:
        self.calls.append((args, kwargs))
        if self.raises is not None:
            raise self.raises
        text = bool(
            kwargs.get("text")
            or kwargs.get("universal_newlines")
            or kwargs.get("encoding")
            or kwargs.get("errors")
        )
        out: Any
        err: Any
        if text:
            encoding = kwargs.get("encoding") or locale.getpreferredencoding(False)
            errors = kwargs.get("errors") or "strict"
            out = self.stdout.decode(encoding, errors)
            err = self.stderr.decode(encoding, errors)
        else:
            out, err = self.stdout, self.stderr
        return subprocess.CompletedProcess(args, self.returncode, out, err)


@pytest.fixture
def binary(tmp_path: Path) -> Path:
    path = tmp_path / "plcverif-clic.exe"
    path.write_bytes(b"")
    return path


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> Callable[..., FakeRun]:
    def install(*args: Any, **kwargs: Any) -> FakeRun:
        run = FakeRun(*args, **kwargs)
        monkeypatch.setattr(subprocess, "run", run)
        return run

    return install


# ---------------------------------------------------------------------------------------- run


def test_run_missing_binary_does_nothing_else(tmp_path: Path, fake: Callable[..., FakeRun]) -> None:
    run = fake()
    missing = tmp_path / "nope.exe"
    out = tmp_path / "out"
    log = tmp_path / "logs" / "x.log"
    with pytest.raises(PlcverifCliError) as err:
        cli(missing).run(job_id="j", source_files=["a"], output_dir=out, log_path=log)
    assert str(err.value) == f"PLCverif CLI not found: {missing}"
    assert isinstance(err.value, RuntimeError)
    assert run.calls == []
    assert not out.exists()
    assert not log.parent.exists()


def test_run_binary_that_is_a_directory_is_not_a_file(
    tmp_path: Path, fake: Callable[..., FakeRun]
) -> None:
    run = fake()
    with pytest.raises(PlcverifCliError, match="PLCverif CLI not found"):
        cli(tmp_path).run(job_id="j", source_files=["a"], output_dir=tmp_path / "o")
    assert run.calls == []


@pytest.mark.parametrize(
    ("override", "message"),
    [
        ({"job_id": ""}, "PLCverif job ID must not be empty"),
        ({"source_files": []}, "At least one PLCverif source file is required"),
        ({"backend": " "}, "PLCverif backend must not be empty"),
        ({"requirement": ""}, "PLCverif requirement must not be empty"),
        ({"nusmv_timeout": 0}, "NuSMV timeout must be greater than zero"),
    ],
)
def test_run_argument_errors_come_after_the_output_dir_and_before_any_process_or_log(
    binary: Path,
    tmp_path: Path,
    fake: Callable[..., FakeRun],
    override: dict[str, Any],
    message: str,
) -> None:
    run = fake()
    out = tmp_path / "made" / "first"
    log = tmp_path / "logs" / "x.log"
    args = {**KWARGS, "output_dir": out, "log_path": log, **override}
    with pytest.raises(ValueError, match=re.escape(message)):
        cli(binary).run(**args)
    assert run.calls == []
    assert out.is_dir()  # step 2 ran before the argv was built (step 3)
    assert not log.exists()
    assert not log.parent.exists()


@pytest.mark.parametrize("override", [{"job_id": ""}, {"source_files": []}, {"nusmv_timeout": 0}])
def test_run_missing_binary_is_reported_before_invalid_arguments(
    tmp_path: Path, fake: Callable[..., FakeRun], override: dict[str, Any]
) -> None:
    run = fake()
    missing = tmp_path / "nope.exe"
    out = tmp_path / "out"
    with pytest.raises(PlcverifCliError, match="PLCverif CLI not found"):
        cli(missing).run(**{**KWARGS, "output_dir": out, **override})
    assert run.calls == []
    assert not out.exists()


def test_run_success(
    binary: Path, tmp_path: Path, fake: Callable[..., FakeRun], monkeypatch: pytest.MonkeyPatch
) -> None:
    run = fake(stdout=b"hello\n", stderr=b"warn\n", returncode=0)
    out = tmp_path / "deep" / "er" / "out"
    result = cli(binary, timeout_seconds=42).run(
        job_id="j", source_files=[tmp_path / "a.scl"], output_dir=out, entry_pou="aggr"
    )
    assert out.is_dir()
    assert isinstance(result, PlcverifRunResult)
    assert result.success is True
    assert result.exit_code == 0
    assert result.stdout == "hello\n"
    assert result.stderr == "warn\n"
    assert result.output_dir == out.resolve()
    assert result.output_dir.is_absolute()
    expected_argv = cli(binary).build_command(
        job_id="j", source_files=[tmp_path / "a.scl"], output_dir=out.resolve(), entry_pou="aggr"
    )
    assert result.command == expected_argv
    assert isinstance(result.command, tuple)
    [(argv, kwargs)] = run.calls
    assert tuple(argv) == expected_argv
    assert kwargs["timeout"] == 42
    assert not kwargs.get("shell", False)


def test_run_calls_subprocess_run_exactly_as_documented(
    binary: Path, tmp_path: Path, fake: Callable[..., FakeRun]
) -> None:
    run = fake()
    result = cli(binary, timeout_seconds=17).run(**{**KWARGS, "output_dir": tmp_path / "o"})
    [(args, kwargs)] = run.calls
    assert tuple(args) == result.command
    assert kwargs == {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": 17,
        "check": False,
    }  # in particular: no shell, no cwd, no env


@pytest.mark.parametrize("code", [1, 2, 255, -9])
def test_run_nonzero_exit_is_not_an_exception(
    binary: Path, tmp_path: Path, fake: Callable[..., FakeRun], code: int
) -> None:
    fake(stdout=b"o", stderr=b"e", returncode=code)
    result = cli(binary).run(**{**KWARGS, "output_dir": tmp_path / "o"})
    assert result.success is False
    assert result.exit_code == code
    assert (result.stdout, result.stderr) == ("o", "e")


def test_run_output_dir_is_resolved_against_the_current_directory(
    binary: Path, tmp_path: Path, fake: Callable[..., FakeRun], monkeypatch: pytest.MonkeyPatch
) -> None:
    fake()
    monkeypatch.chdir(tmp_path)
    result = cli(binary).run(job_id="j", source_files=["a"], output_dir="rel/out")
    assert result.output_dir == (tmp_path / "rel" / "out").resolve()
    assert (tmp_path / "rel" / "out").is_dir()
    assert f"-output={(tmp_path / 'rel' / 'out').resolve()}" in result.command


def test_run_output_dir_expands_the_home_directory(
    binary: Path, tmp_path: Path, fake: Callable[..., FakeRun], monkeypatch: pytest.MonkeyPatch
) -> None:
    fake()
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    result = cli(binary).run(job_id="j", source_files=["a"], output_dir="~/results")
    assert result.output_dir == (home / "results").resolve()
    assert (home / "results").is_dir()


def test_run_existing_output_dir_is_fine(
    binary: Path, tmp_path: Path, fake: Callable[..., FakeRun]
) -> None:
    fake()
    (tmp_path / "o").mkdir()
    result = cli(binary).run(**{**KWARGS, "output_dir": tmp_path / "o"})
    assert result.success


def test_run_decodes_utf8_with_replacement(
    binary: Path, tmp_path: Path, fake: Callable[..., FakeRun]
) -> None:
    fake(stdout="caf\u00e9 \u2713".encode() + b" \xff!", stderr=b"\xc3(", returncode=0)
    result = cli(binary).run(**{**KWARGS, "output_dir": tmp_path / "o"})
    assert result.stdout == "caf\u00e9 \u2713 \ufffd!"
    assert result.stderr == "\ufffd("


def test_run_reports_whatever_extra_args_and_options_it_was_given(
    binary: Path, tmp_path: Path, fake: Callable[..., FakeRun]
) -> None:
    run = fake()
    result = cli(binary).run(
        **{**KWARGS, "output_dir": tmp_path / "o"},
        nusmv_binary="NuSMV.exe",
        nusmv_timeout=9,
        extra_args=["-z"],
    )
    assert "-job.backend.timeout=9" in result.command
    assert f"-job.backend.binary_path={Path('NuSMV.exe')}" in result.command
    assert result.command[-1] == "-z"
    assert tuple(run.calls[0][0]) == result.command


def test_run_result_is_frozen(binary: Path, tmp_path: Path, fake: Callable[..., FakeRun]) -> None:
    fake()
    result = cli(binary).run(**{**KWARGS, "output_dir": tmp_path / "o"})
    with pytest.raises(FrozenInstanceError):
        result.success = False  # type: ignore[misc]


# ------------------------------------------------------------------------------------------ log


def expected_log(argv: tuple[str, ...], code: int, stdout: str, stderr: str) -> str:
    return "\n".join(
        [
            f"Command: {subprocess.list2cmdline(list(argv))}",
            f"Exit code: {code}",
            "",
            "STDOUT",
            stdout,
            "",
            "STDERR",
            stderr,
        ]
    )


def test_run_writes_the_log_in_the_documented_format(
    binary: Path, tmp_path: Path, fake: Callable[..., FakeRun]
) -> None:
    fake(stdout=b"line1\nline2\n", stderr=b"oops", returncode=3)
    log = tmp_path / "logs" / "deeper" / "job.cli.log"
    result = cli(binary).run(
        job_id="j",
        source_files=[tmp_path / "with space" / "a.scl"],
        output_dir=tmp_path / "o",
        log_path=log,
    )
    raw = log.read_bytes()
    assert raw == expected_log(result.command, 3, "line1\nline2\n", "oops").encode()
    assert b"\r" not in raw
    assert not raw.endswith(b"oops\n")  # no trailing newline is added after the stderr text
    # a path with a space is quoted by list2cmdline
    assert b'"' in raw.split(b"\n")[0]


def test_run_log_accepts_a_str_path_and_creates_parents(
    binary: Path, tmp_path: Path, fake: Callable[..., FakeRun]
) -> None:
    fake()
    log = tmp_path / "a" / "b" / "c.log"
    cli(binary).run(**{**KWARGS, "output_dir": tmp_path / "o"}, log_path=str(log))
    assert log.is_file()
    assert log.read_text(encoding="utf-8").splitlines()[1] == "Exit code: 0"


def test_run_log_is_utf8_with_lf_even_under_windows_text_defaults(
    binary: Path, tmp_path: Path, fake: Callable[..., FakeRun], windows_text_defaults: None
) -> None:
    fake(stdout="caf\u00e9 \u2713\r\nx\n".encode(), stderr="\u00fc".encode())
    log = tmp_path / "x.log"
    result = cli(binary).run(**{**KWARGS, "output_dir": tmp_path / "o"}, log_path=log)
    raw = log.read_bytes()
    assert "caf\u00e9 \u2713".encode() in raw
    assert raw.endswith("\u00fc".encode())
    assert b"\r\n" not in raw.replace(b"\xe2\x9c\x93\r\nx", b"")  # only the stdout's own CR
    assert result.stdout.startswith("caf\u00e9 \u2713")


def test_an_existing_log_is_overwritten(
    binary: Path, tmp_path: Path, fake: Callable[..., FakeRun]
) -> None:
    fake(stdout=b"new", stderr=b"")
    log = tmp_path / "job.log"
    log.write_text("OLD OLD OLD " * 100, encoding="utf-8")
    result = cli(binary).run(**{**KWARGS, "output_dir": tmp_path / "o"}, log_path=log)
    assert log.read_bytes() == expected_log(result.command, 0, "new", "").encode()


def test_no_log_is_written_when_not_asked(
    binary: Path, tmp_path: Path, fake: Callable[..., FakeRun]
) -> None:
    fake()
    cli(binary).run(**{**KWARGS, "output_dir": tmp_path / "o"})
    assert sorted(p.name for p in tmp_path.iterdir()) == ["o", binary.name]


@pytest.mark.parametrize(
    "fixture_log",
    sorted(REFERENCE.glob("R1*/plcverif/*/mutant-*.cli.log"))[:6]
    + sorted(REFERENCE.glob("R[23]*/plcverif/*/mutant-*.cli.log")),
    ids=lambda p: f"{p.parents[2].name}-{p.name}",
)
def test_log_format_equals_the_recorded_logs_below_the_command_line(
    fixture_log: Path, binary: Path, tmp_path: Path, fake: Callable[..., FakeRun]
) -> None:
    """The recorded logs (written by the old tool) have the same layout (contract step 4)."""
    recorded = fixture_log.read_bytes().decode("utf-8")
    first, second, rest = recorded.split("\n", 2)
    assert first.startswith("Command: ")
    code = int(second.removeprefix("Exit code: "))
    head, _, tail = rest.partition("\nSTDOUT\n")
    assert head == ""
    stdout, sep, stderr = tail.partition("\n\nSTDERR\n")
    assert sep
    fake(stdout=stdout.encode(), stderr=stderr.encode(), returncode=code)
    log = tmp_path / "again.log"
    cli(binary).run(**{**KWARGS, "output_dir": tmp_path / "o"}, log_path=log)
    written = log.read_text(encoding="utf-8")
    assert written.split("\n", 1)[1] == recorded.split("\n", 1)[1]


def test_recorded_r1_command_line_order_matches_build_command() -> None:
    """The ``Arguments:`` line in a recorded R1 log shows the real argument order."""
    log = next(REFERENCE.glob("R1_g4ltl_ex4/plcverif/*/mutant-*.cli.log"))
    text = log.read_text(encoding="utf-8")
    [line] = [x for x in text.splitlines() if x.startswith("Arguments: ")]
    tokens = line.removeprefix("Arguments: ").split("  ")
    by_prefix = {t.split("=", 1)[0]: t.split("=", 1)[1] for t in tokens}
    sources = by_prefix["-sourcefiles"].strip("{}").split(", ")
    argv = PlcverifCli("plcverif-clic.exe").build_command(
        job_id=by_prefix["-id"],
        source_files=sources,
        output_dir=by_prefix["-output"],
        nusmv_binary=by_prefix["-job.backend.binary_path"],
        nusmv_timeout=int(by_prefix["-job.backend.timeout"]),
        pattern_id=by_prefix["-job.req.pattern_id"],
        pattern_params=by_prefix["-job.req.pattern_params.1"],
        entry_pou=by_prefix["-lf.entry"],
    )
    assert list(argv[1:]) == tokens
    assert len(sources) == 3


def test_recorded_r1_logs_all_exited_with_zero() -> None:
    logs = sorted(REFERENCE.glob("R1_g4ltl_ex4/plcverif/*/mutant-*.cli.log"))
    assert len(logs) == 55
    assert all(log.read_text(encoding="utf-8").splitlines()[1] == "Exit code: 0" for log in logs)


# ------------------------------------------------------------------------------------ timeouts


@pytest.mark.parametrize(
    ("partial_out", "partial_err", "text_out", "text_err"),
    [
        (b"par\xc3\xa9tial \xff", b"err\xc3(", "par\u00e9tial \ufffd", "err\ufffd("),  # bytes
        ("already text", "err text", "already text", "err text"),  # str
        (None, None, "", ""),  # nothing captured
    ],
)
def test_run_timeout_writes_a_log_and_raises(
    binary: Path,
    tmp_path: Path,
    fake: Callable[..., FakeRun],
    partial_out: Any,
    partial_err: Any,
    text_out: str,
    text_err: str,
) -> None:
    exc = subprocess.TimeoutExpired(cmd=["x"], timeout=5, output=partial_out, stderr=partial_err)
    run = fake(raises=exc)
    log = tmp_path / "t" / "timeout.log"
    out = tmp_path / "o"
    with pytest.raises(PlcverifCliError) as err:
        cli(binary, timeout_seconds=5).run(
            job_id="j", source_files=["a.scl"], output_dir=out, log_path=log
        )
    assert str(err.value) == "PLCverif job timed out after 5 seconds"
    assert out.is_dir()
    argv = tuple(run.calls[0][0])
    lines = log.read_text(encoding="utf-8").split("\n")
    assert lines[0] == f"Command: {subprocess.list2cmdline(list(argv))}"
    assert lines[1] == "Timed out after 5 seconds"
    assert lines[2:5] == ["", "STDOUT", *text_out.split("\n")][:3]
    full = "\n".join(lines)
    assert full == (
        f"Command: {subprocess.list2cmdline(list(argv))}\nTimed out after 5 seconds\n\n"
        f"STDOUT\n{text_out}\n\nSTDERR\n{text_err}"
    )


def test_run_timeout_without_log_path_still_raises(
    binary: Path, tmp_path: Path, fake: Callable[..., FakeRun]
) -> None:
    fake(raises=subprocess.TimeoutExpired(cmd=["x"], timeout=1))
    with pytest.raises(PlcverifCliError, match=r"^PLCverif job timed out after 300 seconds$"):
        cli(binary).run(**{**KWARGS, "output_dir": tmp_path / "o"})


# ----------------------------------------------------------------------------------- OSError


def test_run_os_error_is_wrapped_and_no_log_is_written(
    binary: Path, tmp_path: Path, fake: Callable[..., FakeRun]
) -> None:
    fake(raises=OSError("[WinError 193] not a valid application"))
    log = tmp_path / "logs" / "x.log"
    with pytest.raises(PlcverifCliError) as err:
        cli(binary).run(**{**KWARGS, "output_dir": tmp_path / "o"}, log_path=log)
    assert str(err.value) == "Unable to start PLCverif CLI: [WinError 193] not a valid application"
    assert not log.exists()


def test_run_permission_error_is_also_an_os_error(
    binary: Path, tmp_path: Path, fake: Callable[..., FakeRun]
) -> None:
    fake(raises=PermissionError("denied"))
    with pytest.raises(PlcverifCliError, match=r"^Unable to start PLCverif CLI: denied$"):
        cli(binary).run(**{**KWARGS, "output_dir": tmp_path / "o"})


# --------------------------------------------------------------------- a real process, no PLCverif


def test_run_really_starts_a_process_without_a_shell(tmp_path: Path) -> None:
    """The first argv entry is the binary itself: a file that is not executable fails to start.

    (A zero-byte file is not an executable image on any platform, so the OS refuses to start it.)
    """
    not_executable = tmp_path / "plcverif-clic.exe"
    not_executable.write_bytes(b"")
    with pytest.raises(PlcverifCliError, match=r"^Unable to start PLCverif CLI: "):
        cli(not_executable).run(**{**KWARGS, "output_dir": tmp_path / "o"})


# ---------------------------------------------------------- clauses from the mutation triage


def test_cli_t1_run_passes_pattern_id_and_params_to_the_process(
    binary: Path, tmp_path: Path, fake: Callable[..., FakeRun]
) -> None:
    run = fake()
    result = cli(binary).run(
        **{**KWARGS, "output_dir": tmp_path / "o"},
        pattern_id="pattern-x",
        pattern_params="instance.y",
    )
    [(argv, _)] = run.calls
    assert "-job.req.pattern_id=pattern-x" in argv
    assert "-job.req.pattern_params.1=instance.y" in argv
    assert "-job.req.pattern_id=pattern-invariant" not in argv
    assert result.command == tuple(argv)


def test_cli_t1_every_keyword_but_log_path_reaches_build_command(
    binary: Path, tmp_path: Path, fake: Callable[..., FakeRun]
) -> None:
    run = fake()
    out = tmp_path / "o"
    result = cli(binary).run(
        job_id="jj",
        source_files=["s1.scl", Path("s2.scl")],
        output_dir=out,
        backend="spin",
        requirement="pattern",
        nusmv_binary="tools/NuSMV.exe",
        pattern_id="p-id",
        pattern_params="p.params",
        entry_pou="entry",
        nusmv_timeout=11,
        extra_args=["--extra"],
        log_path=tmp_path / "x.log",
    )
    expected = cli(binary).build_command(
        job_id="jj",
        source_files=["s1.scl", Path("s2.scl")],
        output_dir=out.resolve(),
        backend="spin",
        requirement="pattern",
        nusmv_binary="tools/NuSMV.exe",
        pattern_id="p-id",
        pattern_params="p.params",
        entry_pou="entry",
        nusmv_timeout=11,
        extra_args=["--extra"],
    )
    assert tuple(run.calls[0][0]) == expected == result.command


def test_cli_t1_a_non_pattern_requirement_passes_through_run(
    binary: Path, tmp_path: Path, fake: Callable[..., FakeRun]
) -> None:
    run = fake()
    cli(binary).run(**{**KWARGS, "output_dir": tmp_path / "o"}, requirement="assertion")
    argv = tuple(run.calls[0][0])
    assert "-job.req=assertion" in argv
    assert not any(a.startswith("-job.req.pattern") for a in argv)


@pytest.mark.parametrize("partial", ["xé\n", "xé\n".encode()])
def test_cli_t2_timeout_log_creates_parents_and_is_utf8_with_lf(
    binary: Path,
    tmp_path: Path,
    fake: Callable[..., FakeRun],
    windows_text_defaults: None,
    partial: str | bytes,
) -> None:
    fake(raises=subprocess.TimeoutExpired(cmd=["x"], timeout=3, output=partial, stderr=None))
    log = tmp_path / "a" / "b" / "job.cli.log"
    with pytest.raises(PlcverifCliError, match="timed out after 3 seconds"):
        cli(binary, timeout_seconds=3).run(**{**KWARGS, "output_dir": tmp_path / "o"}, log_path=log)
    raw = log.read_bytes()
    assert b"x\xc3\xa9\n" in raw
    assert b"\r" not in raw
    assert raw.endswith(b"STDERR\n")  # empty stderr, no trailing newline added after it
    assert raw.split(b"\n")[1] == b"Timed out after 3 seconds"


def test_cli_t2_timeout_log_into_an_existing_parent_folder_is_fine(
    binary: Path, tmp_path: Path, fake: Callable[..., FakeRun]
) -> None:
    fake(raises=subprocess.TimeoutExpired(cmd=["x"], timeout=1))
    (tmp_path / "logs").mkdir()
    log = tmp_path / "logs" / "t.log"
    with pytest.raises(PlcverifCliError, match="timed out"):
        cli(binary, timeout_seconds=1).run(
            **{**KWARGS, "output_dir": tmp_path / "o"}, log_path=str(log)
        )
    assert log.read_text(encoding="utf-8").splitlines()[1] == "Timed out after 1 seconds"


@pytest.mark.parametrize(("stdout", "stderr"), [(None, None), (None, "err"), ("out", None)])
def test_cli_t3_none_stdout_or_stderr_counts_as_empty(
    binary: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stdout: str | None,
    stderr: str | None,
) -> None:
    def run(args: Any, **kwargs: Any) -> subprocess.CompletedProcess[Any]:
        return subprocess.CompletedProcess(args, 0, stdout, stderr)

    monkeypatch.setattr(subprocess, "run", run)
    log = tmp_path / "x.log"
    result = cli(binary).run(**{**KWARGS, "output_dir": tmp_path / "o"}, log_path=log)
    assert result.stdout == (stdout or "")
    assert result.stderr == (stderr or "")
    assert log.read_text(encoding="utf-8") == expected_log(
        result.command, 0, stdout or "", stderr or ""
    )
