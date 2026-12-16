"""config/load.py: mt4plc.toml (plan §3.1). Rule 1 (platform) first; structure; rules 4 and 5."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from mt4plc.config import Config, MutationConfig, Target, load_config, parse_config, parse_settings
from mt4plc.errors import EXIT_PLATFORM_NOT_SUPPORTED, EXIT_USAGE, ConfigError, PlatformNotSupported
from mt4plc.platforms.base import PLATFORMS, PlatformSettings
from mt4plc.platforms.codesys import CodesysSettings
from tests.platforms.fake import FakeSettings
from tests.support import exact

if TYPE_CHECKING:
    from collections.abc import Mapping

    from mt4plc.platforms.base import Platform

MATIEC_MESSAGE = "MatIEC projects are not supported yet (planned for release 2)."
R6_CONFIG = Path(__file__).parents[2] / "fixtures" / "reference" / "R6_handmade" / "mt4plc.toml"

MINIMAL = """\
[project]
platform = "fake"
path = "src"

[[target]]
fb = "FB_A"
test = "TS_A"
"""
NO_TARGET = MINIMAL.split("[[target]]", maxsplit=1)[0]


def _parse(text: str, platforms: Mapping[str, Platform], name: str = "mt4plc.toml") -> Config:
    return parse_config(text.encode("utf-8"), Path("/proj") / name, platforms)


def _error(text: str, platforms: Mapping[str, Platform]) -> str:
    with pytest.raises(ConfigError) as info:
        _parse(text, platforms)
    assert info.value.exit_code == EXIT_USAGE
    return str(info.value)


# ---------------------------------------------------------------------- rule 1: platform first


def test_matiec_is_rejected_with_the_exact_message_and_exit_code_5() -> None:
    text = '[project]\nplatform = "matiec"\npath = "x"\n[[target]]\nfb = "A"\ntest = "B"\n'
    with pytest.raises(PlatformNotSupported) as info:
        parse_config(text.encode(), Path("mt4plc.toml"), PLATFORMS)
    assert str(info.value) == MATIEC_MESSAGE
    assert info.value.exit_code == EXIT_PLATFORM_NOT_SUPPORTED == 5


@pytest.mark.parametrize(
    "rest",
    [
        "",  # no path, no targets
        "bogus = 1\n[nonsense]\nx = 2\n[codesys]\ngateway = 3\n",  # every later rule broken
        "[[target]]\nfb = 3\n[[target]]\nfb = 3\n",
    ],
)
def test_matiec_is_rejected_before_any_other_validation(rest: str) -> None:
    text = '[project]\nplatform = "matiec"\n' + rest
    with pytest.raises(PlatformNotSupported, match=r"^MatIEC projects are not supported yet"):
        parse_config(text.encode(), Path("mt4plc.toml"), PLATFORMS)


def test_unknown_platform_lists_the_valid_ones(platforms: Mapping[str, Platform]) -> None:
    message = _error('[project]\nplatform = "plcopen"\n', platforms)
    assert message == "mt4plc.toml: unknown platform 'plcopen'; valid platforms: codesys, fake"


def test_unknown_platform_in_release_1_lists_codesys_only() -> None:
    with pytest.raises(ConfigError, match=r"valid platforms: codesys$"):
        parse_config(b'[project]\nplatform = "x"\n', Path("mt4plc.toml"), PLATFORMS)


@pytest.mark.parametrize(
    "text",
    ["", "[project]\n", 'project = "codesys"\n', "[project]\nplatform = 1\n"],
)
def test_missing_or_non_string_platform(text: str, platforms: Mapping[str, Platform]) -> None:
    message = _error(text, platforms)
    assert "valid platforms: codesys, fake" in message
    assert "platform" in message


def test_platform_is_checked_before_the_rest(platforms: Mapping[str, Platform]) -> None:
    assert "unknown platform" in _error('[project]\nplatform = "x"\n[nonsense]\n', platforms)


def test_invalid_toml(platforms: Mapping[str, Platform]) -> None:
    assert _error("[project\n", platforms).startswith("mt4plc.toml: not valid TOML:")
    with pytest.raises(ConfigError, match="not valid TOML"):
        parse_config(b"\xff\xfe", Path("mt4plc.toml"), platforms)


# ---------------------------------------------------------------------- structure


def test_minimal_config(platforms: Mapping[str, Platform]) -> None:
    config = _parse(MINIMAL, platforms)
    assert config.platform is platforms["fake"]
    assert config.targets == (Target(fb="FB_A", test="TS_A"),)
    assert config.mutation == MutationConfig(("AOR", "ROR", "LCR"), skip_division_mod=True)
    assert config.settings == FakeSettings()
    assert config.path == Path("/proj/mt4plc.toml")
    assert config.root == Path("/proj")
    assert config.project_path == (Path("/proj") / "src").resolve()


def test_config_hash_is_sha256_of_the_file_bytes(platforms: Mapping[str, Platform]) -> None:
    # sha256 of the bytes, computed independently with hashlib on the same input.
    import hashlib

    expected = "sha256:" + hashlib.sha256(MINIMAL.encode()).hexdigest()
    assert _parse(MINIMAL, platforms).config_hash == expected
    assert _parse(MINIMAL + "\n", platforms).config_hash != expected


def test_reads_the_r6_fixture_config() -> None:
    config = load_config(R6_CONFIG, PLATFORMS)
    assert config.platform.name == "codesys"
    assert config.project_path == (R6_CONFIG.parent / "R6_handmade.fbsdev").resolve()
    assert config.targets == (
        Target("FB_Valve", ("Fn_Clamp",), test="TS_Valve"),
        Target("FB_Pump", ("Fn_Clamp",), test="TS_Pump"),
    )
    assert config.mutation == MutationConfig(("AOR", "ROR", "LCR"), True)
    assert config.settings == CodesysSettings(gateway="Gateway-1", device="0001")


def test_load_config_missing_file(tmp_path: Path) -> None:
    missing = tmp_path / "missing.toml"
    with pytest.raises(ConfigError, match=exact(f"cannot read {missing}: {os.strerror(2)}")):
        load_config(missing, PLATFORMS)


def test_target_with_plan_and_helpers(platforms: Mapping[str, Platform]) -> None:
    text = MINIMAL.replace(
        'test = "TS_A"', 'plan = "plans/a.csv"\nmutate_helpers = ["Fn_X", "Fn_Y"]'
    )
    config = _parse(text, platforms)
    target = config.targets[0]
    assert target == Target("FB_A", ("Fn_X", "Fn_Y"), test=None, plan="plans/a.csv")
    assert config.target("fb_a") is target
    assert config.target("FB_B") is None


def test_target_ownership_is_case_insensitive() -> None:
    target = Target("FB_A", ("Fn_X",), test="TS_A")
    assert target.owns("fb_a")
    assert target.owns("FN_X")
    assert not target.owns("TS_A")
    assert target.mutated_pous == ("FB_A", "Fn_X")


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ('[project]\nplatform = "fake"\n', r"\[project\]: path is required"),
        (MINIMAL.replace('path = "src"', 'path = ""'), "path must be a non-empty string"),
        (MINIMAL.replace('path = "src"', "path = 3"), "path must be a non-empty string"),
        (MINIMAL + "[project.extra]\n", "unknown key 'extra'; valid keys: platform, path"),
        (NO_TARGET, r"at least one \[\[target\]\] is required"),
        ("target = 1\n" + NO_TARGET, r"at least one \[\[target\]\]"),
        ("target = [1]\n" + NO_TARGET, r"\[\[target\]\] #1: expected a table"),
        (MINIMAL.replace('fb = "FB_A"', ""), r"#1: fb is required"),
        (MINIMAL.replace('fb = "FB_A"', 'fb = " "'), "fb must be a non-empty string"),
        (MINIMAL.replace('test = "TS_A"', ""), r"#1 \(FB_A\): set exactly one of test and plan"),
        (MINIMAL + 'plan = "p.csv"\n', r"#1 \(FB_A\): set exactly one of test and plan"),
        (
            MINIMAL + "tests = 1\n",
            "unknown key 'tests'; valid keys: fb, mutate_helpers, test, plan",
        ),
        (MINIMAL + 'mutate_helpers = "Fn"\n', "mutate_helpers must be a list of non-empty strings"),
        (MINIMAL + 'mutate_helpers = [""]\n', "mutate_helpers must be a list of non-empty strings"),
        (MINIMAL + "mutate_helpers = [1]\n", "mutate_helpers must be a list of non-empty strings"),
        (MINIMAL + "[nonsense]\n", r"unknown section \[nonsense\]"),
        (MINIMAL + "[codesys]\n", r'\[codesys\] is only valid when platform = "codesys"'),
        (MINIMAL + "[matiec]\n", r'\[matiec\] is only valid when platform = "matiec"'),
        ("mutation = 1\n" + MINIMAL, r"\[mutation\] must be a table"),
        (MINIMAL + "[mutation]\nops = 1\n", "unknown key 'ops'"),
        (MINIMAL + "[mutation]\noperators = []\n", "operators must not be empty"),
        (
            MINIMAL + '[mutation]\noperators = ["SDL"]\n',
            "unknown operator 'SDL'; valid operators: AOR, ROR, LCR",
        ),
        (MINIMAL + '[mutation]\noperators = ["ror"]\n', "unknown operator 'ror'"),
        (
            MINIMAL + '[mutation]\nskip_division_mod = "yes"\n',
            "skip_division_mod must be true or false",
        ),
        (MINIMAL + "[fake]\nx = 1\n", r"\[fake\]: unknown key 'x'; valid keys: $"),
        ("fake = 1\n" + MINIMAL, r"\[fake\]: expected a table"),
    ],
)
def test_structure_errors(text: str, message: str, platforms: Mapping[str, Platform]) -> None:
    with pytest.raises(ConfigError, match=message):
        _parse(text, platforms)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ('[project]\nplatform = "fake"\n', "mt4plc.toml: [project]: path is required"),
        (
            MINIMAL.replace('path = "src"', 'path = ""'),
            "mt4plc.toml: [project]: path must be a non-empty string",
        ),
        (
            MINIMAL + "[project.extra]\n",
            "mt4plc.toml: [project]: unknown key 'extra'; valid keys: platform, path",
        ),
        (NO_TARGET, "mt4plc.toml: at least one [[target]] is required"),
        ("target = [1]\n" + NO_TARGET, "mt4plc.toml: [[target]] #1: expected a table"),
        (MINIMAL.replace('fb = "FB_A"', ""), "mt4plc.toml: [[target]] #1: fb is required"),
        (
            MINIMAL.replace('fb = "FB_A"', 'fb = " "'),
            "mt4plc.toml: [[target]] #1: fb must be a non-empty string",
        ),
        (
            MINIMAL + "tests = 1\n",
            "mt4plc.toml: [[target]] #1: unknown key 'tests'; "
            "valid keys: fb, mutate_helpers, test, plan",
        ),
        (
            MINIMAL + "mutate_helpers = 1\n",
            "mt4plc.toml: [[target]] #1: mutate_helpers must be a list of non-empty strings",
        ),
        (
            MINIMAL.replace('test = "TS_A"', "test = 1"),
            "mt4plc.toml: [[target]] #1: test must be a non-empty string",
        ),
        (
            MINIMAL + "plan = 1\n",
            "mt4plc.toml: [[target]] #1: plan must be a non-empty string",
        ),
        (
            MINIMAL.replace('test = "TS_A"', ""),
            "mt4plc.toml: [[target]] #1 (FB_A): set exactly one of test and plan",
        ),
        (
            MINIMAL + '[[target]]\nfb = "FB_B"\n',
            "mt4plc.toml: [[target]] #2 (FB_B): set exactly one of test and plan",
        ),
        ("mutation = 1\n" + MINIMAL, "mt4plc.toml: [mutation] must be a table"),
        (
            MINIMAL + "[mutation]\nops = 1\n",
            "mt4plc.toml: [mutation]: unknown key 'ops'; valid keys: operators, skip_division_mod",
        ),
        (
            MINIMAL + "[mutation]\noperators = 1\n",
            "mt4plc.toml: [mutation]: operators must be a list of non-empty strings",
        ),
        (
            MINIMAL + "[mutation]\noperators = []\n",
            "mt4plc.toml: [mutation]: operators must not be empty",
        ),
        (
            MINIMAL + '[mutation]\noperators = ["SDL"]\n',
            "mt4plc.toml: [mutation]: unknown operator 'SDL'; valid operators: AOR, ROR, LCR",
        ),
        (
            MINIMAL + "[mutation]\nskip_division_mod = 1\n",
            "mt4plc.toml: [mutation]: skip_division_mod must be true or false",
        ),
        (
            MINIMAL + "[fake]\nx = 1\n",
            "mt4plc.toml: [fake]: unknown key 'x'; valid keys: ",
        ),
        (
            MINIMAL + "[codesys]\n",
            'mt4plc.toml: [codesys] is only valid when platform = "codesys" '
            '(this project is "fake")',
        ),
        (MINIMAL + "[nonsense]\n", "mt4plc.toml: unknown section [nonsense]"),
        (
            '[project]\nplatform = "fake"\npath = "src"\n',
            "mt4plc.toml: at least one [[target]] is required",
        ),
        (
            "[project]\n",
            "mt4plc.toml: [project] platform is missing; valid platforms: codesys, fake",
        ),
    ],
)
def test_error_messages_in_full(text: str, message: str, platforms: Mapping[str, Platform]) -> None:
    """Every message starts with the file name and names the section and key it is about."""
    assert _error(text, platforms) == message


def test_settings_errors_name_the_platform_section() -> None:
    base = MINIMAL.replace('"fake"', '"codesys"')
    with pytest.raises(ConfigError) as info:
        parse_config(base.encode(), Path("/proj/mt4plc.toml"), PLATFORMS)
    assert str(info.value) == "mt4plc.toml: [codesys]: gateway is required"


def test_error_messages_name_the_file(platforms: Mapping[str, Platform]) -> None:
    with pytest.raises(ConfigError, match=r"^project\.toml: unknown section \[x\]$"):
        _parse(MINIMAL + "[x]\n", platforms, name="project.toml")


def test_mutation_section(platforms: Mapping[str, Platform]) -> None:
    text = MINIMAL + '[mutation]\noperators = ["ROR"]\nskip_division_mod = false\n'
    assert _parse(text, platforms).mutation == MutationConfig(("ROR",), skip_division_mod=False)
    assert _parse(MINIMAL + "[mutation]\n", platforms).mutation == MutationConfig()


# ---------------------------------------------------------------------- rules 4 and 5


def test_rule_5_an_fb_is_the_target_of_one_target_only(platforms: Mapping[str, Platform]) -> None:
    text = MINIMAL + '[[target]]\nfb = "fb_a"\ntest = "TS_B"\n'
    assert _error(text, platforms) == "mt4plc.toml: fb_a is the fb of more than one [[target]]"


def test_rule_5_allows_an_fb_in_another_targets_helpers(platforms: Mapping[str, Platform]) -> None:
    text = MINIMAL + '[[target]]\nfb = "FB_B"\nmutate_helpers = ["FB_A"]\ntest = "TS_B"\n'
    assert len(_parse(text, platforms).targets) == 2


def test_rule_4_helpers_exclude_the_targets_own_fb(platforms: Mapping[str, Platform]) -> None:
    text = MINIMAL + 'mutate_helpers = ["Fn_X", "fb_a"]\n'
    assert _error(text, platforms) == (
        "mt4plc.toml: target FB_A: mutate_helpers must not contain its own fb"
    )


def test_rule_4_helpers_exclude_any_test_fb(platforms: Mapping[str, Platform]) -> None:
    text = MINIMAL + '[[target]]\nfb = "FB_B"\nmutate_helpers = ["ts_a"]\ntest = "TS_B"\n'
    assert _error(text, platforms) == (
        "mt4plc.toml: target FB_B: mutate_helpers must not contain the test FB ts_a"
    )


# ---------------------------------------------------------------------- platform settings


def test_codesys_settings_are_required_strings() -> None:
    base = MINIMAL.replace('"fake"', '"codesys"')
    with pytest.raises(ConfigError, match=r"\[codesys\]: gateway is required"):
        parse_config(base.encode(), Path("mt4plc.toml"), PLATFORMS)
    text = base + '[codesys]\ngateway = "Gateway-1"\ndevice = 1\n'
    with pytest.raises(ConfigError, match=r"\[codesys\]: device must be of type str"):
        parse_config(text.encode(), Path("mt4plc.toml"), PLATFORMS)
    text = base + '[codesys]\ngateway = "Gateway-1"\ndevice = "0001"\n'
    config = parse_config(text.encode(), Path("mt4plc.toml"), PLATFORMS)
    assert config.settings == CodesysSettings("Gateway-1", "0001")


def test_parse_settings_types_and_defaults() -> None:
    from dataclasses import dataclass

    @dataclass(frozen=True)
    class Sample(PlatformSettings):
        name: str
        retries: int = 3
        verbose: bool = False

    assert parse_settings(Sample, {"name": "x"}, "w") == Sample("x", 3, False)
    assert parse_settings(Sample, {"name": "x", "retries": 5, "verbose": True}, "w") == Sample(
        "x", 5, True
    )
    with pytest.raises(ConfigError, match="w: retries must be of type int"):
        parse_settings(Sample, {"name": "x", "retries": True}, "w")
    with pytest.raises(ConfigError, match="w: verbose must be of type bool"):
        parse_settings(Sample, {"name": "x", "verbose": 1}, "w")
    with pytest.raises(ConfigError, match="w: unknown key 'x'; valid keys: name, retries, verbose"):
        parse_settings(Sample, {"name": "x", "x": 1}, "w")
