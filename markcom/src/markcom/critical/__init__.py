import os
from collections import defaultdict
from collections.abc import Iterator, Sequence
from itertools import groupby
from operator import attrgetter
from pathlib import Path

from safelint.languages import get_language_for_file

from markcom.commands import SubprocessRunner
from markcom.config import load_config
from markcom.critical.c import CExtras
from markcom.critical.c.rules import load_c_rules
from markcom.critical.c.static_analysis import PROGRAMS
from markcom.critical.findings import AllowlistUse, DeviationUse, Finding
from markcom.critical.language import LanguageExtras, Project
from markcom.critical.power_of_ten import PowerOfTenChecker
from markcom.critical.safelint_check import check_safelint
from markcom.critical.settings import CriticalSettings, load_limits
from markcom.critical.syntax import SourceFile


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


def _parse(file: Path, project: Project) -> SourceFile:
    language = get_language_for_file(str(file))
    path = project.relative(file)
    if language is None:
        unsupported: str = f"{path} is in no language SafeLint reads"
        raise UnsupportedLanguageError(unsupported)
    root = language.create_parser().parse(file.read_bytes()).root_node
    return SourceFile(file, path, language.name, root)


def check_files(
    paths: Sequence[Path], project: Project, extras: Sequence[LanguageExtras]
) -> Iterator[Finding]:
    limits = load_limits()
    extras_by_language = {extra.language: extra for extra in extras}
    sources = sorted((_parse(path, project) for path in paths), key=attrgetter("language", "file"))
    for language, grouped in groupby(sources, key=attrgetter("language")):
        files = list(grouped)
        extra = extras_by_language.get(language)
        names = limits.assertion_names if extra is None else extra.assertion_names
        assertions = frozenset({*names, *project.settings.assertion_names})
        yield from check_safelint(language, files, project, limits, assertions)
        checker = PowerOfTenChecker(project, assertions)
        for source in files:
            yield from checker.check(source)
        if extra is not None:
            yield from extra.check(files, project)


def check_project(settings_path: Path) -> dict[str, list[str]]:
    settings = load_config(settings_path, CriticalSettings)
    # globs and reported paths are relative to the folder holding critical.json
    base = settings_path.resolve().parent
    project = Project(
        base, settings, AllowlistUse(settings.allowlists), DeviationUse(settings.deviations)
    )
    extras = [CExtras(SubprocessRunner(PROGRAMS, os.environ), load_c_rules())]
    findings = list(
        check_files(_matching(base, settings.sources, settings.exclude), project, extras)
    )
    # only once every check has run is an unused entry stale
    findings.extend(project.allow.stale())
    findings.extend(project.deviations.stale())
    by_check: defaultdict[str, list[str]] = defaultdict(list)
    for finding in findings:
        by_check[finding.check].append(finding.text)
    return dict(by_check)
