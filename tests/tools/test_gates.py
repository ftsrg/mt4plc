"""tools/gates.py: per-package coverage (plan §6.2) and mutation (plan §6.3) gates."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools.gates import (
    CORE_MODULES,
    Coverage,
    coverage_by_package,
    coverage_gate,
    fresh_stats,
    main,
    mutation_gate,
    mutmut_patterns,
    package_of_file,
    package_of_mutant,
    parse_results,
    suspicious_mutants,
)

ROOT = Path(__file__).resolve().parents[2]


def _summary(statements: int, covered: int, branches: int, covered_branches: int) -> object:
    return {
        "summary": {
            "num_statements": statements,
            "covered_lines": covered,
            "num_branches": branches,
            "covered_branches": covered_branches,
        }
    }


# Hand calculation: app = (90 + 8) / (100 + 10) = 89.09 %; model = (50 + 0) / (50 + 0) = 100 %.
REPORT = {
    "files": {
        "src\\mt4plc\\app\\run.py": _summary(60, 55, 6, 5),
        "src/mt4plc/app/check.py": _summary(40, 35, 4, 3),
        "C:/x/mt4plc/.claude/w/src/mt4plc/model/source.py": _summary(50, 50, 0, 0),
        "src/mt4plc/errors.py": _summary(10, 10, 0, 0),
        "tools/other.py": _summary(5, 0, 0, 0),
    }
}


@pytest.mark.parametrize(
    ("path", "package"),
    [
        ("src/mt4plc/app/run.py", "app"),
        ("src\\mt4plc\\app\\run.py", "app"),
        ("C:/Users/x/mt4plc/wt/src/mt4plc/model/source.py", "model"),
        ("src/mt4plc/errors.py", "core"),
        ("src\\mt4plc\\textfile.py", "core"),
        ("src/mt4plc/sysinfo.py", "sysinfo"),
        ("src/mt4plc", None),
        ("tools/gates.py", None),
    ],
)
def test_package_of_file(path: str, package: str | None) -> None:
    assert package_of_file(path) == package


def test_coverage_is_lines_plus_branches() -> None:
    assert Coverage(100, 90, 10, 8).percent == pytest.approx(98 / 110 * 100)
    assert Coverage().percent is None
    found = coverage_by_package(REPORT)
    assert found["app"] == Coverage(100, 90, 10, 8)
    assert found["model"].percent == 100.0
    assert set(found) == {"app", "model", "core"}
    assert found["core"] == Coverage(10, 10, 0, 0)


def test_coverage_gate() -> None:
    lines = coverage_gate(REPORT, ["app", "model", "plcverif"], 95)
    assert lines == [
        "FAIL  app         89.09 % < 95 %",
        "ok    model      100.00 %",
        "ok    plcverif   no code",
    ]
    assert coverage_gate(REPORT, ["app"], 89)[0].startswith("ok")


def test_coverage_report_must_have_files() -> None:
    with pytest.raises(ValueError, match="no 'files'"):
        coverage_by_package({"totals": {}})


RESULTS = """\
    mt4plc.app.check.x_covers__mutmut_1: killed
    mt4plc.app.check.x_covers__mutmut_2: killed
    mt4plc.app.check.x_covers__mutmut_3: timeout
    mt4plc.app.check.x_covers__mutmut_4: survived
    mt4plc.model.source.xǁSpanǁcontains__mutmut_1: killed
    mt4plc.model.source.xǁSpanǁcontains__mutmut_2: skipped
    mt4plc.plans.plan.x_merge__mutmut_1: no tests
