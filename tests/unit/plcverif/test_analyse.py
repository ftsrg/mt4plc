"""plcverif/analyse.py: one analysis per mutant, replayed from recorded PLCverif outputs.

Tool-boundary tests (plan §6.1): a fake tool puts the recorded report and CLI log of a campaign
mutant where PLCverif would write them. Expected outcomes are the campaign's for that mutant
(``<fixture>/plcverif/summary.json``); expected counterexample rows are the campaign's
``tests.csv`` for the same report, with the test name and the FB name of this run. Other
expected values are worked out by hand.
"""

from __future__ import annotations

import csv
import dataclasses
import json
import shutil
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from mt4plc.plans import PlanRow
from mt4plc.plcverif import analyse as analyse_module
from mt4plc.plcverif.analyse import (
    CliTool,
    MutantAnalysis,
    analyse,
    counterexample_plan,
    failed_to_build,
    report_path,
)
from mt4plc.plcverif.cli import PlcverifCliError, PlcverifRunResult
from mt4plc.plcverif.results import CounterexampleRow
from mt4plc.plcverif.sources import SourceSet

REFERENCE = Path(__file__).parents[2] / "fixtures" / "reference"
R1 = REFERENCE / "R1_g4ltl_ex4" / "plcverif"
R2 = REFERENCE / "R2_gen_bit" / "plcverif"
R3 = REFERENCE / "R3_ft_avg" / "plcverif"
FB = "G4LTL_Example_IndustrialAutomation_Example4"
CEX = R1 / "0189c018-c4b5-454a-a0cb-191bdbe5b51f"  # counterexample, 12 rows
EQUIVALENT = R1 / "8b98422a-5780-4e6b-bd48-7a4561fb5fcd"
TIMEOUT = R2 / "fb465ed5-fe03-418d-9153-e7c7abcdc92d"  # nusmv_timeout
PARSE = R3 / "5d4dbbcd-81ad-4c2a-96c5-35e1cd673a52"  # parse_error


def _campaign(folder: Path) -> dict[str, object]:
    summary = json.loads((folder.parent / "summary.json").read_text(encoding="utf-8"))
    (item,) = [x for x in summary if x["id"] == folder.name]
    assert isinstance(item, dict)
    return item


def _source_set() -> SourceSet:
    return SourceSet(
        target=FB,
        mutant_name=f"{FB}_Mut_m_1",
        original_text=(CEX / f"{FB}.scl").read_text(encoding="utf-8"),
        mutant_text=(CEX / f"{FB}_Mut_0189c018_c4b5_454a_a0cb_191bdbe5b51f.scl")
        .read_text(encoding="utf-8")
        .replace(f"{FB}_Mut_0189c018_c4b5_454a_a0cb_191bdbe5b51f", f"{FB}_Mut_m_1"),
        dependencies=(),
    )


@dataclass
class Recorded:
    """A fake PLCverif: copies a recorded report and log, or fails as told."""

    folder: Path | None = None
    exit_code: int = 0
    error: str | None = None
    write_report: bool = True
    report_folder: Path | None = None  # the report from another recorded job than the log
    report_extra: str = ""  # text added to the end of the report
    calls: list[tuple[str, list[str], int]] = field(default_factory=list)  # id, files, timeout

    def run(
        self,
        *,
        job_id: str,
        source_files: Sequence[Path],
        output_dir: Path,
        nusmv_timeout: int,
        log_path: Path,
    ) -> PlcverifRunResult:
        self.calls.append((job_id, [Path(f).name for f in source_files], nusmv_timeout))
        assert all(Path(f).is_file() for f in source_files)  # written before the run
        if self.error is not None:
            raise PlcverifCliError(self.error)
        if self.folder is not None:
            (log,) = self.folder.glob("*.cli.log")
            shutil.copyfile(log, log_path)
            if self.write_report:
                (report,) = (self.report_folder or self.folder).glob("*.report.html")
                text = report.read_bytes() + self.report_extra.encode("utf-8")
                report_path(output_dir, job_id).write_bytes(text)
        return PlcverifRunResult(
            success=self.exit_code == 0,
            exit_code=self.exit_code,
            stdout="",
            stderr="",
            command=("plcverif",),
            output_dir=output_dir,
        )


