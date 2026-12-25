import os
from collections import defaultdict
from collections.abc import Iterator, Sequence
from pathlib import Path

from safelint.languages import get_language_for_file

from markcom.commands import SubprocessRunner
from markcom.config import load_config
from markcom.critical.c import CExtras
from markcom.critical.c.static_analysis import PROGRAMS
from markcom.critical.findings import AllowlistUse, DeviationUse, Finding
from markcom.critical.language import LanguageExtras, Project
from markcom.critical.power_of_ten import PowerOfTenChecker
from markcom.critical.recursion import check_indirect_recursion
from markcom.critical.safelint_check import check_safelint
from markcom.critical.settings import CONFIG, CriticalSettings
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
    if language is None or language.name not in CONFIG.languages:
        unsupported: str = f"{path} is in none of {', '.join(CONFIG.languages)}"
        raise UnsupportedLanguageError(unsupported)
    root = language.create_parser().parse(file.read_bytes()).root_node
    return SourceFile(file, path, language.name, root)


def check_files(
    paths: Sequence[Path], project: Project, extras: Sequence[LanguageExtras]
) -> Iterator[Finding]:
    sources = [_parse(path, project) for path in sorted(paths)]
    built_in = frozenset(CONFIG.assertion_names)
    own_assertions = {extra.language: extra.assertion_names for extra in extras}
    assertions = {
        source.language: own_assertions.get(source.language, built_in).union(
            project.settings.assertion_names
        )
        for source in sources
    }
    yield from check_safelint(sources, project, assertions)
    for source in sources:
        yield from PowerOfTenChecker(project, assertions[source.language]).check(source)
    yield from check_indirect_recursion(sources, project)
    for extra in extras:
        if files := [source for source in sources if source.language == extra.language]:
            yield from extra.check(files, project)


def check_project(settings_path: Path) -> dict[str, list[str]]:
    settings = load_config(settings_path, CriticalSettings)
    # globs and reported paths are relative to the folder holding critical.json
    base = settings_path.resolve().parent
    project = Project(
        base, settings, AllowlistUse(settings.allowlists), DeviationUse(settings.deviations)
    )
    extras = [CExtras(SubprocessRunner(PROGRAMS, os.environ))]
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
