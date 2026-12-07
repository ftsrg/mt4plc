r"""Fail on ``# pragma: no cover`` / ``# pragma: no mutate`` without a reason on the same line.

Plan §6.2: a pragma is allowed only with a reason on the same line. The accepted form is the pragma
followed by a separator and a reason, for example::

    x = 1  # pragma: no cover - only reached on Windows
    y = 2  # pragma: no mutate (equivalent: see docs/mutation-exclusions.md #3)

A reason must contain at least ``MIN_REASON_WORDS`` words. Only comments are checked (``tokenize``),
so a pragma inside a string literal is not a pragma.

Every spelling the tools accept is checked, not only the canonical one:

* coverage.py excludes a line matching ``#\s*(pragma|PRAGMA)[:\s]?\s*(no|NO)\s*(cover|COVER)``
  (its default exclusion), so ``# pragma no cover`` and ``# pragma:nocover`` count;
* mutmut 3 skips a line whose comment contains ``# pragma:`` and ``no mutate`` anywhere, so
  ``# pragma: no branch, no mutate`` counts.

The check matches case-insensitively, so it sees a little more than the tools do. When one comment
holds both pragmas, the reason is the text after the last one.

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
NO_COVER = re.compile(r"#\s*pragma[:\s]?\s*no\s*cover", re.IGNORECASE)
PRAGMA_MARK = re.compile(r"#\s*pragma", re.IGNORECASE)
NO_MUTATE = re.compile(r"no\s*mutate", re.IGNORECASE)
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


def pragmas_in(comment: str) -> tuple[list[str], str]:
    """The pragmas in ``comment`` (``cover``, ``mutate``) and the text after the last of them."""
    found: list[tuple[int, str]] = []
    for match in NO_COVER.finditer(comment):
        found.append((match.end(), "cover"))
    if PRAGMA_MARK.search(comment):
        for match in NO_MUTATE.finditer(comment):
            found.append((match.end(), "mutate"))
    if not found:
        return [], ""
    kinds = sorted({kind for _, kind in found})
    return kinds, comment[max(end for end, _ in found) :]


def _check_comment(comment: str, line: int, path: str) -> list[Finding]:
    kinds, rest = pragmas_in(comment)
    if has_reason(rest):
        return []
    return [Finding(path, line, kind) for kind in kinds]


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
