"""Script engine, contract S-U10: each `_Drain` reader closes its stream when it ends.

Written by the clean-room tester from docs/contracts/codesys-scriptengine.md only. The children
are Python processes, so the tests run the same on Windows and on POSIX. The tests never close
the streams themselves and never call `wait` or `communicate` after `collect` (the child is
waited for before `collect`, as in S-T6, so that `collect` has all its output).
"""

from __future__ import annotations

import subprocess
import sys
import textwrap
import time
from pathlib import Path
from typing import Any

import pytest

from mt4plc.platforms.codesys import scriptengine
from tests.unit.platforms.codesys.test_scriptengine_drain_text import (
    SAME_PACKAGE_CHECK,
    _child_environment,
)
from tests.unit.platforms.codesys.test_scriptengine_triage import _spawn

GRANDCHILD_SECONDS = 4

# The child starts a grandchild that inherits both pipes and lives GRANDCHILD_SECONDS; at its end
# the grandchild writes the file named by sys.argv[1]. The child writes some output and exits.
CHILD_WITH_GRANDCHILD = (
    "import subprocess, sys\n"
    "grandchild_code = (\n"
    "    'import sys, time\\n'\n"
    f"    'time.sleep({GRANDCHILD_SECONDS})\\n'\n"
    '    \'open(sys.argv[1], "w").write("done")\\n\'\n'
    ")\n"
    "subprocess.Popen([sys.executable, '-c', grandchild_code, sys.argv[1]])\n"
    "sys.stdout.write('child-out'); sys.stdout.flush()\n"
    "sys.stderr.write('child-err'); sys.stderr.flush()\n"
)


