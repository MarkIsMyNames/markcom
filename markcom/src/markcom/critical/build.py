import re
from collections.abc import Sequence
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Final

import yaml

from markcom.critical.settings import CriticalSettings

CMAKE_WORD_SPLIT: Final = re.compile(r"[\s()]+")
DISABLED_PREFIX: Final = "-"
ALL_WARNINGS: Final = "*"
RECURSION_CHECK: Final = "misc-no-recursion"
LENGTH_CHECK: Final = "readability-function-size"
UNSAFE_CHECK: Final = "bugprone-unsafe-functions"
LINE_THRESHOLD: Final = f"{LENGTH_CHECK}.LineThreshold"
CUSTOM_FUNCTIONS: Final = f"{UNSAFE_CHECK}.CustomFunctions"
ALWAYS_REQUIRED: Final = (RECURSION_CHECK, LENGTH_CHECK, UNSAFE_CHECK)


def check_cmake(cmake_files: Sequence[Path], settings: CriticalSettings) -> list[str]:
    return [
        f"{path}: missing {flag}"
        for path in cmake_files
        for words in (set(CMAKE_WORD_SPLIT.split(path.read_text(encoding="utf-8"))),)
        for flag in settings.required_flags
        if flag not in words
    ]


def _enabled(check: str, globs: Sequence[str]) -> bool:
    state = False
    for glob in globs:
        if fnmatchcase(check, glob.removeprefix(DISABLED_PREFIX)):
            state = not glob.startswith(DISABLED_PREFIX)
    return state


def _globs(checks: str) -> list[str]:
    return [glob.strip() for glob in checks.replace("\n", ",").split(",") if glob.strip()]


def _options(config: dict[str, object]) -> dict[str, str]:
    raw: object = config.get("CheckOptions", {})
    if isinstance(raw, list):
        return {str(entry["key"]): str(entry["value"]) for entry in raw}
    if isinstance(raw, dict):
        return {str(key): str(value) for key, value in raw.items()}
    malformed: str = f"CheckOptions is a {type(raw).__name__}"
    raise TypeError(malformed)


def _file_problems(path: Path, settings: CriticalSettings) -> tuple[list[str], dict[str, str]]:
    config: dict[str, object] = yaml.safe_load(path.read_text(encoding="utf-8"))
    options = _options(config)
    checks: object = config.get("Checks")
    if checks is None:
        return [], options
    globs = _globs(str(checks))
    required = [*ALWAYS_REQUIRED, *settings.required_tidy_checks]
    problems = [f"{path}: {check} not enabled" for check in required if not _enabled(check, globs)]
    if config.get("WarningsAsErrors") != ALL_WARNINGS:
        problems.append(f"{path}: warnings are not errors")
    return problems, options


def _option_problems(options: dict[str, str], settings: CriticalSettings) -> list[str]:
    problems: list[str] = []
    threshold = options.get(LINE_THRESHOLD)
    if threshold is None or int(threshold) > settings.max_function_lines:
        problems.append(f"{LINE_THRESHOLD} must be at most {settings.max_function_lines}")
    listed = {entry.split(",")[0].strip() for entry in options.get(CUSTOM_FUNCTIONS, "").split(";")}
    problems += [
        f"{CUSTOM_FUNCTIONS} is missing {name}"
        for name in settings.banned_calls
        if name not in listed
    ]
    return problems


def check_tidy(tidy_files: Sequence[Path], settings: CriticalSettings) -> list[str]:
    problems: list[str] = []
    options: dict[str, str] = {}
    for path in tidy_files:
        file_problems, file_options = _file_problems(path, settings)
        problems += file_problems
        options |= file_options
    return problems + _option_problems(options, settings)