some unrelated line
"""


def test_package_of_mutant() -> None:
    assert package_of_mutant("mt4plc.app.check.x_covers__mutmut_1") == "app"


def test_the_top_level_modules_are_the_package_core() -> None:
    assert package_of_mutant("mt4plc.textfile.x_extended_path__mutmut_3") == "core"
    assert package_of_mutant("mt4plc.errors.xǁMt4plcErrorǁf__mutmut_1") == "core"
    assert package_of_mutant("mt4plc.sysinfo.x_f__mutmut_1") == "sysinfo"


def test_the_core_modules_are_the_top_level_files_that_are_gated() -> None:
    # Not gated: no code inside functions (__init__, __main__), or not mutated (sysinfo).
    not_gated = {"__init__", "__main__", "sysinfo"}
    top_level = {p.stem for p in (ROOT / "src" / "mt4plc").glob("*.py")}
    assert set(CORE_MODULES) == top_level - not_gated
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert '"src/mt4plc/sysinfo.py"' in pyproject  # the do_not_mutate entry of the one not mutated


def test_mutmut_patterns() -> None:
    assert mutmut_patterns(["app", "platforms"]) == ["mt4plc.app.*", "mt4plc.platforms.*"]
    assert mutmut_patterns(["core"]) == ["mt4plc.errors.*", "mt4plc.textfile.*"]
    assert mutmut_patterns(["model", "core"]) == [
        "mt4plc.model.*",
        "mt4plc.errors.*",
        "mt4plc.textfile.*",
    ]
    assert mutmut_patterns([]) == []


def test_parse_results() -> None:
    found = parse_results(RESULTS)
    app = found["app"]
    # Hand calculation: detected = killed 2 + timeout 1 = 3; scored = 3 + survived 1 = 4.
    assert (app.detected, app.scored, app.percent) == (3, 4, 75.0)
    assert app.survivors == ["mt4plc.app.check.x_covers__mutmut_4: survived"]
    model = found["model"]
    assert (model.detected, model.scored, model.percent) == (1, 1, 100.0)
    plans = found["plans"]
    assert (plans.scored, plans.percent) == (1, 0.0)
    with pytest.raises(ValueError, match="unknown mutmut status 'weird'"):
        parse_results("    mt4plc.a.b.x_f__mutmut_1: weird\n")


def test_mutation_gate() -> None:
    lines = mutation_gate(RESULTS, ["app", "model", "report"], 85)
    assert lines == [
        "FAIL  app         75.00 % < 85 % (killed 2, survived 1, timeout 1)",
        "      survivor mt4plc.app.check.x_covers__mutmut_4: survived",
        "ok    model      100.00 % (killed 1, skipped 1)",
        "ok    report     no mutants",
    ]
    every = mutation_gate(RESULTS, [], 85)
    assert [line.split()[1] for line in every if not line.startswith(" ")] == [
        "app",
        "model",
        "plans",
    ]


def test_the_mutants_of_the_top_level_modules_are_scored_as_core() -> None:
    text = (
        "    mt4plc.textfile.x_long_path__mutmut_1: killed\n"
        "    mt4plc.textfile.x_long_path__mutmut_2: survived\n"
        "    mt4plc.errors.xǁUsageErrorǁf__mutmut_1: killed\n"
        "    mt4plc.textfile.x_long_path__mutmut_3: killed\n"
    )
    # Hand calculation: three killed, one survived: 3 / 4 = 75 %.
    assert mutation_gate(text, ["core"], 70) == [
        "ok    core        75.00 % (killed 3, survived 1)",
        "      survivor mt4plc.textfile.x_long_path__mutmut_2: survived",
    ]


def test_an_unchecked_mutant_fails_the_gate() -> None:
    text = "    mt4plc.app.x.x_f__mutmut_1: killed\n    mt4plc.app.x.x_f__mutmut_2: not checked\n"
    assert mutation_gate(text, ["app"], 0) == [
        "FAIL  app        incomplete run (killed 1, not checked 1)"
    ]


def test_main(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cov = tmp_path / "coverage.json"
    cov.write_text(json.dumps(REPORT), encoding="utf-8")
    assert main(["coverage", str(cov), "--min", "95", "model"]) == 0
    assert capsys.readouterr().out == (
        "branch coverage per package (gate 95 %)\nok    model      100.00 %\ngate passed\n"
    )
    assert main(["coverage", str(cov), "--min", "95", "app"]) == 1
    assert capsys.readouterr().out.endswith("gate FAILED\n")
    results = tmp_path / "results.txt"
    results.write_text(RESULTS, encoding="utf-8")
    assert main(["mutation", str(results), "--min", "85", "model"]) == 0
    assert capsys.readouterr().out.startswith("mutation score per package (gate 85 %)\n")
    assert main(["mutation", str(results), "--min", "85"]) == 1
    with pytest.raises(SystemExit):
        main(["coverage", str(cov), "--min", "95"])


def test_main_prints_the_patterns(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["patterns", "core", "app"]) == 0
    assert capsys.readouterr().out == "mt4plc.errors.*\nmt4plc.textfile.*\nmt4plc.app.*\n"


SUSPICIOUS = """    mt4plc.app.check.x_a__mutmut_1: killed
    mt4plc.app.check.x_a__mutmut_2: suspicious
    mt4plc.config.load.x_b__mutmut_7: suspicious
    mt4plc.app.check.x_a__mutmut_3: survived
    mt4plc.app.check.x_a__mutmut_4: timeout
