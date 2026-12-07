"""Deriving a mutant's current status from the session history (plan §3.5, §3.3a).

The status is: the verdict of the latest run that included the mutant (``never-run`` if none),
overridden by an ``equivalent`` verdict of the latest analysis that included it, overridden by an
exclusion, overridden by ``obsolete`` when the current sources no longer produce the mutant
(provisional, see :class:`mt4plc.model.mutant.MutantStatus`).

``stale`` is shown on top of a run or analysis verdict when the hashes it recorded no longer match
the current sources: the mutated POU, the FB under test or an evaluating test FB. A run verdict is
also stale when a target that evaluated the mutant is now evaluated by another test FB (a new plan,
another ``test``), or is no longer configured: its evaluating test FB changed.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from mt4plc.model.mutant import Mutant, MutantStatus
from mt4plc.model.session import MutantResult, RunRecord, Session

EQUIVALENT_OUTCOME = "equivalent"


@dataclass(frozen=True)
class Verdict:
    status: MutantStatus
    stale: bool = False
    run_id: str | None = None
    evaluated_by: tuple[str, ...] = ()
    killing_tests: tuple[str, ...] = ()


def latest_result(session: Session, mutant_id: str) -> tuple[RunRecord, MutantResult] | None:
    """The latest run that included the mutant, with the mutant's result in it."""
    for run in reversed(session.runs):
        result = run.results.get(mutant_id)
        if result is not None:
            return run, result
    return None


def run_verdict_stale(
    run: RunRecord,
    result: MutantResult,
    mutant: Mutant,
    current: Mapping[str, str],
    test_fbs: Mapping[str, str | None],
) -> bool:
    """Whether a run verdict is stale.

    ``current`` maps POU names to their current hashes. ``test_fbs`` maps each configured target
    FB to the test FB that evaluates it now (``None`` when that is not known).
    """
    if run.pou_hashes.get(mutant.pou) != current.get(mutant.pou):
        return True
    target_of = {test_fb: fb for fb, test_fb in run.targets.items()}
    for test_fb in result.evaluated_by:
        if run.test_fb_hashes.get(test_fb) != current.get(test_fb):
            return True
        fb = target_of.get(test_fb)
        if fb is None:
            continue
        if run.pou_hashes.get(fb) != current.get(fb) or test_fbs.get(fb) != test_fb:
            return True
    return False


def derive(
    session: Session,
    mutant: Mutant,
    current: Mapping[str, str],
    test_fbs: Mapping[str, str | None],
    *,
    obsolete: bool = False,
) -> Verdict:
    """The current verdict of ``mutant``.

    ``current`` maps POU names to their current hashes; ``test_fbs`` maps each configured target FB
    to the test FB that evaluates it now (see :func:`run_verdict_stale`). ``obsolete``: the current
    sources no longer produce the mutant.
    """
    if obsolete:
        return Verdict(MutantStatus.OBSOLETE)
    if mutant.excluded is not None:
        return Verdict(MutantStatus.EXCLUDED)
    for analysis in reversed(session.analyses):
        analysed = analysis.results.get(mutant.id)
        if analysed is None:
            continue
        if analysed.outcome == EQUIVALENT_OUTCOME:
            stale = analysed.pou_hash != current.get(mutant.pou)
            return Verdict(MutantStatus.EQUIVALENT, stale=stale)
        break
    found = latest_result(session, mutant.id)
    if found is None:
        return Verdict(MutantStatus.NEVER_RUN)
    run, result = found
    return Verdict(
        result.status,
        stale=run_verdict_stale(run, result, mutant, current, test_fbs),
        run_id=run.id,
        evaluated_by=result.evaluated_by,
        killing_tests=result.killing_tests,
    )
