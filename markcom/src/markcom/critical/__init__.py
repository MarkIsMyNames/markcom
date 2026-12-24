import os
from collections import defaultdict
from pathlib import Path

from markcom.commands import SubprocessRunner
from markcom.config import load_config
from markcom.critical.c import CLanguage
from markcom.critical.c.static_analysis import PROGRAMS
from markcom.critical.findings import AllowlistUse, DeviationUse
from markcom.critical.language import Language, Project
from markcom.critical.settings import CriticalSettings


class UnsupportedLanguageError(ValueError): ...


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


def _language_of(sources: list[Path], languages: tuple[Language, ...]) -> Language:
    suffixes = {source.suffix for source in sources}
    for language in languages:
        if suffixes <= language.suffixes:
            return language
    unsupported: str = f"no one language covers {', '.join(sorted(suffixes))} files"
    raise UnsupportedLanguageError(unsupported)


def check_project(settings_path: Path) -> dict[str, list[str]]:
    settings = load_config(settings_path, CriticalSettings)
    # globs and reported paths are relative to the folder holding critical.json
    base = settings_path.resolve().parent
    sources = _matching(base, settings.sources, settings.exclude)
    languages = (CLanguage(SubprocessRunner(PROGRAMS, os.environ)),)
    project = Project(
        base, settings, AllowlistUse(settings.allowlists), DeviationUse(settings.deviations)
    )
    findings = list(_language_of(sources, languages).check(sources, project))
    # only once every check has run is an unused entry stale
    findings.extend(project.allow.stale())
    findings.extend(project.deviations.stale())
    by_check: defaultdict[str, list[str]] = defaultdict(list)
    for finding in findings:
        by_check[finding.check].append(finding.text)
    return dict(by_check)
