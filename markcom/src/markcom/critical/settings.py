from markcom.config import StrictModel


class Allowlists(StrictModel):
    super_loops: list[str]
    callbacks: list[str]
    assertion_exempt: list[str]
    globals: list[str]


class CriticalSettings(StrictModel):
    sources: list[str]
    cmake_files: list[str]
    tidy_files: list[str]
    required_flags: list[str]
    required_tidy_checks: list[str]
    assertion_names: list[str]
    assertion_define: str
    assertion_header: str
    dynamic_calls: list[str]
    banned_calls: list[str]
    max_function_lines: int
    min_assertions: int
    cppcheck_args: list[str]
    allowlists: Allowlists
