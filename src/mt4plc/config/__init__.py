"""``mt4plc.toml``: schema, validation, platform dispatch (incl. the ``PLANNED`` rejection)."""

from mt4plc.config.load import load_config, parse_config, parse_settings
from mt4plc.config.schema import Config, MutationConfig, Target
from mt4plc.config.validate import resolve_name, validate_objects

__all__ = [
    "Config",
    "MutationConfig",
    "Target",
    "load_config",
    "parse_config",
    "parse_settings",
    "resolve_name",
    "validate_objects",
]
