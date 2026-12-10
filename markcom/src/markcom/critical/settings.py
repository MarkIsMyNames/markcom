from importlib.resources import files
from pathlib import Path
from typing import Final

from markcom.config import StrictModel, load_config

DEFAULTS: Final = Path(str(files(__package__).joinpath("default.json")))


class Allowlists(StrictModel):
    super_loops: list[str]
    callbacks: list[str]
    assertion_exempt: list[str]
    globals: list[str]


class CriticalSettings(StrictModel):
    sources: list[str]
    cppcheck_args: list[str]
    assertion_names: list[str]
    assertion_define: str
    assertion_header: str
    dynamic_calls: list[str]
    allowlists: Allowlists


class FixedRules(StrictModel):
    max_function_lines: int
    min_assertions: int
    banned_calls: list[str]


def load_fixed_rules() -> FixedRules:
    return load_config(DEFAULTS, FixedRules)
