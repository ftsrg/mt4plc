"""The test-only ``fake`` platform (plan §3.2). It is never registered in ``PLATFORMS``.

Sources: every ``*.st`` file under the project folder, read into memory. A file may hold several
POUs (``FUNCTION_BLOCK`` / ``FUNCTION`` / ``PROGRAM`` ... ``END_...``). A ``METHOD`` ...
``END_METHOD`` block is a child of the ``FUNCTION_BLOCK`` before it in the file
(``Project.children``) and is never resolved by name. ``VAR_INPUT``, ``VAR_OUTPUT``,
``VAR_IN_OUT`` and ``VAR`` sections declare ``name : TYPE;``. The body is everything after
the last ``END_VAR`` (or after the header) up to the ``END_...`` line. A ``TYPE`` ...
``END_TYPE`` block (whole lines) is a declaration (``Project.declarations``), not a POU.

Tests: a test FB's body holds lines ``TEST <name> CHECKS <var>[, <var>...];``. A line
``BASELINE FAIL;`` makes its unmutated run fail.

Kill rule: a test kills a mutant when the mutant's line mentions one of the test's checked names
(whole word, case-insensitive). A mutant on a line holding ``(* fake: no-compile *)`` does not
compile.

Renderer: one test FB ``TS_<fb>_<plan short id>`` per plan, one test ``Test_<case>`` per plan
case, checking that case's output variables.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from mt4plc.model import (
    CheckRecord,
    MutantResult,
    MutantStatus,
    Position,
    PouInterface,
    PouKind,
    PouSource,
    SourceRef,
    Span,
    Variable,
)
from mt4plc.model.source import line_at
from mt4plc.mutation import MutationMismatch, apply
from mt4plc.plans import Manifest
from mt4plc.platforms.base import (
    AmbiguousName,
    Platform,
    PlatformSettings,
    PreparedRun,
    RenderedTests,
    ResolveError,
    RunResult,
    UnknownName,
    require_check,
)

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from mt4plc.config import Target
    from mt4plc.plans import TestPlan
    from mt4plc.platforms.base import Project, RunPlan, Suite, TestRef

RENDERER = "fake/trivial@1"
NO_COMPILE = "(* fake: no-compile *)"

_HEADER = re.compile(
    r"\s*(FUNCTION_BLOCK|FUNCTION|PROGRAM|METHOD)\s+(\w+)(?:\s*:\s*\w+)?(?:\s+EXTENDS\s+(\w+))?\s*$"
)
_END = re.compile(r"\s*END_(FUNCTION_BLOCK|FUNCTION|PROGRAM|METHOD)\b")
_VAR = re.compile(r"\s*(VAR_INPUT|VAR_OUTPUT|VAR_IN_OUT|VAR)\b")
_END_VAR = re.compile(r"\s*END_VAR\b")
_DECL = re.compile(r"\s*(\w+)\s*:\s*([^;:=]+?)\s*(?::=[^;]*)?;")
_TEST = re.compile(r"\s*TEST\s+(\w+)\s+CHECKS\s*([\w\s,]*);")
_BASELINE_FAIL = re.compile(r"\s*BASELINE\s+FAIL\s*;")
_TYPE_BLOCK = re.compile(r"(?ims)^[ \t]*TYPE\b.*?^[ \t]*END_TYPE\b[^\n]*")


class FakeFormatError(ValueError):
    pass


@dataclass(frozen=True)
class FakePou:
    ref: SourceRef
    kind: PouKind
    extent: Span
    body: Span
    interface: PouInterface


def parse_file(path: str, text: str) -> list[FakePou]:
    lines = [line.removesuffix("\r") for line in text.split("\n")]
    pous: list[FakePou] = []
    owner: str | None = None  # the FUNCTION_BLOCK that METHODs belong to
    index = 0
    while index < len(lines):
        header = _HEADER.match(lines[index])
        if header is None:
            index += 1
            continue
        kind, name, extends = PouKind(header.group(1)), header.group(2), header.group(3)
        sections: dict[str, list[Variable]] = {"VAR_INPUT": [], "VAR_OUTPUT": [], "VAR_IN_OUT": []}
        section: str | None = None
        body_start = index + 1
        end = index + 1
        while end < len(lines) and not _END.match(lines[end]):
            var = _VAR.match(lines[end])
            if section is None and var:
                section = var.group(1)
            elif section is not None and _END_VAR.match(lines[end]):
                section, body_start = None, end + 1
            elif section is not None and (decl := _DECL.match(lines[end])):
                sections.setdefault(section, []).append(Variable(decl.group(1), decl.group(2)))
            end += 1
        if end == len(lines):
            raise FakeFormatError(f"{path}: {name} has no END_{kind}")
        if kind is PouKind.METHOD:
            if owner is None:
                raise FakeFormatError(f"{path}: METHOD {name} is not after a FUNCTION_BLOCK")
            ref = SourceRef(pou=owner, file=path, child=name)
        else:
            owner = name if kind is PouKind.FUNCTION_BLOCK else None
            ref = SourceRef(pou=name, file=path)
        pous.append(
            FakePou(
                ref=ref,
                kind=kind,
                extent=Span(Position(index + 1, 1), Position(end + 1, len(lines[end]) + 1)),
                body=Span(Position(body_start + 1, 1), Position(end + 1, 1)),
                interface=PouInterface(
                    ref=ref,
                    kind=kind,
                    inputs=tuple(sections["VAR_INPUT"]),
                    outputs=tuple(sections["VAR_OUTPUT"]),
                    in_outs=tuple(sections["VAR_IN_OUT"]),
                    extends=extends,
                ),
            )
        )
        index = end + 1
    return pous


class FakeProject:
    def __init__(self, files: dict[str, str]) -> None:
        self.files = dict(files)
        self.pous = [p for path in sorted(self.files) for p in parse_file(path, self.files[path])]

    @classmethod
    def load(cls, root: Path) -> FakeProject:
        if not root.is_dir():
            raise FileNotFoundError(2, "No such project folder", str(root))
        files = {
            p.relative_to(root).as_posix(): p.read_bytes().decode("utf-8")
            for p in sorted(root.rglob("*.st"))
        }
        return cls(files)

    def _find(self, ref: SourceRef) -> FakePou:
        for pou in self.pous:
            if pou.ref == ref:
                return pou
        raise UnknownName(f"{ref.pou} ({ref.file})")

    # ------------------------------------------------------------------ Project protocol
    def resolve(self, name: str) -> SourceRef:
        found = [
            p.ref for p in self.pous if p.ref.child is None and p.ref.pou.upper() == name.upper()
        ]
        if not found:
            raise UnknownName(name)
        if len(found) > 1:
            raise AmbiguousName(name)
        return found[0]

    def read(self, ref: SourceRef) -> PouSource:
        pou = self._find(ref)
        return PouSource(ref, pou.kind, self.files[ref.file], pou.extent, (pou.body,))

    def children(self, ref: SourceRef) -> tuple[SourceRef, ...]:
        self._find(ref)
        if ref.child is not None:
            return ()
        return tuple(p.ref for p in self.pous if p.ref.child is not None and p.ref.pou == ref.pou)

    def interface(self, ref: SourceRef) -> PouInterface:
        return self._find(ref).interface

    def declarations(self) -> tuple[str, ...]:
        return tuple(
            match.group(0)
            for path in sorted(self.files)
            for match in _TYPE_BLOCK.finditer(self.files[path])
        )

    def working_copy(self, dest: Path) -> FakeProject:
        for path, text in self.files.items():
            target = dest / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(text.encode("utf-8"))
        return FakeProject.load(dest)

    def source_hash(self) -> str:
        digest = hashlib.sha256()
        for path in sorted(self.files):
            digest.update(f"{path}\0{self.files[path]}\0".encode())
        return "sha256:" + digest.hexdigest()

    # ------------------------------------------------------------------ fake test semantics
    def with_files(self, extra: dict[str, str]) -> FakeProject:
        return FakeProject({**self.files, **extra})

    def _body_lines(self, test_fb: str) -> list[str]:
        source = self.read(self.resolve(test_fb))
        span = source.body[0]
        return [line_at(source.text, n) for n in range(span.start.line, span.end.line)]

    def tests_of(self, test_fb: str) -> list[tuple[str, tuple[str, ...]]]:
        tests = []
        for line in self._body_lines(test_fb):
            match = _TEST.match(line)
            if match:
                names = tuple(n.strip() for n in match.group(2).split(",") if n.strip())
                tests.append((match.group(1), names))
        return tests

    def baseline_fails(self, test_fb: str) -> bool:
        return any(_BASELINE_FAIL.match(line) for line in self._body_lines(test_fb))


def _fake(project: Project) -> FakeProject:
    if not isinstance(project, FakeProject):
        raise TypeError("the fake platform runs fake projects only")
    return project


def _with_tests(project: FakeProject, tests: TestRef) -> FakeProject:
    if tests.rendered is None:
        return project
    return project.with_files(dict(tests.rendered.files))


def _kills(line: str, names: tuple[str, ...]) -> bool:
    return any(re.search(rf"\b{re.escape(n)}\b", line, re.IGNORECASE) for n in names)


@dataclass(frozen=True)
class FakeSettings(PlatformSettings):
    """``[fake]``: no settings."""


def open_fake_project(path: Path, settings: PlatformSettings) -> Project:
    return FakeProject.load(path)


class FakeRenderer:
    def render(self, plan: TestPlan, target: Target, project: Project) -> RenderedTests:
        test_fb = f"TS_{target.fb}_{plan.short_id}"
        lines = [f"FUNCTION_BLOCK {test_fb}"]
        cases: dict[str, tuple[str, ...]] = {}
        for case in plan.cases:
            outputs = dict.fromkeys(r.var for r in plan.rows_of(case) if r.direction == "o")
            lines.append(f"TEST Test_{case} CHECKS {', '.join(outputs)};")
            cases[case] = (f"{test_fb}.Test_{case}",)
        lines.append("END_FUNCTION_BLOCK")
        path = f"rendered/{test_fb}.st"
        manifest = Manifest(
            plan_id=plan.id,
            renderer=RENDERER,
            test_fb=test_fb,
            cases=cases,
            semantics={"kill_rule": "a test kills a mutant whose line mentions a checked output"},
            files=(path,),
        )
        return RenderedTests(files={path: "\n".join(lines) + "\n"}, manifest=manifest)


class FakeRunner:
    def check(
        self,
        suites: Sequence[Suite],
        project: Project,
        *,
        baseline: bool = True,
        timeout_s: float | None = None,
    ) -> CheckRecord:
        fake = _fake(project)
        for suite in suites:
            fake = _with_tests(fake, suite.tests)
        messages: list[str] = []
        for suite in suites:
            for name in (suite.target.fb, suite.tests.test_fb):
                try:
                    fake.resolve(name)
                except ResolveError as error:
                    messages.append(f"cannot resolve {error}")
        ok = not messages
        baseline_ok = None
        if baseline and ok:
            test_fbs = [suite.tests.test_fb for suite in suites]
            failing = [test_fb for test_fb in test_fbs if fake.baseline_fails(test_fb)]
            baseline_ok = not failing
            messages.extend(f"{test_fb}: the baseline failed" for test_fb in failing)
        return CheckRecord(
            source_hash=project.source_hash(),
            ok=ok,
            baseline_ok=baseline_ok,
            inventory=tuple(sorted(p.ref.pou for p in fake.pous)),
            timings_s={"compile": 0.0, "baseline": 0.0},
            versions={"fake": "1"},
            messages=tuple(messages),
        )

    def prepare(self, run: RunPlan) -> PreparedRun:
        require_check(run)
        copy = _fake(run.project).working_copy(run.workdir)
        for suite in run.suites:
            copy = _with_tests(copy, suite.tests)
        errors: dict[str, str] = {}
        for mutant in run.mutants:
            text = copy.files[mutant.ref.file]
            try:
                apply(text, mutant)
            except MutationMismatch as error:
                errors[mutant.id] = str(error)
                continue
            if NO_COMPILE in line_at(text, mutant.line):
                errors[mutant.id] = f"fake: {mutant.id} does not compile"
        return PreparedRun(run=run, compile_errors=errors, state=copy)

    def execute(self, prepared: PreparedRun) -> RunResult:
        copy = prepared.state
        assert isinstance(copy, FakeProject)
        run = prepared.run
        baseline = {s.tests.test_fb: not copy.baseline_fails(s.tests.test_fb) for s in run.suites}
        results: dict[str, MutantResult] = {}
        for mutant in run.mutants:
            if mutant.id in prepared.compile_errors:
                continue
            line = line_at(copy.files[mutant.ref.file], mutant.line)
            evaluators = run.evaluators[mutant.id]
            killing = tuple(
                f"{test_fb}.{name}"
                for test_fb in evaluators
                for name, checked in copy.tests_of(test_fb)
                if _kills(line, checked)
            )
            status = MutantStatus.DEAD if killing else MutantStatus.LIVE
            results[mutant.id] = MutantResult(status, evaluators, killing)
        return RunResult(baseline=baseline, results=results, timings_s={"execute": 0.0})


FAKE = Platform(
    name="fake",
    settings=FakeSettings,
    open_project=open_fake_project,
    renderer=FakeRenderer(),
    runner=FakeRunner(),
)
