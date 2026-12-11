"""Clean-room tests of the counit "Mutation triage clauses (checkpoint 3)": CU-U1.

docs/contracts/counit.md. Fixed examples: the clause says the Hypothesis test of alphanumeric
names finds such a name only by chance.
"""

from __future__ import annotations

import pytest

from mt4plc.platforms.codesys.counit import sanitize_iec_identifier


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("X_aX", "X_aX"),  # the contract's examples
        ("_X_", "X"),
        ("X", "X"),  # `X` stays at either end
        ("aX", "aX"),
        ("Xa", "Xa"),
        ("XaX", "XaX"),
        ("X_X", "X_X"),
        ("__X__", "X"),  # only underscores are removed from the two ends
        ("_aX", "aX"),
        ("Xa_", "Xa"),
        ("Y_aY_", "Y_aY"),
    ],
)
def test_cu_u1_only_underscores_are_stripped_from_the_ends(name: str, expected: str) -> None:
    assert sanitize_iec_identifier(name) == expected
