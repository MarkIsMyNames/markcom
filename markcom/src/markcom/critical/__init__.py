import os
from pathlib import Path

from markcom.commands import SubprocessRunner
from markcom.config import load_config
from markcom.critical.build import check_cmake, check_tidy
from markcom.critical.misra import check_misra, find_programs
from markcom.critical.settings import CriticalSettings
from markcom.critical.source import check_sources


def _matching(root: Path, patterns: list[str]) -> list[Path]:
    found: list[Path] = []
    for pattern in patterns:
        matches = sorted(root.glob(pattern))
        if not matches:
            nothing: str = f"{pattern} matches no file under {root}"
            raise FileNotFoundError(nothing)
        found += matches
    return found


def check_project(settings_path: Path) -> dict[str, list[str]]:
    settings = load_config(settings_path, CriticalSettings)
    root = settings_path.resolve().parent
    sources = _matching(root, settings.sources)
    runner = SubprocessRunner(find_programs(), os.environ)
    findings = {
        "misra": check_misra(runner, sources, root, settings.cppcheck_args),
        "cmake": check_cmake(_matching(root, settings.cmake_files), settings),
        "clang_tidy": check_tidy(_matching(root, settings.tidy_files), settings),
        **check_sources(sources, root, settings),
    }
    return {check: found for check, found in findings.items() if found}
