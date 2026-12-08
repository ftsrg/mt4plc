"""Clean-room cases whose contract changed after they were written (provisional, TODO.md).

The phase 4 code review (M2) changed the harness contract: an FB helper declared with an initial
value or as an array element is now redirected, and an FB helper with no declaration the harness
can redirect (only a pointer or reference to it) is a ``Codesys4MutationError``. The cases below
encode the old quirk. They are not edited here (only the clean-room tester changes their file);
they are marked as strict expected failures until the tester realigns them with
``docs/contracts/codesys-harness.md``. Delete each entry when its case is gone or passes.
"""

from __future__ import annotations

import pytest

CONTRACT_CHANGED = (
    "docs/contracts/codesys-harness.md changed by the phase 4 review (M2); "
    "the clean-room tester realigns this case"
)

PENDING_REALIGNMENT = frozenset(
    {
        "test_harness.py::TestFbHelperDeclarations::test_the_declaration_forms_that_keep_the_original"
        f"[{declaration}]"
        for declaration in (
            "h : FB_Help := (n := 1);",
            "arr : ARRAY [0..1] OF FB_Help;",
            "p : POINTER TO FB_Help;",
            "r : REFERENCE TO FB_Help;",
        )
    }
)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if item.nodeid.rsplit("/", 1)[-1] in PENDING_REALIGNMENT:
            item.add_marker(pytest.mark.xfail(reason=CONTRACT_CHANGED, strict=True))
