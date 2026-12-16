"""Reports: a typed model plus renderers (plan §3.7, §3.8 item 4)."""

from mt4plc.report.html import report_to_html
from mt4plc.report.model import (
    REPORT_SCHEMA,
    AnalysisInfo,
    KillMatrix,
    LineScore,
    MutantEntry,
    Report,
    RunInfo,
    Score,
    ScoreMode,
    SourceView,
    TargetEntry,
    TestsEntry,
    build_report,
    tally,
)
from mt4plc.report.render import report_to_json, report_to_text, target_verdict_to_json

__all__ = [
    "REPORT_SCHEMA",
    "AnalysisInfo",
    "KillMatrix",
    "LineScore",
    "MutantEntry",
    "Report",
    "RunInfo",
    "Score",
    "ScoreMode",
    "SourceView",
    "TargetEntry",
    "TestsEntry",
    "build_report",
    "report_to_html",
    "report_to_json",
    "report_to_text",
    "tally",
    "target_verdict_to_json",
]
