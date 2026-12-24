from pathlib import Path
from typing import Final

from markcom.config import StrictModel, load_config

DEFAULTS: Final = Path(__file__).with_name("default.json")


class CRules(StrictModel):
    max_function_lines: int
    min_assertions: int
    banned_calls: list[str]
    assertion_names: list[str]
    assertion_define: str
    assertion_header: str


def load_c_rules() -> CRules:
    return load_config(DEFAULTS, CRules)
