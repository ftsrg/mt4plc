from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from mt4plc.platforms.base import PLATFORMS
from tests.platforms.fake import FAKE

if TYPE_CHECKING:
    from collections.abc import Mapping

    from mt4plc.platforms.base import Platform


@pytest.fixture
def platforms() -> Mapping[str, Platform]:
    """The release registry plus the test-only fake platform."""
    return {**PLATFORMS, "fake": FAKE}