"""


def test_suspicious_mutants_lists_only_the_suspicious_ones() -> None:
    assert suspicious_mutants(SUSPICIOUS) == [
        "mt4plc.app.check.x_a__mutmut_2",
        "mt4plc.config.load.x_b__mutmut_7",
    ]
    assert suspicious_mutants("    mt4plc.app.x.x_f__mutmut_1: killed\n") == []
    assert suspicious_mutants("") == []


def test_main_suspicious_prints_names_and_needs_no_min(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    results = tmp_path / "results.txt"
    results.write_text(SUSPICIOUS, encoding="utf-8")
    assert main(["suspicious", str(results)]) == 0
    assert capsys.readouterr().out == (
        "mt4plc.app.check.x_a__mutmut_2\nmt4plc.config.load.x_b__mutmut_7\n"
    )
    with pytest.raises(SystemExit):
        main(["mutation", str(results)])


# ====================================================================== fresh mutmut stats

# A mutmut 3.10 stats file, shortened by hand (the keys stats.save_stats writes).
STATS = {
    "tests_by_mangled_function_name": {"mt4plc.app.verify.x__select": ["tests/unit/app/a.py::t1"]},
    "duration_by_test": {"tests/unit/app/a.py::t1": 0.5, "tests/unit/app/b.py::t2": 1.25},
    "stats_time": 42.0,
    "function_hashes": {"mt4plc.app.verify.x__select": "abc"},
    "test_file_hashes": {"tests/unit/app/a.py": "def"},
}


def _write_stats(folder: Path, data: object) -> bytes:
    raw = json.dumps(data, indent=1).encode("utf-8")
    (folder / "mutmut-stats.json").write_bytes(raw)
    return raw


def test_fresh_stats_empties_the_durations_and_keeps_the_rest(tmp_path: Path) -> None:
    raw = _write_stats(tmp_path, STATS)
    message = fresh_stats(tmp_path)
    after = json.loads((tmp_path / "mutmut-stats.json").read_text(encoding="utf-8"))
    assert after["duration_by_test"] == {}
    assert {k: v for k, v in after.items() if k != "duration_by_test"} == {
        k: v for k, v in STATS.items() if k != "duration_by_test"
    }
    assert (tmp_path / "mutmut-stats.json.prev").read_bytes() == raw
    assert message == (
        "fresh-stats: 2 tests forgotten; mutmut traces every test again "
        "(previous stats in mutmut-stats.json.prev)"
    )


def test_fresh_stats_keeps_only_the_last_previous_file(tmp_path: Path) -> None:
    (tmp_path / "mutmut-stats.json.prev").write_bytes(b"older")
    raw = _write_stats(tmp_path, STATS)
    fresh_stats(tmp_path)
    assert (tmp_path / "mutmut-stats.json.prev").read_bytes() == raw


def test_fresh_stats_without_a_stats_file_does_nothing(tmp_path: Path) -> None:
    message = fresh_stats(tmp_path)
    assert message == "fresh-stats: no mutmut-stats.json yet; mutmut collects the stats in full"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("data", [[1, 2], {"stats_time": 1.0}, {"duration_by_test": []}])
def test_fresh_stats_refuses_an_unknown_format_and_leaves_it(tmp_path: Path, data: object) -> None:
    raw = _write_stats(tmp_path, data)
    with pytest.raises(ValueError, match=r"not the mutmut 3\.10 stats format$"):
        fresh_stats(tmp_path)
    assert (tmp_path / "mutmut-stats.json").read_bytes() == raw
    assert not (tmp_path / "mutmut-stats.json.prev").exists()


def test_main_fresh_stats(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _write_stats(tmp_path, STATS)
    assert main(["fresh-stats", str(tmp_path)]) == 0
    assert capsys.readouterr().out.startswith("fresh-stats: 2 tests forgotten;")
    assert json.loads((tmp_path / "mutmut-stats.json").read_text("utf-8"))["duration_by_test"] == {}
