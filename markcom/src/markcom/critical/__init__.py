import os
from pathlib import Path

from markcom.commands import SubprocessRunner
from markcom.config import load_config
from markcom.critical.findings import Check, DeviationUse
from markcom.critical.settings import CriticalSettings, load_fixed_rules
from markcom.critical.source import check_sources
from markcom.critical.static_analysis import PROGRAMS, check_cppcheck


def _matching(base: Path, patterns: list[str], exclude: list[str]) -> list[Path]:
    found: list[Path] = []
    for pattern in patterns:
        matches = sorted({path.resolve() for path in base.glob(pattern)})
        if not matches:
            nothing: str = f"{pattern} matches no file from {base}"
            raise FileNotFoundError(nothing)
        found += matches
    excluded = {path.resolve() for pattern in exclude for path in base.glob(pattern)}
    return [path for path in dict.fromkeys(found) if path not in excluded]


def check_project(settings_path: Path) -> dict[str, list[str]]:
    settings = load_config(settings_path, CriticalSettings)
    # globs and reported paths are relative to the folder holding critical.json
    base = settings_path.resolve().parent
    sources = _matching(base, settings.sources, settings.exclude)
    runner = SubprocessRunner(PROGRAMS, os.environ)
    deviations = DeviationUse(settings.deviations)
    findings = {
        "cppcheck": check_cppcheck(
            runner, sources, base, base / settings.compile_commands, deviations
        ),
        **check_sources(sources, base, settings, load_fixed_rules(), deviations),
    }
    findings[Check.STALE_DEVIATION] = deviations.stale()
    return {check: found for check, found in findings.items() if found}
