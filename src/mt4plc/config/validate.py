"""Config rules that need the project (plan §3.1, rules 2, 3, 6), via the ``Project`` protocol.

* Rule 2: every named object (``fb``, ``mutate_helpers``, ``test``) exists exactly once;
  lookup is case-insensitive and ambiguity is refused (``Project.resolve``).
* Rule 3, platform-neutral part: ``fb`` and ``test`` are function blocks. The platform's own part
  is ``Platform.validate_target``, run for every target after the neutral rules (on ``codesys``:
  ``test`` extends ``FB_TestSuite`` and declares exactly one instance of ``fb``).
* Rule 6: a ``VAR_IN_OUT`` in ``fb`` is reported as unsupported.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from mt4plc.errors import ConfigError
from mt4plc.model import PouKind
from mt4plc.platforms.base import AmbiguousName, UnknownName

if TYPE_CHECKING:
    from mt4plc.config.schema import Config
    from mt4plc.model import SourceRef
    from mt4plc.platforms.base import Project


def resolve_name(project: Project, name: str, role: str) -> SourceRef:
    """``project.resolve(name)``, with resolve errors turned into config errors."""
    try:
        return project.resolve(name)
    except UnknownName:
        raise ConfigError(f"{role} {name} does not exist in the project") from None
    except AmbiguousName:
        raise ConfigError(f"{role} {name} is ambiguous: the project has more than one") from None


def validate_objects(config: Config, project: Project) -> None:
    for target in config.targets:
        fb = resolve_name(project, target.fb, "fb")
        fb_interface = project.interface(fb)
        if fb_interface.kind is not PouKind.FUNCTION_BLOCK:
            raise ConfigError(f"fb {target.fb} is a {fb_interface.kind}, not a FUNCTION_BLOCK")
        if fb_interface.in_outs:
            names = ", ".join(v.name for v in fb_interface.in_outs)
            raise ConfigError(f"fb {target.fb} has VAR_IN_OUT ({names}); this is not supported yet")
        for helper in target.mutate_helpers:
            resolve_name(project, helper, "mutate_helpers entry")
        if target.test is not None:
            test = resolve_name(project, target.test, "test")
            kind = project.interface(test).kind
            if kind is not PouKind.FUNCTION_BLOCK:
                raise ConfigError(f"test {target.test} is a {kind}, not a FUNCTION_BLOCK")
        config.platform.validate_target(project, target)
