"""Reports: a typed model plus renderers (plan §3.7, §3.8 item 4)."""

from mt4plc.report.model import (
    REPORT_SCHEMA,
    MutantEntry,
    Report,
    Score,
    ScoreMode,
    TargetEntry,
    build_report,
    tally,
)
from mt4plc.report.render import report_to_json, report_to_text

__all__ = [
    "REPORT_SCHEMA",
    "MutantEntry",
    "Report",
    "Score",
    "ScoreMode",
    "TargetEntry",
    "build_report",
    "report_to_json",
    "report_to_text",
    "tally",
]
