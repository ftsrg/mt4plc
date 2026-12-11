"""The sources of a PLCverif job, built from the project as it is now (phase 5, phase 6).

``verify plcverif`` builds one job per (mutant, target) with :func:`comparison`. The analysis
records the hash over the job's sources (:func:`mt4plc.plcverif.sources.source_set_hash`), and
:class:`JobHashes` builds the same job again from the current sources, so that an ``equivalent``
verdict goes stale when any of them changes (the target, a POU on the call path, a helper, a data
type), not only the mutated POU (TODO.md phase 5, "Staleness of analyses").
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from mt4plc.mutation import MutationMismatch
from mt4plc.platforms.base import ResolveError
from mt4plc.plcverif.sources import (
    SourceSetError,
    comparison_set,
    mutated_pou_text,
    source_set_hash,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from mt4plc.model import Mutant
    from mt4plc.platforms.base import Project
    from mt4plc.plcverif.sources import Resolver, SourceSet

# What building a job can fail with: the mutant's token is gone, a name does not resolve, or the
# target does not reach the mutated POU.
JOB_ERRORS = (MutationMismatch, ResolveError, SourceSetError)


def resolver(project: Project) -> Resolver:
    """A cached :data:`Resolver` over the POUs of ``project``."""
    cache: dict[str, tuple[str, str] | None] = {}  # by the name as asked (sources asks upper case)

    def resolve(name: str) -> tuple[str, str] | None:
        if name not in cache:
            try:
                ref = project.resolve(name)
            except ResolveError:
                cache[name] = None
            else:
                cache[name] = (ref.pou, project.read(ref).pou_text())
        return cache[name]

    return resolve


def comparison(
    project: Project,
    mutant: Mutant,
    target: str,
    resolve: Resolver,
    declarations: Sequence[str],
) -> SourceSet:
    """The source set comparing ``target`` with its mutant ``mutant``; raises :data:`JOB_ERRORS`."""
    source = project.read(mutant.ref)
    return comparison_set(
        target=target,
        mutated_pou=mutant.pou,
        mutated_text=mutated_pou_text(source, mutant),
        mutant_id=mutant.id,
        resolve=resolve,
        declarations=declarations,
    )


class JobHashes:
    """``(mutant, target) -> sources hash`` of the job as it would be built now (``None``: it
    cannot be built). The project is read once, and only when a hash is asked for.
    """

    def __init__(self, project: Project) -> None:
        self._project = project
        self._resolve: Resolver | None = None
        self._declarations: tuple[str, ...] = ()
        self._hashes: dict[tuple[str, str], str | None] = {}

    def __call__(self, mutant: Mutant, target: str) -> str | None:
        key = (mutant.id, target.upper())
        if key not in self._hashes:
            if self._resolve is None:
                self._resolve = resolver(self._project)
                self._declarations = self._project.declarations()
            try:
                built = comparison(self._project, mutant, target, self._resolve, self._declarations)
            except JOB_ERRORS:
                self._hashes[key] = None
            else:
                self._hashes[key] = source_set_hash(built)
        return self._hashes[key]
