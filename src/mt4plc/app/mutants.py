"""``mutants generate | list | exclude`` (plan §3.5, §3.6)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from mt4plc.app.check import require_valid_check
from mt4plc.app.events import stage
from mt4plc.app.jobs import JobHashes
from mt4plc.app.selection import Selection, owners_of
from mt4plc.app.workspace import open_workspace
from mt4plc.config import resolve_name
from mt4plc.errors import ToolFailure, UsageError
from mt4plc.model import Current, Exclusion, Mutant, derive
from mt4plc.model.source import line_at, sha256_text
from mt4plc.mutation import IdCollision, check_unique, generate, mutated_line
from mt4plc.platforms.base import ResolveError
from mt4plc.report import target_verdict_to_json

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from mt4plc.app.workspace import Services, Workspace
    from mt4plc.config import MutationConfig, Target
    from mt4plc.model import PouSource, Session, SourceRef, Verdict
    from mt4plc.platforms.base import Project


def select_targets(ws: Workspace, names: Sequence[str]) -> tuple[Target, ...]:
    """The configured targets named in ``names`` (all if empty); unknown names are refused."""
    for name in names:
        if ws.config.target(name) is None:
            known = ", ".join(t.fb for t in ws.config.targets)
            raise UsageError(f"{name} is not a target in {ws.config.path.name} (targets: {known})")
    return Selection(targets=tuple(names)).selected_targets(ws.config.targets)


def current_state(ws: Workspace, session: Session) -> Current:
    """What the session's recorded hashes are compared with (:class:`mt4plc.model.Current`)."""
    names = [m.pou for m in session.mutants]
    for run in session.runs:
        names.extend(run.pou_hashes)
        names.extend(run.test_fb_hashes)
    return Current(ws.current_hashes(names), ws.current_test_fbs(), JobHashes(ws.project))


def verdicts(
    ws: Workspace,
    session: Session,
    targets: Sequence[str] = (),
    current: Current | None = None,
) -> dict[str, Verdict]:
    """The derived verdict of every mutant in the session (plan §3.5), scoped per target.

    Each mutant's verdict combines the verdicts of the configured targets that own its POU, or of
    those named in ``targets`` (``--target``; unknown names are refused). See
    :mod:`mt4plc.model.status` for the rules. ``current``: :func:`current_state`, if the caller
    has it already.
    """
    scope = select_targets(ws, targets)
    if current is None:
        current = current_state(ws, session)
    produced = produced_ids(ws, session)
    return {
        m.id: derive(
            session,
            m,
            current,
            [t.fb for t in owners_of(m.pou, scope)],
            obsolete=m.id not in produced,
        )
        for m in session.mutants
    }


def produced_ids(ws: Workspace, session: Session) -> set[str]:
    """The ids of the session's mutants that the current sources still produce.

    A mutant whose ``file_hash`` is the current hash of its source text is produced: the file is
    unchanged. For every other mutant, its source is generated again with the operators those
    mutants use and with every replacement (``generate``'s default), whatever
    ``skip_division_mod`` says now; a mutant that is not among the results (its POU or file is
    gone, or its token moved or changed) is obsolete.
    """
    by_ref: dict[SourceRef, list[Mutant]] = {}
    for mutant in session.mutants:
        by_ref.setdefault(mutant.ref, []).append(mutant)
    produced: set[str] = set()
    for ref, mutants in by_ref.items():
        try:
            source = ws.project.read(ref)
        except ResolveError:  # the POU or the file is gone from the project
            continue
        current = sha256_text(source.text)
        produced.update(m.id for m in mutants if m.file_hash == current)
        changed = sorted({m.operator for m in mutants if m.file_hash != current})
        if changed:
            produced.update(m.id for m in generate(source, changed))
    return produced


def pou_sources(project: Project, name: str) -> tuple[PouSource, ...]:
    """The sources of the POU ``name``: its own, then its children's (METHODs, PROPERTYs)."""
    ref = resolve_name(project, name, "POU")
    return tuple(project.read(part) for part in (ref, *project.children(ref)))


def target_mutants(
    project: Project, target: Target, mutation: MutationConfig
) -> tuple[Mutant, ...]:
    """The mutants of one target: of its ``fb`` and its ``mutate_helpers``, with their children."""
    return tuple(
        mutant
        for name in target.mutated_pous
        for source in pou_sources(project, name)
        for mutant in generate(
            source, mutation.operators, skip_division_mod=mutation.skip_division_mod
        )
    )


