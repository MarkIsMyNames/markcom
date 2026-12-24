from collections.abc import Iterator, Sequence
from typing import ClassVar, override

from markcom.commands import CommandRunner
from markcom.critical.c.rules import CRules
from markcom.critical.c.source_checks import CSourceChecker
from markcom.critical.c.static_analysis import check_cppcheck
from markcom.critical.findings import Finding
from markcom.critical.language import LanguageExtras, Project
from markcom.critical.syntax import SourceFile


class CExtras(LanguageExtras):
    """MISRA C:2012 and markcom's house style."""

    language: ClassVar[str] = "c"

    def __init__(self, runner: CommandRunner, rules: CRules) -> None:
        self._runner = runner
        self._rules = rules

    @property
    @override
    def assertion_names(self) -> frozenset[str]:
        return frozenset(self._rules.assertion_names)

    @override
    def check(self, files: Sequence[SourceFile], project: Project) -> Iterator[Finding]:
        yield from check_cppcheck(self._runner, [source.file for source in files], project)
        yield from CSourceChecker(project, self._rules).check(files)
