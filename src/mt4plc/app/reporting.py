"""``report`` (plan §3.6): build the report model from the session; the CLI picks a renderer."""

from __future__ import annotations

from typing import TYPE_CHECKING

from mt4plc.app.mutants import select_targets, verdicts
from mt4plc.app.selection import owners_of
from mt4plc.app.workspace import open_workspace
from mt4plc.report import MutantEntry, Report, ScoreMode, build_report

if TYPE_CHECKING:
    from pathlib import Path

    from mt4plc.app.selection import Selection
    from mt4plc.app.workspace import Services


def report(
    config_path: Path, services: Services, *, selection: Selection, mode: ScoreMode
) -> Report:
    ws = open_workspace(config_path, services)
    session = ws.load_session()
    targets = select_targets(ws, selection.targets)
    manifests = [r.manifest for r in ws.all_rendered()]
    current = verdicts(ws, session)
    entries: list[MutantEntry] = []
    for mutant in session.mutants:
        owners = owners_of(mutant.pou, ws.config.targets)
        verdict = current[mutant.id]
        if not selection.matches(mutant, verdict, owners):
            continue
        cases = []
        for test in verdict.killing_tests:
            for manifest in manifests:
                case = manifest.case_of(test)
                if case is not None:
                    cases.append(f"{manifest.plan_id}#{case}")
        entries.append(MutantEntry(mutant, verdict, tuple(t.fb for t in owners), tuple(cases)))
    described = [(t.fb, t.test if t.test is not None else f"plan:{t.plan}") for t in targets]
    return build_report(ws.platform.name, mode, entries, described)
