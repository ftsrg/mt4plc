"""app/jobs.py (new code, phase 6): the PLCverif job of a (mutant, target), built from the project
as it is now, and its sources hash (what makes an ``equivalent`` verdict stale).

The sample project is tests/support.py's: FB_Conveyor calls Fn_Scale (both in conveyor.st);
FB_Pump (pump.st) calls Fn_Scale too; FB_Pump does not reach FB_Conveyor.
"""

from __future__ import annotations

import re

from mt4plc.app.jobs import JobHashes, comparison, resolver
from mt4plc.model import Mutant, PouSource, SourceRef
from mt4plc.mutation import mutant_id
from mt4plc.plcverif.sources import source_set_hash
from tests.platforms.fake import FakeProject
from tests.support import CONVEYOR_ST, PUMP_ST
from tests.unit.app.conftest import LINE10, SCALE18

FILES = {"conveyor.st": CONVEYOR_ST, "pump.st": PUMP_ST}


def _mutant(row: tuple[SourceRef, int, int, str, str, str]) -> Mutant:
    return Mutant(mutant_id(*row), *row)


ON_CONVEYOR = _mutant(LINE10[0])  # Running := Start AND Speed > 0; AND -> OR
ON_SCALE = _mutant(SCALE18[0])  # Fn_Scale := X * 2; * -> +


class Counting(FakeProject):
    """A fake project that counts what is read from it."""

    def __init__(self, files: dict[str, str]) -> None:
        super().__init__(files)
        self.resolved: list[str] = []
        self.declared = 0
        self.read_refs: list[SourceRef] = []

    def resolve(self, name: str) -> SourceRef:
        self.resolved.append(name)
        return super().resolve(name)

    def declarations(self) -> tuple[str, ...]:
        self.declared += 1
        return super().declarations()

    def read(self, ref: SourceRef) -> PouSource:
        self.read_refs.append(ref)
        return super().read(ref)


def _edited(file: str, old: str, new: str) -> FakeProject:
    assert old in FILES[file]
    return FakeProject({**FILES, file: FILES[file].replace(old, new)})


def test_the_hash_is_that_of_the_job_verify_builds() -> None:
    project = FakeProject(FILES)
    built = comparison(project, ON_CONVEYOR, "FB_Conveyor", resolver(project), ())
    value = JobHashes(project)(ON_CONVEYOR, "FB_Conveyor")
    assert value is not None
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", value)
    assert value == source_set_hash(built)


def test_a_shared_mutant_has_one_job_per_target() -> None:
    hashes = JobHashes(FakeProject(FILES))
    conveyor, pump = hashes(ON_SCALE, "FB_Conveyor"), hashes(ON_SCALE, "FB_Pump")
    assert None not in (conveyor, pump)
    assert conveyor != pump


def test_the_hash_changes_with_a_called_pou() -> None:
    before = JobHashes(FakeProject(FILES))(ON_CONVEYOR, "FB_Conveyor")
    after = JobHashes(_edited("conveyor.st", "X * 2;", "X * 3;"))(ON_CONVEYOR, "FB_Conveyor")
    assert before != after


def test_the_hash_ignores_pous_outside_the_job() -> None:
    before = JobHashes(FakeProject(FILES))(ON_CONVEYOR, "FB_Conveyor")
    after = JobHashes(_edited("pump.st", "Demand - 1;", "Demand - 2;"))(ON_CONVEYOR, "FB_Conveyor")
    assert before == after


def _typed(field_type: str) -> FakeProject:
    """FB_Conveyor whose output Level is the STRUCT T_Rec, whose field ``A`` has ``field_type``."""
    conveyor = CONVEYOR_ST.replace("    Level : INT;", "    Level : T_Rec;")  # same lines
    types = f"TYPE T_Rec :\nSTRUCT\n    A : {field_type};\nEND_STRUCT\nEND_TYPE\n"
    return FakeProject({**FILES, "conveyor.st": conveyor, "types.st": types})


def test_the_hash_changes_with_a_data_type_the_job_uses() -> None:
    before = JobHashes(_typed("INT"))(ON_CONVEYOR, "FB_Conveyor")
    assert before is not None
    assert JobHashes(_typed("DINT"))(ON_CONVEYOR, "FB_Conveyor") != before


def test_the_hash_ignores_a_data_type_the_job_does_not_use() -> None:
    before = JobHashes(FakeProject(FILES))(ON_CONVEYOR, "FB_Conveyor")
    unused = "TYPE T_Other :\nSTRUCT\n    B : INT;\nEND_STRUCT\nEND_TYPE\n"
    typed = FakeProject({**FILES, "types.st": unused})
    assert JobHashes(typed)(ON_CONVEYOR, "FB_Conveyor") == before


def test_no_job_when_the_target_does_not_reach_the_mutated_pou() -> None:
    assert JobHashes(FakeProject(FILES))(ON_CONVEYOR, "FB_Pump") is None


def test_no_job_when_the_mutants_token_is_gone() -> None:
    project = _edited("conveyor.st", "Start AND Speed", "Start OR  Speed")
    assert JobHashes(project)(ON_CONVEYOR, "FB_Conveyor") is None


def test_no_job_when_the_target_is_gone() -> None:
    assert JobHashes(FakeProject(FILES))(ON_SCALE, "FB_Nope") is None


def test_the_project_is_read_only_when_a_hash_is_asked_for_and_once() -> None:
    project = Counting(FILES)
    hashes = JobHashes(project)
    assert (project.resolved, project.declared) == ([], 0)
    first = hashes(ON_CONVEYOR, "FB_Conveyor")
    resolved = len(project.resolved)
    assert resolved > 0
    # Asked again (target spelled otherwise): the hash is kept, nothing is read again.
    assert hashes(ON_CONVEYOR, "fb_conveyor") == first
    assert (len(project.resolved), project.declared) == (resolved, 1)
    hashes(ON_SCALE, "FB_Pump")
    assert project.declared == 1


def test_the_resolver_caches_and_answers_none_for_unknown_names() -> None:
    project = Counting(FILES)
    resolve = resolver(project)
    found = resolve("FN_SCALE")
    assert found is not None
    name, text = found
    assert name == "Fn_Scale"
    assert text.startswith("FUNCTION Fn_Scale : INT")
    assert text.rstrip().endswith("END_FUNCTION")
    assert resolve("FN_SCALE") == found
    assert resolve("NOPE") is None
    assert resolve("NOPE") is None
    assert project.resolved == ["FN_SCALE", "NOPE"]


def test_hashes_are_kept_per_target_name_folded_with_upper() -> None:
    """Targets are matched by ``str.upper()`` (``TargetResult.is_for``, ``AnalysisResult.is_for``),
    so ``FB_Maß`` and ``FB_MASS`` (equal upper-cased, not lower-cased) are one target: the second
    ask is answered from the cache, without reading the mutant's source again.
    """
    project = Counting(FILES)
    hashes = JobHashes(project)
    assert hashes(ON_CONVEYOR, "FB_Maß") is None  # no such target: no job
    assert project.read_refs == [ON_CONVEYOR.ref]
    assert hashes(ON_CONVEYOR, "FB_MASS") is None
    assert project.read_refs == [ON_CONVEYOR.ref]
