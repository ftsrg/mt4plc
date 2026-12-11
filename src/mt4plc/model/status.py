"""Deriving a mutant's current status from the session history (plan §3.5, §3.3a), per target.

Verdicts are scoped per target (author, 2026-12-10; session schema 2). Each target that owns a
mutant's POU has its own verdict on the mutant, and an overall verdict is derived from them.

**The verdict of one target** (:func:`target_verdict`):

* the target's result in the latest run whose results include the mutant with that target's tests
  (:attr:`MutantResult.by_target`). Runs in which the target was evaluated by a ``run --plan``
  override are left out: their verdicts belong to the plan, not to the target's configured tests
  (provisional; :func:`verdict_of_tests` reads them);
* overridden by an ``equivalent`` outcome of the latest analysis of the mutant against that target
  (an analysis of the mutant against another target does not count);
* ``never-run`` when neither exists.

**The overall verdict over several targets** (:func:`combine`; provisional, TODO.md "Decided"
2026-12-11): ``dead`` if any target's verdict is ``dead``; else ``live`` if any is ``live``; else
``compile_error`` if any is; else ``equivalent`` if every one is; else ``never-run``. A dead
overall verdict is stale only if every dead target verdict is stale (one current kill is enough);
any other overall verdict is stale if any target verdict is stale. Which targets are combined is
the caller's choice: the configured targets that own the POU, or those of them named by
``--target``. A mutant no configured target owns is judged by the targets its history names.

An exclusion overrides everything, and ``obsolete`` (the current sources no longer produce the
mutant; provisional, see :class:`mt4plc.model.mutant.MutantStatus`) overrides the exclusion.

**Stale** is shown on top of a verdict when what it was made on has changed:

* a run verdict of target *T*: the mutated POU, *T*'s FB or the test FB that evaluated it has
  another hash now, or *T* is now evaluated by another test FB (a new plan, another ``test``) or
  is no longer configured. The last rule does not apply to the verdicts of a plan given to
  ``run --plan``;
* an ``equivalent`` verdict: the hash over its job's sources (the target, the POUs on its call
  path, helpers, data types) differs from the one recorded, or none was recorded (schema 1).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace

from mt4plc.model.mutant import Mutant, MutantStatus
from mt4plc.model.session import AnalysisResult, RunRecord, Session, TargetResult

EQUIVALENT_OUTCOME = "equivalent"
# The scope of a mutant that neither the config nor its history ties to a target: it matches the
# results recorded without a target (schema 1), and no target is named "*".
ANY_TARGET = "*"


def analysis_id(index: int) -> str:
    """The id of ``session.analyses[index]`` (``v0001`` for the first)."""
    return f"v{index + 1:04d}"


def _no_sources_hash(mutant: Mutant, target: str) -> str | None:
    return None


@dataclass(frozen=True)
class Current:
    """What the recorded hashes are compared with.

    ``hashes`` maps POU and test FB names to their hashes now (a name that is gone is absent).
    ``test_fbs`` maps each configured target FB to the test FB that evaluates it now (``None``
    when that is not known). ``sources_hash(mutant, target)`` is the hash over the sources a
    PLCverif job of ``mutant`` against ``target`` would have now (``None``: it cannot be built).
    """

    hashes: Mapping[str, str]
    test_fbs: Mapping[str, str | None]
    sources_hash: Callable[[Mutant, str], str | None] = _no_sources_hash


@dataclass(frozen=True)
class Verdict:
    """A derived verdict.

    For one target: ``target`` names it, ``run_id``/``plan`` the run and the plan its tests were
    rendered from, ``analysis`` the analysis (``v0001``) of an ``equivalent`` verdict. A combined
    verdict (:func:`combine`) has ``target = None`` and lists the target verdicts in ``targets``.
    """

    status: MutantStatus
    stale: bool = False
    run_id: str | None = None
    evaluated_by: tuple[str, ...] = ()
    killing_tests: tuple[str, ...] = ()
    target: str | None = None
    plan: str | None = None
    analysis: str | None = None
    targets: tuple[Verdict, ...] = field(default=())


def _get(mapping: Mapping[str, str | None], name: str) -> str | None:
    """``mapping[name]`` with ``name`` matched case-insensitively (``None`` if absent)."""
    return next((v for k, v in mapping.items() if k.upper() == name.upper()), None)


def run_verdict_stale(
    run: RunRecord,
    part: TargetResult,
    mutant: Mutant,
    current: Current,
    *,
    configured: bool = True,
) -> bool:
    """Whether the run verdict ``part`` (of ``run``, on ``mutant``) is stale (module docstring).

    ``configured``: the verdict stands for the target's configured tests, so it is also stale when
    the target is now evaluated by another test FB.
    """
    if run.pou_hashes.get(mutant.pou) != current.hashes.get(mutant.pou):
        return True
    if part.test_fb is not None and run.test_fb_hashes.get(part.test_fb) != current.hashes.get(
        part.test_fb
    ):
        return True
    if part.target is None:
        return False
    if run.pou_hashes.get(part.target) != current.hashes.get(part.target):
        return True
    return configured and _get(current.test_fbs, part.target) != part.test_fb


def _equivalence(session: Session, mutant: Mutant, target: str, current: Current) -> Verdict | None:
    """The ``equivalent`` verdict of the latest analysis of ``mutant`` against ``target``."""
    for index in reversed(range(len(session.analyses))):
        result: AnalysisResult | None = session.analyses[index].results.get(mutant.id)
        if result is None or not result.is_for(target):
            continue
        if result.outcome != EQUIVALENT_OUTCOME:
            return None
        stale = (
            result.target is None
            or result.sources_hash is None
            or result.sources_hash != current.sources_hash(mutant, result.target)
        )
        return Verdict(
            MutantStatus.EQUIVALENT,
            stale=stale,
            target=target,
            analysis=analysis_id(index),
        )
    return None


def target_verdict(
    session: Session,
    mutant: Mutant,
    target: str,
    current: Current,
    *,
    tests: str | None = None,
) -> Verdict:
    """The verdict of ``target`` on ``mutant`` (module docstring).

    ``tests`` (a plan id or a test FB) reads instead the verdicts of the runs in which those tests
    evaluated ``target``, overrides included; they are not stale merely because the target's
    configured tests are others now.
    """
    equivalent = _equivalence(session, mutant, target, current)
    if equivalent is not None:
        return equivalent
    for run in reversed(session.runs):
        result = run.results.get(mutant.id)
        if result is None:
            continue
        if tests is None:
            if run.overridden(target):
                continue
        elif run.tests_of(target) != tests:
            continue
        part = result.for_target(target)
        if part is None:
            continue
        return Verdict(
            part.status,
            stale=run_verdict_stale(run, part, mutant, current, configured=tests is None),
            run_id=run.id,
            evaluated_by=() if part.test_fb is None else (part.test_fb,),
            killing_tests=part.killing_tests,
            target=target,
            plan=None if part.target is None else run.plans.get(part.target),
        )
    return Verdict(MutantStatus.NEVER_RUN, target=target)


def _union(groups: Sequence[tuple[str, ...]]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(name for group in groups for name in group))


def combine(verdicts: Sequence[Verdict], run_order: Sequence[str] = ()) -> Verdict:
    """The overall verdict over the target verdicts ``verdicts`` (module docstring).

    ``run_order``: the run ids in the order they were recorded; ``run_id`` is the latest run of
    the verdicts that decide the status.
    """
    if not verdicts:
        return Verdict(MutantStatus.NEVER_RUN)
    if len(verdicts) == 1:
        return replace(verdicts[0], targets=tuple(verdicts))
    statuses = [v.status for v in verdicts]
    deciding = [v for v in verdicts if v.status is MutantStatus.DEAD]
    if deciding:
        status, stale = MutantStatus.DEAD, all(v.stale for v in deciding)
    else:
        stale = any(v.stale for v in verdicts)
        status = next(
            (s for s in (MutantStatus.LIVE, MutantStatus.COMPILE_ERROR) if s in statuses),
            MutantStatus.NEVER_RUN,
        )
        if all(s is MutantStatus.EQUIVALENT for s in statuses):
            status = MutantStatus.EQUIVALENT
        deciding = list(verdicts)
    order = {run_id: index for index, run_id in enumerate(run_order)}
    runs = [v.run_id for v in deciding if v.run_id is not None]
    return Verdict(
        status,
        stale=stale,
        run_id=max(runs, key=lambda r: order.get(r, -1)) if runs else None,
        evaluated_by=_union([v.evaluated_by for v in verdicts]),
        killing_tests=_union([v.killing_tests for v in verdicts]),
        targets=tuple(verdicts),
    )


def history_targets(session: Session, mutant: Mutant) -> tuple[str, ...]:
    """The targets the session's runs and analyses name for ``mutant``, first seen first."""
    names: dict[str, str] = {}
    for run in session.runs:
        result = run.results.get(mutant.id)
        for part in () if result is None else result.by_target:
            if part.target is not None:
                names.setdefault(part.target.upper(), part.target)
    for analysis in session.analyses:
        analysed = analysis.results.get(mutant.id)
        if analysed is not None and analysed.target is not None:
            names.setdefault(analysed.target.upper(), analysed.target)
    return tuple(names.values())


