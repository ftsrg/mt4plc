"""The parsed ``mt4plc.toml`` (plan §3.1)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mt4plc.platforms.base import Platform, PlatformSettings

DEFAULT_OPERATORS = ("AOR", "ROR", "LCR")


@dataclass(frozen=True)
class Target:
    """One ``[[target]]``: an FB under test, its helpers to mutate, and its tests or plan.

    Exactly one of ``test`` (a test FB name in the project) and ``plan`` (a test plan file,
    relative to the config file) is set.
    """

    fb: str
    mutate_helpers: tuple[str, ...] = ()
    test: str | None = None
    plan: str | None = None

    def owns(self, pou: str) -> bool:
        """Whether this target evaluates mutants in ``pou`` (plan §3.3a); case-insensitive."""
        return pou.upper() in {name.upper() for name in (self.fb, *self.mutate_helpers)}

    @property
    def mutated_pous(self) -> tuple[str, ...]:
        return (self.fb, *self.mutate_helpers)


@dataclass(frozen=True)
class MutationConfig:
    """``[mutation]``. *Provisional defaults:* all operators; ``skip_division_mod = true``."""

    operators: tuple[str, ...] = DEFAULT_OPERATORS
    skip_division_mod: bool = True


@dataclass(frozen=True)
class Config:
    path: Path  # the config file
    config_hash: str  # sha256 of the config file's bytes
    platform: Platform
    project_path: Path  # absolute
    targets: tuple[Target, ...]
    mutation: MutationConfig
    settings: PlatformSettings

    @property
    def root(self) -> Path:
        return self.path.parent

    def target(self, fb: str) -> Target | None:
        return next((t for t in self.targets if t.fb.upper() == fb.upper()), None)
