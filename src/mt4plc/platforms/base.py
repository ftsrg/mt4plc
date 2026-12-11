"""Platforms: the extension point (plan §3.2).

A platform fixes the source format (:class:`Project`), the test-code rendering
(:class:`TestRenderer`) and the execution (:class:`Runner`). Everything else (candidate finding,
operators, mutant identity, ``apply``, plans, PLCverif, session, reports, CLI) is shared.

Adaptations of the §3.2 sketch, each needed to make the types concrete:

* ``Runner.check`` takes ``baseline`` (keyword, default ``True``) for ``check --no-baseline``.
* ``Runner.check`` takes the :class:`Suite` of every target at once (phase 4b, author decision
  2026-12-10): one check builds one harness with every target's baseline suite and runs it once,
  as a run does (plan §3.3a); the record holds the result of every suite.
* ``TestRef`` names the test FB a check or run uses: the user's own (in the project) or one
  rendered from a plan (:class:`RenderedTests`, never written into the user's sources).
* ``RunPlan`` carries the check record, so every runner can refuse ``prepare`` without a valid
  check (:func:`require_check`; contract-tested).
* ``PLATFORMS`` is a read-only ``Mapping`` that imports each platform package on first use, so
  that this module never imports a platform package (no import cycle; import-linter rule).
* ``PlatformSettings`` is a frozen-dataclass base; ``mt4plc.config`` fills it from the
  ``[<platform>]`` table by field name and type.
* ``Project.children`` (phase 2, provisional): the sources that belong to a POU but live apart
  from it, such as the METHODs and PROPERTYs of a CODESYS 4 function block. They are mutated with
  the POU (plan §5.0, R6) and read with ``Project.read``.
* ``Platform.validate_target`` (phase 2, provisional): the platform's own part of config rule 3
  (plan §3.1; on ``codesys`` the test FB extends ``FB_TestSuite`` and declares exactly one
  instance of ``fb``). It raises ``ConfigError``; the default checks nothing.
* ``Project.declarations`` (phase 5, provisional): the texts of the source objects that are not
  POUs (data types, global variables), which PLCverif needs next to the POUs it analyses.
* ``Platform.refuse_unsupported`` (phase 4b code review, provisional): raises
  ``PlatformNotSupported`` for a project the platform can read but not yet check, run or verify
  (on ``codesys``: GVLs and non-alias DUTs, which the CODESYS 3.5 build does not carry yet).
  ``verify`` calls it; the default refuses nothing.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from mt4plc.errors import UsageError

if TYPE_CHECKING:
    from mt4plc.config.schema import Target
    from mt4plc.model import CheckRecord, Mutant, MutantResult, PouInterface, PouSource, SourceRef
    from mt4plc.plans import Manifest, TestPlan


class ResolveError(LookupError):
    """A name does not resolve to exactly one object in the project."""


class UnknownName(ResolveError):
    pass


class AmbiguousName(ResolveError):
    pass


class CheckRequired(UsageError):
    """Mutation work was asked for without a valid check of the current sources (plan §3.3)."""


@dataclass(frozen=True)
class PlatformSettings:
    """Base of the ``[<platform>]`` settings schema; subclasses add fields (str/int/float/bool)."""


class Project(Protocol):
    def resolve(self, name: str) -> SourceRef:
        """Exactly-one, case-insensitive lookup.

        Raises :class:`UnknownName` or :class:`AmbiguousName`.
        """
        ...

    def read(self, ref: SourceRef) -> PouSource:
        """Text and body spans, with absolute 1-based positions."""
        ...

    def children(self, ref: SourceRef) -> tuple[SourceRef, ...]:
        """The parts of the POU ``ref`` that are separate sources (METHODs, PROPERTYs), in order.

        Each child has ``pou == ref.pou`` and a ``child`` name; the POU's mutants include theirs.
        Raises :class:`UnknownName` for a ``ref`` that is not a POU of the project.
        """
        ...

    def interface(self, ref: SourceRef) -> PouInterface:
        """Inputs and outputs (for renderers and checks)."""
        ...

    def declarations(self) -> tuple[str, ...]:
        """The texts of the source objects that are neither POUs nor their children.

        Data types (``TYPE`` ... ``END_TYPE``), global variable lists and the like, in a stable
        order. PLCverif needs them next to the POUs it analyses (phase 5, provisional).
        """
        ...

    def working_copy(self, dest: Path) -> Project:
        """A copy under ``dest``; the user's sources are never written."""
        ...

    def source_hash(self) -> str:
        """Hash of the whole project, because it is compiled as a whole."""
        ...


@dataclass(frozen=True)
class RenderedTests:
    """Tests rendered from a plan: files (project-relative path -> text) plus the manifest."""

    __test__ = False  # not a pytest test class

    files: Mapping[str, str]
    manifest: Manifest


@dataclass(frozen=True)
class TestRef:
    """The test FB a target is checked and run with."""

    __test__ = False  # not a pytest test class

    test_fb: str
    rendered: RenderedTests | None = None


