"""config/validate.py: rules 2, 3 (platform-neutral part) and 6, through the Project protocol."""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from mt4plc.config import parse_config, validate_objects
from mt4plc.errors import ConfigError
from tests.platforms.fake import FakeProject

if TYPE_CHECKING:
    from collections.abc import Mapping

    from mt4plc.config import Target
    from mt4plc.platforms.base import Platform, Project

SOURCES = {
    "a.st": "\n".join(
        [
            "FUNCTION_BLOCK FB_A",
            "VAR_INPUT",
            "    x : INT;",
            "END_VAR",
            "x := x + 1;",
            "END_FUNCTION_BLOCK",
            "FUNCTION Fn_X : INT",
            "Fn_X := 1;",
            "END_FUNCTION",
            "FUNCTION_BLOCK TS_A",
            "END_FUNCTION_BLOCK",
            "PROGRAM PLC_PRG",
            "END_PROGRAM",
            "FUNCTION_BLOCK FB_IO",
            "VAR_IN_OUT",
            "    buf : INT;",
            "    len : INT;",
            "END_VAR",
            "END_FUNCTION_BLOCK",
            "",
        ]
    ),
    "b.st": "FUNCTION Fn_Dup : INT\nEND_FUNCTION\n",
    "c.st": "FUNCTION fn_dup : INT\nEND_FUNCTION\n",
}
PROJECT = FakeProject(SOURCES)


def _validate(target: str, platforms: Mapping[str, Platform]) -> None:
    text = f'[project]\nplatform = "fake"\npath = "src"\n[[target]]\n{target}\n'
    validate_objects(parse_config(text.encode(), Path("mt4plc.toml"), platforms), PROJECT)


def test_a_valid_target(platforms: Mapping[str, Platform]) -> None:
    _validate('fb = "fb_a"\nmutate_helpers = ["FN_X"]\ntest = "ts_a"', platforms)


def test_a_plan_target_needs_no_test_fb(platforms: Mapping[str, Platform]) -> None:
    _validate('fb = "FB_A"\nplan = "p.csv"', platforms)


@pytest.mark.parametrize(
    ("target", "message"),
    [
        ('fb = "FB_Missing"\ntest = "TS_A"', "^fb FB_Missing does not exist in the project$"),
        ('fb = "FB_A"\ntest = "TS_Missing"', "^test TS_Missing does not exist in the project$"),
        (
            'fb = "FB_A"\nmutate_helpers = ["Fn_Missing"]\ntest = "TS_A"',
            "^mutate_helpers entry Fn_Missing does not exist in the project$",
        ),
        (
            'fb = "FB_A"\nmutate_helpers = ["Fn_Dup"]\ntest = "TS_A"',
            "^mutate_helpers entry Fn_Dup is ambiguous: the project has more than one$",
        ),
        ('fb = "Fn_X"\ntest = "TS_A"', "^fb Fn_X is a FUNCTION, not a FUNCTION_BLOCK$"),
        ('fb = "FB_A"\ntest = "PLC_PRG"', "^test PLC_PRG is a PROGRAM, not a FUNCTION_BLOCK$"),
        (
            'fb = "FB_IO"\ntest = "TS_A"',
            r"^fb FB_IO has VAR_IN_OUT \(buf, len\); this is not supported yet$",
        ),
    ],
)
def test_rule_violations(target: str, message: str, platforms: Mapping[str, Platform]) -> None:
    with pytest.raises(ConfigError, match=message):
        _validate(target, platforms)


def test_the_platform_checks_every_target_after_the_neutral_rules(
    platforms: Mapping[str, Platform],
) -> None:
    seen: list[tuple[Project, str]] = []

    def validate_target(project: Project, target: Target) -> None:
        seen.append((project, target.fb))

    own = {"fake": dataclasses.replace(platforms["fake"], validate_target=validate_target)}
    text = "\n".join(
        [
            "[project]",
            'platform = "fake"',
            'path = "src"',
            "[[target]]",
            'fb = "FB_A"',
            'test = "TS_A"',
            "[[target]]",
            'fb = "FB_IO"',
            'plan = "p.csv"',
            "",
        ]
    )
    # FB_IO breaks rule 6 (VAR_IN_OUT): the neutral rules come first, so the platform's rule sees
    # only the first target.
    with pytest.raises(ConfigError, match=r"^fb FB_IO has VAR_IN_OUT"):
        validate_objects(parse_config(text.encode(), Path("mt4plc.toml"), own), PROJECT)
    assert seen == [(PROJECT, "FB_A")]
    seen.clear()
    valid = text.replace('"FB_IO"', '"TS_A"')
    validate_objects(parse_config(valid.encode(), Path("mt4plc.toml"), own), PROJECT)
    assert seen == [(PROJECT, "FB_A"), (PROJECT, "TS_A")]


def test_a_platform_rule_error_is_raised(platforms: Mapping[str, Platform]) -> None:
    def validate_target(project: Project, target: Target) -> None:
        raise ConfigError(f"test {target.test} breaks the platform rule")

    own = {"fake": dataclasses.replace(platforms["fake"], validate_target=validate_target)}
    with pytest.raises(ConfigError, match=r"^test TS_A breaks the platform rule$"):
        _validate('fb = "FB_A"\ntest = "TS_A"', own)


def test_the_default_platform_rule_accepts_everything(platforms: Mapping[str, Platform]) -> None:
    from mt4plc.platforms.base import no_extra_rules

    assert platforms["fake"].validate_target is no_extra_rules
