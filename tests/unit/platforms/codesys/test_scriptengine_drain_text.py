"""Script engine, contracts S-T8, S-T9, S-T10: `_Drain` newlines, end of stream, daemon readers.

Written by the clean-room tester from docs/contracts/codesys-scriptengine.md only. The children
are Python processes that write exact bytes to the binary streams, so the tests run the same on
Windows and on POSIX.
"""

from __future__ import annotations

import subprocess
import sys
import textwrap
import time
from pathlib import Path

from mt4plc.platforms.codesys import scriptengine
from tests.unit.platforms.codesys.test_scriptengine_triage import _kill_pid, _spawn

REPO_ROOT = Path(__file__).resolve().parents[4]


def _collect(code: str) -> tuple[str, str]:
    process = _spawn(code)
    drain = scriptengine._Drain(process)
    process.wait(timeout=60)
    return drain.collect()


def _chunks_script(out_chunks: list[bytes], err_chunks: list[bytes]) -> str:
    return (
        "import sys, time\n"
        "out, err = sys.stdout.buffer, sys.stderr.buffer\n"
        f"for part in {out_chunks!r}:\n"
        "    out.write(part); out.flush(); time.sleep(0.3)\n"
        f"for part in {err_chunks!r}:\n"
        "    err.write(part); err.flush(); time.sleep(0.3)\n"
    )


class TestUniversalNewlines:
    def test_crlf_and_lone_cr_come_out_as_lf(self) -> None:
        # Contract S-T8, within one chunk.
        stdout, stderr = _collect(
            _chunks_script([b"a\r\nb\rc\nd"], [b"x\r\ny\rz"]),
        )
        assert stdout == "a\nb\nc\nd"
        assert stderr == "x\ny\nz"

    def test_cr_at_the_end_of_one_chunk_and_lf_at_the_start_of_the_next(self) -> None:
        # Contract S-T8: the split `\r` | `\n` is one newline, not two.
        stdout, stderr = _collect(
            _chunks_script([b"one\r", b"\ntwo\r", b"\r\nthree"], [b"e1\r", b"\ne2"]),
        )
        assert stdout == "one\ntwo\n\nthree"
        assert stderr == "e1\ne2"

    def test_cr_at_the_end_of_a_chunk_followed_by_other_text(self) -> None:
        # Contract S-T8: a lone `\r` split from the following text is still one newline.
        stdout, _ = _collect(_chunks_script([b"p\r", b"q"], []))
        assert stdout == "p\nq"


class TestEndOfStream:
    def test_output_ending_with_a_lone_cr_ends_with_lf(self) -> None:
        # Contract S-T9.
        stdout, stderr = _collect(_chunks_script([b"abc\r"], [b"def\r"]))
        assert stdout == "abc\n"
        assert stderr == "def\n"

    def test_output_that_is_only_a_cr(self) -> None:
        # Contract S-T9: the last character is not lost.
        stdout, _ = _collect(_chunks_script([b"\r"], []))
        assert stdout == "\n"

    def test_cr_in_a_later_chunk_at_the_end(self) -> None:
        # Contract S-T9 (and S-T8): earlier text kept, final `\r` becomes `\n`.
        stdout, _ = _collect(_chunks_script([b"first\n", b"last\r"], []))
        assert stdout == "first\nlast\n"


HARNESS = textwrap.dedent(
    """
    import subprocess, sys
    from mt4plc.platforms.codesys import scriptengine

    scriptengine._Drain.JOIN_SECONDS = 0.5
    child_code = (
        "import subprocess, sys\\n"
        "g = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(25)'])\\n"
        "open(sys.argv[1], 'w').write(str(g.pid))\\n"
        "sys.stdout.write('o'); sys.stdout.flush()\\n"
        "sys.stderr.write('e'); sys.stderr.flush()\\n"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", child_code, sys.argv[1]],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    drain = scriptengine._Drain(process)
    process.wait(timeout=60)
    assert drain.collect() == ("o", "e")
    import time
    open(sys.argv[2], "w").write(repr(time.time()))
    """
)


def test_reader_threads_do_not_keep_python_alive(tmp_path: Path) -> None:
    # Contract S-T10: readers are daemon threads; the process exits without waiting for the
    # grandchild (25 s) that holds the pipes.
    pid_file = tmp_path / "grandchild.pid"
    done_file = tmp_path / "main-code-done.txt"
    try:
        result = subprocess.run(
            [sys.executable, "-c", HARNESS, str(pid_file), str(done_file)],
            cwd=REPO_ROOT,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            timeout=20,
            check=False,
        )
        exited = time.time()
        assert result.returncode == 0, result.stderr
        # Time from the end of the main code to the process exit (process start-up on a slow
        # machine is not part of the clause).
        assert exited - float(done_file.read_text(encoding="utf-8")) < 8
    finally:
        if pid_file.exists():
            _kill_pid(int(pid_file.read_text(encoding="utf-8")))