@pytest.fixture(autouse=True)
def _short_join(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(scriptengine._Drain, "JOIN_SECONDS", 0.5)


def _wait_for(condition: Any, seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.05)
    return bool(condition())


class TestNoGrandchild:
    def test_both_streams_are_closed_when_collect_returns(self) -> None:
        # Contract S-U10 item 2.
        process = _spawn(
            "import sys\nsys.stdout.write('out'); sys.stderr.write('err')\n",
        )
        drain = scriptengine._Drain(process)
        process.wait(timeout=60)
        assert drain.collect() == ("out", "err")
        assert process.stdout is not None
        assert process.stderr is not None
        assert process.stdout.closed is True
        assert process.stderr.closed is True

    def test_also_for_a_child_with_no_output(self) -> None:
        # Contract S-U10 item 2: an empty stream is closed as well.
        process = _spawn("pass\n")
        drain = scriptengine._Drain(process)
        process.wait(timeout=60)
        assert drain.collect() == ("", "")
        assert process.stdout is not None
        assert process.stderr is not None
        assert process.stdout.closed is True
        assert process.stderr.closed is True

    def test_also_for_output_over_one_read(self) -> None:
        # Contract S-U10 item 2 with S-T6 (more than 8192 characters).
        process = _spawn(
            "import sys\nsys.stdout.write('a' * 30000); sys.stderr.write('b' * 20000)\n",
        )
        drain = scriptengine._Drain(process)
        process.wait(timeout=60)
        assert drain.collect() == ("a" * 30000, "b" * 20000)
        assert process.stdout is not None
        assert process.stderr is not None
        assert process.stdout.closed is True
        assert process.stderr.closed is True


class TestGrandchildHoldsThePipes:
    def test_collect_returns_early_and_the_readers_close_the_streams_when_the_grandchild_ends(
        self, tmp_path: Path
    ) -> None:
        # Contract S-U10 items 1 and 3.
        done = tmp_path / "grandchild-done.txt"
        process = _spawn(CHILD_WITH_GRANDCHILD, str(done))
        drain = scriptengine._Drain(process)
        process.wait(timeout=60)
        assert process.stdout is not None
        assert process.stderr is not None

        assert drain.collect() == ("child-out", "child-err")

        # `collect` returned while the grandchild still ran, with what was read so far; it did not
        # close the streams itself (the readers are still blocked in them).
        closed_at_return = (process.stdout.closed, process.stderr.closed)
        still_running = not done.exists()
        assert still_running
        assert closed_at_return == (False, False)

        # Nothing here closes the streams: the readers do, within a few seconds of the end.
        assert _wait_for(done.exists, GRANDCHILD_SECONDS + 30)
        assert _wait_for(lambda: process.stdout.closed and process.stderr.closed, 10)
        assert process.stdout.closed is True
        assert process.stderr.closed is True


class _FailingStream:
    """A stream whose every read fails; it records `close`."""

    encoding = "utf-8"
    errors = "strict"

    def __init__(self) -> None:
        self.close_calls = 0
        self.is_closed = False

    @property
    def buffer(self) -> _FailingStream:
        return self

    @property
    def closed(self) -> bool:
        return self.is_closed

    def close(self) -> None:
        self.close_calls += 1
        self.is_closed = True

    def fileno(self) -> int:
        raise OSError("the pipe is broken")

    def _fail(self, *args: Any, **kwargs: Any) -> Any:
        raise OSError("the pipe is broken")

    read = read1 = readline = readinto = readinto1 = _fail

    def __iter__(self) -> Any:
        raise OSError("the pipe is broken")


class _FakeProcess:
    def __init__(self) -> None:
        self.stdout = _FailingStream()
        self.stderr = _FailingStream()
        self.returncode = 0

    def wait(self, timeout: float | None = None) -> int:
        return 0

    def poll(self) -> int:
        return 0


class TestReadingFails:
    @pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
    def test_the_reader_closes_its_stream_when_reading_fails(self) -> None:
        # Contract S-U10 item 1: "also when reading fails". What `collect` returns for a failed
        # read is not specified, so it may return or raise here; only the closing is checked.
        process = _FakeProcess()
        try:
            drain = scriptengine._Drain(process)  # type: ignore[arg-type]
            drain.collect()
        except OSError:
            pass
        assert _wait_for(lambda: process.stdout.closed and process.stderr.closed, 10)
        assert process.stdout.close_calls >= 1
        assert process.stderr.close_calls >= 1


# A separate Python process, as in S-T10 (contract S-U9: it imports the same package files as the
# test process). Arguments: 1 the file the grandchild writes at its end, 2 the report file,
# 3 the scriptengine file the test process imports (checked first by SAME_PACKAGE_CHECK).
HARNESS = textwrap.dedent(
    f"""
    import gc, os, subprocess, sys, time
    from mt4plc.platforms.codesys import scriptengine

    unraisable = []
    sys.unraisablehook = lambda arguments: unraisable.append(
        (str(arguments.exc_type), str(arguments.exc_value), repr(arguments.object))
    )
    scriptengine._Drain.JOIN_SECONDS = 0.5
    grandchild_code = (
        "import sys, time\\n"
        "time.sleep({GRANDCHILD_SECONDS})\\n"
        "open(sys.argv[1], 'w').write('done')\\n"
    )
    child_code = (
        "import subprocess, sys\\n"
        "subprocess.Popen([sys.executable, '-c', sys.argv[2], sys.argv[1]])\\n"
        "sys.stdout.write('o'); sys.stdout.flush()\\n"
        "sys.stderr.write('e'); sys.stderr.flush()\\n"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", child_code, sys.argv[1], grandchild_code],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    drain = scriptengine._Drain(process)
    process.wait(timeout=60)
    assert drain.collect() == ("o", "e")
    assert not os.path.exists(sys.argv[1]), "collect returned only after the grandchild ended"
    deadline = time.time() + 40
    while not os.path.exists(sys.argv[1]) and time.time() < deadline:
        time.sleep(0.05)
    assert os.path.exists(sys.argv[1]), "the grandchild never ended"
    time.sleep(2)  # the readers end and close their streams
    states = (process.stdout.closed, process.stderr.closed)
    del drain, process
    gc.collect()
    gc.collect()
    open(sys.argv[2], "w").write(repr((states, unraisable)))
    """
)


def test_no_resource_warning_escapes_after_a_timeout(tmp_path: Path) -> None:
    # Contract S-U10 item 4: the child collects with a grandchild holding the pipes, waits until
    # the grandchild ended, drops its references, runs gc.collect() and exits 0 with no
    # ResourceWarning (run with -W error::ResourceWarning) and nothing for sys.unraisablehook.
    done = tmp_path / "grandchild-done.txt"
    report = tmp_path / "report.txt"
    result = subprocess.run(
        [
            sys.executable,
            "-W",
            "error::ResourceWarning",
            "-c",
            SAME_PACKAGE_CHECK + HARNESS,
            str(done),
            str(report),
            scriptengine.__file__,
        ],
        cwd=tmp_path,  # no `mt4plc` folder here that could shadow the package
        env=_child_environment(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "ResourceWarning" not in result.stderr
    assert "Exception ignored" not in result.stderr
    assert report.read_text(encoding="utf-8") == "((True, True), [])"
