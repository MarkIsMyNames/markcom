from pathlib import Path
from typing import Final

from markcom.config import StrictModel, load_config

DEFAULTS: Final = Path(__file__).with_name("default.json")


class Allowlists(StrictModel):
    super_loops: list[str]
    callbacks: list[str]
    assertion_exempt: list[str]
    globals: list[str]


class Deviation(StrictModel):
    # a cppcheck id (misra-c2012-8.7) or a SafeLint rule name (side_effects)
    rule: str
    # glob relative to critical.json's folder
    files: str
    reason: str


class CriticalSettings(StrictModel):
    sources: list[str]
    # globs taken back out of sources: tests, vendored code
    exclude: list[str]
    # relative to critical.json, needed only for C: cppcheck takes each source's include paths
    # and defines from it
    compile_commands: str | None = None
    dynamic_calls: list[str]
    assertion_names: list[str]
    allowlists: Allowlists
    deviations: list[Deviation]


class PowerOfTenLimits(StrictModel):
    max_function_lines: int
    min_assertions: int
    assertion_names: list[str]


def load_limits() -> PowerOfTenLimits:
    return load_config(DEFAULTS, PowerOfTenLimits)
