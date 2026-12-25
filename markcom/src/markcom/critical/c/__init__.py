from collections.abc import Iterator, Sequence
from typing import ClassVar, override

from markcom.commands import CommandRunner
from markcom.critical.c.source_checks import CSourceChecker
from markcom.critical.c.static_analysis import check_cppcheck
from markcom.critical.findings import Finding
from markcom.critical.language import LanguageExtras, Project
from markcom.critical.settings import CONFIG
from markcom.critical.syntax import SourceFile


class CExtras(LanguageExtras):
    """MISRA C:2012 and markcom's house style."""

    language: ClassVar[str] = "c"
    assertion_names: ClassVar[frozenset[str]] = frozenset(CONFIG.c.assertion_names)

    def __init__(self, runner: CommandRunner) -> None:
        self._runner = runner

    @override
    def check(self, files: Sequence[SourceFile], project: Project) -> Iterator[Finding]:
        yield from check_cppcheck(self._runner, [source.file for source in files], project)
        yield from CSourceChecker(project).check(files)
