"""``verify plcverif`` with verdicts scoped per target, and the staleness of its verdicts (phase 6).

Same scripted PLCverif and sample project as tests/unit/app/test_verify.py. The expected targets
and statuses follow by hand from the rules in app/verify.py and model/status.py: Fn_Scale is owned
by FB_Conveyor (first in the config) and FB_Pump; the job of an FB_Conveyor mutant holds
FB_Conveyor and the Fn_Scale it calls, never FB_Pump.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from mt4plc import app
from mt4plc.app.selection import Selection
from mt4plc.errors import UsageError
from mt4plc.model import MutantStatus
from mt4plc.model.session import session_from_json
from tests.support import exact, mark_live
from tests.unit.app.conftest import LINE10, PUMP8, PUMP9, SCALE18, Env, ids
from tests.unit.app.test_verify import EQUIVALENT, Scripted

if TYPE_CHECKING:
    from collections.abc import Sequence

    from mt4plc.model import Session
    from mt4plc.plcverif.cli import PlcverifRunResult

EQUIVALENT_ID = ids(LINE10)[0]  # Scripted answers "equivalent" for it
HELPER = ids(SCALE18)[0]
PUMP_IDS = ids(PUMP8 + PUMP9)


@dataclass
class EquivalentFor(Scripted):
    """``Scripted``, but the jobs of the mutants in ``ids`` against ``target`` are equivalent."""

    ids: tuple[str, ...] = ()
    target: str = ""
    against: str = ""  # the target of the job being run (its original's file comes first)

    def run(
        self,
        *,
        job_id: str,
        source_files: Sequence[Path],
        output_dir: Path,
        nusmv_timeout: int,
        log_path: Path,
    ) -> PlcverifRunResult:
        self.against = Path(source_files[0]).stem
        return super().run(
            job_id=job_id,
            source_files=source_files,
            output_dir=output_dir,
            nusmv_timeout=nusmv_timeout,
            log_path=log_path,
        )

    def folder(self, job_id: str) -> Path:
        if job_id in self.ids and self.against == self.target:
            return EQUIVALENT
        return super().folder(job_id)


def _ready(env: Env) -> None:
    app.init(env.config, env.services)
    app.check(env.config, env.services)
    app.generate_mutants(env.config, env.services)
    mark_live(env.root)


def _session(env: Env) -> Session:
    text = (env.root / ".mt4plc" / "session.json").read_text(encoding="utf-8")
    return session_from_json(json.loads(text))


def _statuses(env: Env, *targets: str) -> dict[str, tuple[MutantStatus, bool]]:
    rows = app.list_mutants(env.config, env.services, selection=Selection(targets=targets))
    return {row.mutant.id: (row.verdict.status, row.verdict.stale) for row in rows}


def test_a_shared_mutant_equivalent_for_one_target_stays_live_for_the_other(env: Env) -> None:
    _ready(env)
    first = EquivalentFor(ids=(HELPER,), target="FB_Conveyor")
    app.verify_plcverif(env.config, env.services, tool=first)
    (analysis,) = _session(env).analyses
    result = analysis.results[HELPER]
    assert (result.outcome, result.target) == ("equivalent", "FB_Conveyor")
    # FB_Pump's tests still see the mutant live (mark_live's run): live overall, equivalent in
    # FB_Conveyor's scope. mark_live records no hashes, so its live verdicts are stale.
    assert _statuses(env)[HELPER] == (MutantStatus.LIVE, True)
    assert _statuses(env, "FB_Conveyor")[HELPER] == (MutantStatus.EQUIVALENT, False)
    assert _statuses(env, "FB_Pump")[HELPER] == (MutantStatus.LIVE, True)
    # The next verify analyses it against the owner in whose scope it is still live.
    second = EquivalentFor(ids=(HELPER,), target="FB_Pump")
    outcome = app.verify_plcverif(env.config, env.services, tool=second)
    assert {r.mutant_id: r.target for r in outcome.results}[HELPER] == "FB_Pump"
    files = {job_id: names for job_id, names, _ in second.calls}
    assert files[HELPER][:2] == ["FB_Pump.scl", f"FB_Pump_Mut_{HELPER}.scl"]
    assert _statuses(env)[HELPER] == (MutantStatus.EQUIVALENT, False)


def test_verify_target_analyses_the_mutants_live_in_its_scope_against_it(env: Env) -> None:
    _ready(env)
    outcome = app.verify_plcverif(env.config, env.services, targets=("FB_Pump",), tool=Scripted())
    # FB_Pump owns Fn_Scale's and its own mutants; the shared ones are analysed against it too.
    assert sorted(r.mutant_id for r in outcome.results) == sorted(ids(SCALE18) + PUMP_IDS)
    assert {r.target for r in outcome.results} == {"FB_Pump"}
    (analysis,) = _session(env).analyses
    assert {r.target for r in analysis.results.values()} == {"FB_Pump"}


def test_verify_target_must_be_configured(env: Env) -> None:
    _ready(env)
    message = "FB_Nope is not a target in mt4plc.toml (targets: FB_Conveyor, FB_Pump)"
    with pytest.raises(UsageError, match=exact(message)):
        app.verify_plcverif(env.config, env.services, targets=("FB_Nope",), tool=Scripted())


def test_an_equivalent_verdict_goes_stale_when_a_called_pou_changes(env: Env) -> None:
    """The verdict rests on its whole job (TODO.md phase 5, "Staleness of analyses"): FB_Conveyor
    calls Fn_Scale, so editing Fn_Scale alone makes FB_Conveyor's equivalent mutant stale.
    """
    _ready(env)
    app.verify_plcverif(env.config, env.services, tool=Scripted())
    conveyor = env.root / "src" / "conveyor.st"
    conveyor.write_bytes(conveyor.read_bytes().replace(b"X * 2;", b"X * 3;"))
    assert _statuses(env)[EQUIVALENT_ID] == (MutantStatus.EQUIVALENT, True)


def test_an_equivalent_verdict_stays_fresh_when_a_pou_outside_its_job_changes(env: Env) -> None:
    _ready(env)
    app.verify_plcverif(env.config, env.services, tool=Scripted())
    pump = env.root / "src" / "pump.st"
    pump.write_bytes(pump.read_bytes().replace(b"Demand - 1;", b"Demand - 2;"))
    assert _statuses(env)[EQUIVALENT_ID] == (MutantStatus.EQUIVALENT, False)


def test_verify_target_takes_a_mutant_live_in_its_scope_though_dead_overall(env: Env) -> None:
    """After a run of both targets, Fn_Scale's mutants are dead overall (TS_Pump.Test_Scale kills
    them) and live in FB_Conveyor's scope (TS_Conveyor does not check Fn_Scale); FB_Conveyor's own
    mutants are dead (LINE10) or do not compile (LINE11)."""
    app.init(env.config, env.services)
    app.check(env.config, env.services)
    app.generate_mutants(env.config, env.services)
    app.run(env.config, env.services, selection=Selection())
    outcome = app.verify_plcverif(
        env.config, env.services, targets=("FB_Conveyor",), tool=Scripted()
    )
    assert sorted(r.mutant_id for r in outcome.results) == sorted(ids(SCALE18))
    assert {r.target for r in outcome.results} == {"FB_Conveyor"}
