from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import ClassVar, override

from markcom.commands import CommandRunner
from markcom.critical.c.rules import load_c_rules
from markcom.critical.c.source_checks import check_sources
from markcom.critical.c.static_analysis import HEADER_SUFFIX, check_cppcheck
from markcom.critical.findings import Finding
from markcom.critical.language import Language, Project


class CLanguage(Language):
    suffixes: ClassVar[frozenset[str]] = frozenset({".c", HEADER_SUFFIX})

    def __init__(self, runner: CommandRunner) -> None:
        self._runner = runner

    @override
    def check(self, sources: Sequence[Path], project: Project) -> Iterator[Finding]:
        yield from check_cppcheck(self._runner, sources, project)
        yield from check_sources(sources, project, load_c_rules())