def _clock(*times: float) -> Callable[[], float]:
    values = iter(times)
    return lambda: next(values)


def _analyse(tool: Recorded, tmp_path: Path) -> MutantAnalysis:
    return analyse(
        tool,
        _source_set(),
        mutant_id="m_1",
        job_dir=tmp_path / "job",
        nusmv_timeout=60,
        clock=_clock(10.0, 13.456),
    )


def test_a_counterexample(tmp_path: Path) -> None:
    tool = Recorded(CEX)
    result = _analyse(tool, tmp_path)
    assert _campaign(CEX)["outcome"] == "counterexample"
    assert result.outcome == "counterexample"
    assert (result.mutant_id, result.target, result.runtime_s) == ("m_1", FB, 3.46)
    with (CEX / "tests.csv").open(encoding="utf-8", newline="") as stream:
        recorded = list(csv.reader(stream))
    assert len(recorded) == _campaign(CEX)["rows"] == 12
    assert [r.as_csv_row() for r in result.rows] == [
        ("m_1", state, direction, variable.replace("sut.", f"{FB}."), value)
        for _, state, direction, variable, value in recorded
    ]
    # the job: the mutant id, the sources in harness order, the NuSMV timeout
    assert tool.calls == [("m_1", [f"{FB}.scl", f"{FB}_Mut_m_1.scl", "test.scl"], 60)]


def test_names_renamed_for_plcverif_are_mapped_back(tmp_path: Path) -> None:
    # As if plcverif/step7 had renamed the target to S7_X and two of its variables (phase 5b):
    # the result and its rows use the project's names, the job the renamed target.
    renamed = dataclasses.replace(
        _source_set(), target="S7_X", names=(("S7_X", FB), ("x0", "In0"), ("y1", "Out1"))
    )
    tool = Recorded(CEX)
    result = analyse(tool, renamed, mutant_id="m_1", job_dir=tmp_path / "job", nusmv_timeout=60)
    assert (result.outcome, result.target) == ("counterexample", FB)
    with (CEX / "tests.csv").open(encoding="utf-8", newline="") as stream:
        recorded = list(csv.reader(stream))
    back = {"sut.x0": f"{FB}.In0", "sut.y1": f"{FB}.Out1"}
    assert [r.as_csv_row() for r in result.rows] == [
        ("m_1", state, direction, back.get(variable, variable.replace("sut.", f"{FB}.")), value)
        for _, state, direction, variable, value in recorded
    ]
    assert tool.calls[0][1][0] == "S7_X.scl"


def test_renamed_names_are_mapped_back_whatever_their_case(tmp_path: Path) -> None:
    # Code review (phase 5b): ST names are case-insensitive. The recorded report spells the
    # variables x0 and y1 (as declared); here the rename table spells them X0 and Y1, and the
    # job's target S7_x while the table says S7_X.
    renamed = dataclasses.replace(
        _source_set(), target="S7_x", names=(("S7_X", FB), ("X0", "In0"), ("Y1", "Out1"))
    )
    result = analyse(
        Recorded(CEX), renamed, mutant_id="m_1", job_dir=tmp_path / "job", nusmv_timeout=60
    )
    assert (result.outcome, result.target) == ("counterexample", FB)
    variables = {r.variable for r in result.rows}
    assert {f"{FB}.In0", f"{FB}.Out1"} <= variables
    assert not {f"{FB}.x0", f"{FB}.y1"} & variables


def test_equivalent(tmp_path: Path) -> None:
    result = _analyse(Recorded(EQUIVALENT), tmp_path)
    assert _campaign(EQUIVALENT)["outcome"] == "equivalent"
    assert (result.outcome, result.rows, result.detail) == ("equivalent", (), "")


