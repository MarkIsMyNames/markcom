from pathlib import Path

from markcom.config import StrictModel, load_config

CONFIG_PATH: Path = Path(__file__).with_name("config.json")


class Allowlists(StrictModel):
    super_loops: list[str]
    callbacks: list[str]
    assertion_exempt: list[str]
    globals: list[str]


class Deviation(StrictModel):
    # a cppcheck id (misra-c2012-8.7), a SafeLint rule name (side_effects) or indirect_recursion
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


class SafelintRules(StrictModel):
    # on in SafeLint's defaults; markcom's loop_bounds is stricter
    off: list[str]
    # off in SafeLint's defaults, by the Power of Ten rule each checks;
    # each runs only on the languages it knows
    on: dict[str, list[str]]


class CRules(StrictModel):
    banned_calls: list[str]
    assertion_names: list[str]
    assertion_define: str
    assertion_header: str


class CriticalConfig(StrictModel):
    """The rules every project is held to, unlike its own critical.json."""

    # SafeLint's names for them
    languages: list[str]
    max_function_lines: int
    min_assertions: int
    assertion_names: list[str]
    safelint: SafelintRules
    c: CRules


CONFIG: CriticalConfig = load_config(CONFIG_PATH, CriticalConfig)