def derive(
    session: Session,
    mutant: Mutant,
    current: Current,
    targets: Sequence[str],
    *,
    obsolete: bool = False,
) -> Verdict:
    """The current verdict of ``mutant`` over ``targets`` (module docstring).

    ``targets``: the target FBs whose verdicts are combined, normally the configured targets that
    own the mutant's POU (restricted to ``--target`` when given). Empty: the targets its history
    names (or, without any, the results recorded without a target). ``obsolete``: the current
    sources no longer produce the mutant.
    """
    if obsolete:
        return Verdict(MutantStatus.OBSOLETE)
    if mutant.excluded is not None:
        return Verdict(MutantStatus.EXCLUDED)
    scope = tuple(targets) or history_targets(session, mutant) or (ANY_TARGET,)
    verdicts = [target_verdict(session, mutant, target, current) for target in scope]
    return combine(verdicts, [run.id for run in session.runs])


def recorded_tests(session: Session) -> tuple[tuple[str, str], ...]:
    """Every (target FB, tests) pair the runs recorded, first seen first.

    ``tests`` is the plan id for a target whose tests were rendered from a plan, else the test FB
    (:meth:`RunRecord.tests_of`). Targets are compared case-insensitively.
    """
    seen: dict[tuple[str, str], tuple[str, str]] = {}
    for run in session.runs:
        for fb in run.targets:
            tests = run.tests_of(fb)
            assert tests is not None  # fb is a recorded target of the run
            seen.setdefault((fb.upper(), tests), (fb, tests))
    return tuple(seen.values())


def verdict_of_tests(
    session: Session, mutant: Mutant, target: str, tests: str, current: Current
) -> Verdict:
    """The verdict of the tests ``tests`` (plan id or test FB) of ``target`` on ``mutant``.

    For comparing plans (``run --plan``): like :func:`target_verdict`, but from the runs in which
    those tests evaluated the target. Exclusions are not applied here.
    """
    return target_verdict(session, mutant, target, current, tests=tests)
