"""Fail on ``# pragma: no cover`` / ``# pragma: no mutate`` without a reason on the same line.

Plan §6.2: a pragma is allowed only with a reason on the same line. The accepted form is the pragma
followed by a separator and a reason, for example::

    x = 1  # pragma: no cover - only reached on Windows
    y = 2  # pragma: no mutate (equivalent: see docs/mutation-exclusions.md #3)

A reason must contain at least ``MIN_REASON_WORDS`` words. Only comments are checked (``tokenize``),
so a pragma inside a string literal is not a pragma.

Usage: ``python tools/check_pragmas.py [PATH ...]`` (files or folders; default: src tests tools).
Exit code 1 when a pragma lacks a reason, 0 otherwise. Standard library only.
"""

from __future__ import annotations

import io
import re
import sys
import tokenize
from dataclasses import dataclass
from pathlib import Path

DEFAULT_ROOTS = ("src", "tests", "tools")
SKIPPED_PARTS = frozenset({"generated", "__pycache__", ".venv", "fixtures"})
MIN_REASON_WORDS = 2
PRAGMA = re.compile(r"pragma:\s*no\s+(?P<kind>cover|mutate)\b(?P<rest>.*)", re.IGNORECASE)
SEPARATORS = " \t-:;,()[]"


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    kind: str

    def __str__(self) -> str:
        return (
            f"{self.path}:{self.line}: '# pragma: no {self.kind}' needs a reason on the same line"
        )


def reason_of(rest: str) -> str:
    """The reason after a pragma: the text after it, minus separators and closing brackets."""
    return rest.strip(SEPARATORS)


def has_reason(rest: str) -> bool:
    words = [w for w in re.split(r"\s+", reason_of(rest)) if re.search(r"[A-Za-z]", w)]
    return len(words) >= MIN_REASON_WORDS


def check_source(text: str, path: str) -> list[Finding]:
    findings: list[Finding] = []
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, SyntaxError):
        # Not valid Python: fall back to checking every line, so nothing slips through.
        for number, line in enumerate(text.splitlines(), start=1):
            findings += _check_comment(line, number, path)
        return findings
    for token in tokens:
        if token.type == tokenize.COMMENT:
            findings += _check_comment(token.string, token.start[0], path)
    return findings


def _check_comment(comment: str, line: int, path: str) -> list[Finding]:
    match = PRAGMA.search(comment)
    if match is None or has_reason(match.group("rest")):
        return []
    return [Finding(path, line, match.group("kind").lower())]


def python_files(roots: list[Path]) -> list[Path]:
    files: list[Path] = []
    for root in roots:
        if root.is_file():
            files.append(root)
            continue
        files.extend(
            p for p in sorted(root.rglob("*.py")) if not SKIPPED_PARTS.intersection(p.parts)
        )
    return files


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    roots = [Path(a) for a in args] or [Path(r) for r in DEFAULT_ROOTS if Path(r).exists()]
    findings: list[Finding] = []
    for path in python_files(roots):
        if path.suffix != ".py":
            continue
        findings += check_source(path.read_text(encoding="utf-8"), path.as_posix())
    for finding in findings:
        print(finding)
    if findings:
        print(f"{len(findings)} pragma(s) without a reason (plan §6.2)")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
