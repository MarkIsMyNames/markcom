from markcom.config import StrictModel


class Allowlists(StrictModel):
    super_loops: list[str]
    callbacks: list[str]
    assertion_exempt: list[str]
    globals: list[str]


class NasaSettings(StrictModel):
    assertion_names: list[str]
    assertion_define: str
    assertion_header: str
    banned_calls: list[str]
    heap_calls: list[str]
    dynamic_calls: list[str]
    init_suffix: str
    max_function_lines: int
    min_assertions: int
    allowlists: Allowlists