class TestRenderer(Protocol):
    def render(self, plan: TestPlan, target: Target, project: Project) -> RenderedTests:
        """Plan -> test code in this platform's format, plus the manifest."""
        ...


@dataclass(frozen=True)
class Suite:
    """One target involved in a run, with the tests that evaluate its mutants."""

    target: Target
    tests: TestRef


@dataclass(frozen=True)
class RunPlan:
    """What one run evaluates (plan §3.3a): one harness, one build, one execution."""

    project: Project
    workdir: Path
    check: CheckRecord | None
    suites: tuple[Suite, ...]
    mutants: tuple[Mutant, ...]
    evaluators: Mapping[str, tuple[str, ...]]  # mutant id -> test FBs that evaluate it
    timeout_s: float | None = None


@dataclass(frozen=True)
class PreparedRun:
    """A built run.

    ``compile_errors`` maps mutant ids to diagnostics; ``state`` is private to the platform.
    """

    run: RunPlan
    compile_errors: Mapping[str, str] = field(default_factory=dict)
    state: object = None


@dataclass(frozen=True)
class RunResult:
    baseline: Mapping[str, bool]  # test FB -> passed unmutated
    results: Mapping[str, MutantResult]  # mutant id -> verdict (compile errors not included)
    timings_s: Mapping[str, float] = field(default_factory=dict)


class Runner(Protocol):
    def check(
        self,
        suites: Sequence[Suite],
        project: Project,
        *,
        baseline: bool = True,
        timeout_s: float | None = None,
    ) -> CheckRecord:
        """Compile the unmodified project and run every suite's unmutated tests (plan §3.3).

        ``baseline_ok`` is ``True`` when every suite passed, ``False`` when one failed (its
        messages name the failing test FBs), ``None`` when no baseline ran. ``timeout_s`` bounds
        the baseline run as :attr:`RunPlan.timeout_s` bounds a run (``None``: the platform's
        default; ``check --timeout``, phase 4b).
        """
        ...

    def prepare(self, run: RunPlan) -> PreparedRun:
        """Build the run; mutants that do not compile are reported, not fatal."""
        ...

    def execute(self, prepared: PreparedRun) -> RunResult:
        """Baseline plus per-mutant and per-test verdicts."""
        ...


def require_check(run: RunPlan) -> None:
    """Raise :class:`CheckRequired` unless ``run.check`` passed on the project's current sources."""
    check = run.check
    if check is None or not check.valid_for(run.project.source_hash()):
        raise CheckRequired("no valid check for the current sources; run `mt4plc check` first")


def no_extra_rules(project: Project, target: Target) -> None:
    """The default :attr:`Platform.validate_target`: the platform adds no config rule."""


def refuses_nothing(project: Project) -> None:
    """The default :attr:`Platform.refuse_unsupported`: every project the platform reads is fine."""


@dataclass(frozen=True)
class Platform:
    name: str  # "codesys" | "matiec"
    settings: type[PlatformSettings]  # schema of the [codesys] / [matiec] section
    open_project: Callable[[Path, PlatformSettings], Project]
    renderer: TestRenderer  # plan -> test code in this platform's format
    runner: Runner  # check / prepare / execute
    # The platform's part of config rule 3 for one target; raises ConfigError (plan §3.1).
    validate_target: Callable[[Project, Target], None] = no_extra_rules
    # Refuses (PlatformNotSupported, exit 5) a project it can read but not yet verify (provisional).
    refuse_unsupported: Callable[[Project], None] = refuses_nothing


class PlatformRegistry(Mapping[str, Platform]):
    """Platform name -> :class:`Platform`, each loaded from ``"<module>:<attribute>"`` on first use.

    Loading lazily keeps this module free of imports of the platform packages: they import this
    module for the types above, and nothing outside ``platforms/codesys/`` imports from it
    (import-linter contract in ``pyproject.toml``).
    """

    def __init__(self, locations: Mapping[str, str]) -> None:
        self._locations = dict(locations)
        self._loaded: dict[str, Platform] = {}

    def __getitem__(self, name: str) -> Platform:
        if name not in self._loaded:
            location = self._locations[name]
            module, _, attribute = location.partition(":")
            platform = getattr(importlib.import_module(module), attribute)
            if not isinstance(platform, Platform) or platform.name != name:
                raise TypeError(f"{self._locations[name]} is not the {name!r} platform")
            self._loaded[name] = platform
        return self._loaded[name]

    def __iter__(self) -> Iterator[str]:
        return iter(self._locations)

    def __len__(self) -> int:
        return len(self._locations)


# The registry. Release 2 moves "matiec" from PLANNED to PLATFORMS: one line each.
PLATFORMS: Mapping[str, Platform] = PlatformRegistry(
    {"codesys": "mt4plc.platforms.codesys:CODESYS"}
)
PLANNED: dict[str, str] = {
    "matiec": "MatIEC projects are not supported yet (planned for release 2).",
}
