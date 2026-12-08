"""Script engine: contract clauses the copied code does not meet (findings, not xfail).

Each test follows docs/contracts/codesys-scriptengine.md literally. Everything else of the
clean-room suite is in tests/unit/platforms/codesys/test_scriptengine.py.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.unit.platforms.codesys.test_scriptengine import _record, _run_job, windows_only


@windows_only
@pytest.mark.parametrize(
    "job",
    [
        "# -*- coding: utf-8 -*-\nx = 1\n",  # declared on line 1
        "#!/usr/bin/env python\n# coding: utf-8\nx = 1\n",  # declared on line 2
    ],
)
def test_no_coding_line_is_added_when_one_of_the_first_two_lines_declares_it(
    tmp_path: Path, job: str
) -> None:
    # Contract: _run_script "prepends ... a `# -*- coding: utf-8 -*-` line unless one of the first
    # two lines already declares it". The given script declares it itself; the file holds the
    # declaration twice.
    _run_job(tmp_path, job)
    text = bytes.fromhex(_record(tmp_path)["script_hex"]).decode("utf-8")
    found = [line for line in text.splitlines() if re.search(r"coding[:=]\s*utf-8", line)]
    assert len(found) == 1, found
