"""Use cases (plan §3.8): all behaviour lives here; ``cli/`` only parses arguments and prints.

Every use case takes the config path and :class:`Services` (platform registry, ``on_event``
callback, clock, process identity), and returns a result object with ``to_json()``.
"""

from mt4plc.app.check import CheckOutcome, InitResult, check, init
from mt4plc.app.events import Event, EventSink
from mt4plc.app.mutants import GenerateResult, MutantRow, exclude, generate_mutants, list_mutants
from mt4plc.app.plans import plan_import, plan_merge, plan_render
from mt4plc.app.reporting import report
from mt4plc.app.run import RunOutcome, run
from mt4plc.app.selection import Selection
from mt4plc.app.verify import VerifyOutcome, verify_plcverif
from mt4plc.app.workspace import Services

__all__ = [
    "CheckOutcome",
    "Event",
    "EventSink",
    "GenerateResult",
    "InitResult",
    "MutantRow",
    "RunOutcome",
    "Selection",
    "Services",
    "VerifyOutcome",
    "check",
    "exclude",
    "generate_mutants",
    "init",
    "list_mutants",
    "plan_import",
    "plan_merge",
    "plan_render",
    "report",
    "run",
    "verify_plcverif",
]