def test_a_nusmv_timeout_is_read_from_the_log(tmp_path: Path) -> None:
    result = _analyse(Recorded(TIMEOUT), tmp_path)  # the report says "Unknown"
    assert _campaign(TIMEOUT)["outcome"] == "nusmv_timeout"
    assert (result.outcome, result.rows) == ("nusmv_timeout", ())


def test_a_parse_error_is_read_from_the_log(tmp_path: Path) -> None:
    result = _analyse(Recorded(PARSE), tmp_path)  # the report says "ERROR"
    assert _campaign(PARSE)["outcome"] == "parse_error"
    assert result.outcome == "parse_error"
    assert "mismatched input 'ARRAY' expecting 'STRUCT' (2:2)" in result.detail
    # line 2 of the first .scl file in the job folder (test.scl is skipped): the original FB
    assert result.construct == f"{FB}.scl:2: "


def test_a_failed_run_is_classified_from_its_log(tmp_path: Path) -> None:
    result = _analyse(Recorded(PARSE, exit_code=1, write_report=False), tmp_path)
    assert result.outcome == "parse_error"


def test_a_run_without_report_is_other_error(tmp_path: Path) -> None:
    result = _analyse(Recorded(EQUIVALENT, write_report=False), tmp_path)
    assert result.outcome == "other_error"
    assert "m_1.report.html" in result.detail


def test_the_job_timeout_is_a_nusmv_timeout(tmp_path: Path) -> None:
    tool = Recorded(error="PLCverif job timed out after 180 seconds")
    result = _analyse(tool, tmp_path)
    assert (result.outcome, result.runtime_s) == ("nusmv_timeout", 3.46)


def test_a_tool_that_cannot_start_stops_the_analysis(tmp_path: Path) -> None:
    tool = Recorded(error="Unable to start PLCverif CLI: [WinError 2]")
    with pytest.raises(PlcverifCliError, match="Unable to start"):
        _analyse(tool, tmp_path)


def test_a_target_without_interface_is_a_source_generation_error(tmp_path: Path) -> None:
    bare = SourceSet("B", "B_Mut_m_1", "FUNCTION_BLOCK B\nEND_FUNCTION_BLOCK", "x", ())
    tool = Recorded(EQUIVALENT)
    result = analyse(tool, bare, mutant_id="m_1", job_dir=tmp_path, nusmv_timeout=60)
    assert result == MutantAnalysis(
        "m_1",
        "B",
        "source_generation_error",
        None,
        "PLCverif comparison requires I/O declarations for B",
        "",
    )
    assert tool.calls == []


def test_an_unknown_verdict_with_a_clean_log_is_other_error(tmp_path: Path) -> None:
    # R2's report says "Unknown"; R1's equivalent log has no Error: line, no timeout, no
    # NumberFormatException: classifier rule 9 with no error, whose detail is str(None)
    result = _analyse(Recorded(EQUIVALENT, report_folder=TIMEOUT), tmp_path)
    assert (result.outcome, result.detail, result.construct) == ("other_error", "None", "")


def test_a_failed_run_with_a_clean_log_reports_its_exit_code(tmp_path: Path) -> None:
    result = _analyse(Recorded(EQUIVALENT, exit_code=3, write_report=False), tmp_path)
    assert (result.outcome, result.detail) == ("other_error", "PLCverif exited with code 3")


def test_a_failed_run_without_log_is_a_source_generation_error(tmp_path: Path) -> None:
    # no log: classifier rule 7, the detail is the error
    result = _analyse(Recorded(None, exit_code=3), tmp_path)
    assert (result.outcome, result.detail) == (
        "source_generation_error",
        "PLCverif exited with code 3",
    )


@pytest.mark.usefixtures("windows_text_defaults")
def test_the_report_is_read_as_utf8(tmp_path: Path) -> None:
    # "Á" is C3 81 in UTF-8; 0x81 has no character in cp1252, Windows' default
    tool = Recorded(EQUIVALENT, report_extra="<!-- Á -->")
    assert _analyse(tool, tmp_path).outcome == "equivalent"


def test_failed_to_build() -> None:
    assert failed_to_build("m_9", "T", "no such token") == MutantAnalysis(
        "m_9", "T", "source_generation_error", None, "no such token", ""
    )