@dataclass(frozen=True)
class GenerateResult:
    added: int
    total: int
    per_target: dict[str, int]

    def to_json(self) -> dict[str, object]:
        return {"added": self.added, "total": self.total, "per_target": dict(self.per_target)}


def generate_mutants(
    config_path: Path, services: Services, *, targets: Sequence[str] = ()
) -> GenerateResult:
    ws = open_workspace(config_path, services)
    session = ws.load_session()
    require_valid_check(ws, session)
    # Every generated mutant is kept until the uniqueness check: a POU shared by two targets gives
    # the same mutants twice (equal identities, merged by ``with_mutants``), while two different
    # mutants with one id are refused (mutation/ids.py).
    found: list[Mutant] = []
    per_target: dict[str, int] = {}
    with stage(ws.on_event, "generate"):
        for target in select_targets(ws, targets):
            generated = target_mutants(ws.project, target, ws.config.mutation)
            found.extend(generated)
            per_target[target.fb] = len(generated)
    before: list[int] = []

    def add(current: Session) -> Session:
        try:
            check_unique([*current.mutants, *found])
        except IdCollision as error:
            raise ToolFailure(str(error)) from None
        before.append(len(current.mutants))
        return current.with_mutants(found)

    session = ws.update_session(add)
    return GenerateResult(
        added=len(session.mutants) - before[0], total=len(session.mutants), per_target=per_target
    )


@dataclass(frozen=True)
class MutantRow:
    mutant: Mutant
    verdict: Verdict
    owners: tuple[str, ...]
    source: str | None = None  # the original line, with --with-source
    mutated: str | None = None  # the mutated line, with --with-source
    with_source: bool = False  # --with-source: the two keys are shown even when null

    def to_json(self) -> dict[str, object]:
        m, v = self.mutant, self.verdict
        data: dict[str, object] = {
            "id": m.id,
            "pou": m.pou,
            "ref": {"file": m.ref.file, "child": m.ref.child},
            "line": m.line,
            "col": m.col,
            "operator": m.operator,
            "original": m.original,
            "replacement": m.replacement,
            "status": v.status.value,
            "stale": v.stale,
            "run": v.run_id,
            "killing_tests": list(v.killing_tests),
            "targets": list(self.owners),
            "by_target": [target_verdict_to_json(t) for t in v.targets],
            "excluded": None
            if m.excluded is None
            else {"reason": m.excluded.reason, "by": m.excluded.by},
        }
        if self.with_source or self.source is not None:
            data["source"] = self.source
            data["mutated"] = self.mutated
        return data


def list_mutants(
    config_path: Path, services: Services, *, selection: Selection, with_source: bool = False
) -> tuple[MutantRow, ...]:
    """The selected mutants with their verdicts; with ``--target`` in those targets' scope."""
    ws = open_workspace(config_path, services)
    session = ws.load_session()
    current = verdicts(ws, session, selection.targets)
    rows: list[MutantRow] = []
    for mutant in session.mutants:
        owners = owners_of(mutant.pou, ws.config.targets)
        if not selection.matches(mutant, current[mutant.id], owners):
            continue
        source, mutated = source_lines(ws, mutant) if with_source else (None, None)
        rows.append(
            MutantRow(
                mutant,
                current[mutant.id],
                tuple(t.fb for t in owners),
                source,
                mutated,
                with_source=with_source,
            )
        )
    return tuple(rows)


def source_lines(ws: Workspace, mutant: Mutant) -> tuple[str | None, str | None]:
    """The original and the mutated line; ``None`` when the sources no longer have them."""
    try:
        text = ws.project.read(mutant.ref).text
    except ResolveError:  # the POU is gone from the project
        return None, None
    try:
        return line_at(text, mutant.line), mutated_line(text, mutant)
    except ValueError:  # the source changed since the mutant was generated
        return None, None


def exclude(config_path: Path, services: Services, *, mutant_id: str, reason: str) -> Mutant:
    if not reason.strip():
        raise UsageError("an exclusion needs a reason (--reason)")
    ws = open_workspace(config_path, services)

    def add(current: Session) -> Session:
        if current.mutant(mutant_id) is None:
            raise UsageError(f"no mutant {mutant_id} in the session")
        return current.with_exclusion(mutant_id, Exclusion(reason=reason.strip()))  # by: the user

    session = ws.update_session(add)
    excluded = session.mutant(mutant_id)
    assert excluded is not None
    return excluded