def test_to_json() -> None:
    row = CounterexampleRow("m_1", "state0", "i", "T.a", "TRUE")
    analysis = MutantAnalysis("m_1", "T", "counterexample", 1.5, "d", "c", (row, row))
    assert analysis.to_json() == {
        "mutant": "m_1",
        "target": "T",
        "outcome": "counterexample",
        "runtime_s": 1.5,
        "detail": "d",
        "construct": "c",
        "rows": 2,
    }


def test_the_real_tool_keeps_its_paths() -> None:
    tool = CliTool(Path("plcverif-clic.exe"), Path("NuSMV.exe"))
    assert (tool.plcverif, tool.nusmv) == (Path("plcverif-clic.exe"), Path("NuSMV.exe"))


def test_the_real_tool_runs_the_campaign_job(monkeypatch: pytest.MonkeyPatch) -> None:
    # PlcverifCli replaced: the job is the campaign's (entry aggr, the NuSMV binary and timeout),
    # with an outer timeout of the NuSMV timeout plus 120 s
    made: list[tuple[Path, int]] = []
    runs: list[dict[str, object]] = []
    result = PlcverifRunResult(True, 0, "", "", ("p",), Path("out"))

    class FakeCli:
        def __init__(self, binary_path: Path, timeout_seconds: int) -> None:
            made.append((binary_path, timeout_seconds))

        def run(self, **kwargs: object) -> PlcverifRunResult:
            runs.append(kwargs)
            return result

    monkeypatch.setattr(analyse_module, "PlcverifCli", FakeCli)
    tool = CliTool(Path("plcverif-clic.exe"), Path("NuSMV.exe"))
    files = [Path("a.scl"), Path("test.scl")]
    got = tool.run(
        job_id="m_1",
        source_files=files,
        output_dir=Path("job"),
        nusmv_timeout=60,
        log_path=Path("job/m_1.cli.log"),
    )
    assert got is result
    assert made == [(Path("plcverif-clic.exe"), 180)]
    assert runs == [
        {
            "job_id": "m_1",
            "source_files": files,
            "output_dir": Path("job"),
            "nusmv_binary": Path("NuSMV.exe"),
            "entry_pou": "aggr",
            "nusmv_timeout": 60,
            "log_path": Path("job/m_1.cli.log"),
        }
    ]


# ---------------------------------------------------------------------- plans


def _rows(case: str, value: str) -> tuple[CounterexampleRow, ...]:
    return (
        CounterexampleRow(case, "state0", "i", "T.a", value),
        CounterexampleRow(case, "state0", "o", "T.q", "TRUE"),
    )


def test_counterexamples_become_one_plan_with_identical_traces_merged() -> None:
    analyses = [
        MutantAnalysis("m_a", "T", "counterexample", rows=_rows("m_a", "1")),
        MutantAnalysis("m_b", "T", "equivalent"),
        MutantAnalysis("m_c", "T", "counterexample", rows=_rows("m_c", "2")),
        MutantAnalysis("m_d", "T", "counterexample", rows=_rows("m_d", "1")),
    ]
    plan = counterexample_plan(analyses, {"source": "plcverif", "job": "v0001"})
    assert plan is not None
    assert plan.rows == (
        PlanRow("mutants_m_a__m_d", "state0", "i", "T.a", "1"),
        PlanRow("mutants_m_a__m_d", "state0", "o", "T.q", "TRUE"),
        PlanRow("mutants_m_c", "state0", "i", "T.a", "2"),
        PlanRow("mutants_m_c", "state0", "o", "T.q", "TRUE"),
    )
    assert dict(plan.origin) == {"source": "plcverif", "job": "v0001"}
    assert plan.target == "T"


def test_no_counterexample_no_plan() -> None:
    analyses = [MutantAnalysis("m_b", "T", "equivalent")]
    assert counterexample_plan(analyses, {"source": "plcverif"}) is None
    assert counterexample_plan([], {"source": "plcverif"}) is None
