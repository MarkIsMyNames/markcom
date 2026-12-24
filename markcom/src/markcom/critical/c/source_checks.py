from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from markcom.critical.c.queries import (
    ADDRESSES,
    ALLOWED_DIRECTIVES,
    DIRECTIVES,
    POINTER_CASTS,
)
from markcom.critical.c.rules import CRules
from markcom.critical.findings import Check, Finding
from markcom.critical.language import Project
from markcom.critical.syntax import (
    SourceFile,
    calls,
    captured,
    functions,
    node_text,
    start_line,
)


@dataclass(frozen=True)
class CSourceChecker:
    project: Project
    rules: CRules

    def check(self, files: Sequence[SourceFile]) -> Iterator[Finding]:
        defined = {name for source in files for _, name in functions(source.root)}
        for source in files:
            yield from self._banned_calls(source)
            yield from self._preprocessor(source)
            yield from self._pointers(source, defined)

    def _banned_calls(self, source: SourceFile) -> Iterator[Finding]:
        for call, name in calls(source.root):
            if name in self.rules.banned_calls:
                yield source.finding(Check.BANNED_CALLS, start_line(call), f"calls {name}")

    def _preprocessor(self, source: SourceFile) -> Iterator[Finding]:
        assertion = self.rules.assertion_define.split()
        allowed = {node.id for node in captured(ALLOWED_DIRECTIVES, source.root)}
        in_header = source.file.name == self.rules.assertion_header
        for node in captured(DIRECTIVES, source.root):
            is_assertion = in_header and node_text(node).split() == assertion
            if node.id not in allowed and not is_assertion:
                text = f"{node.type} not allowed"
                yield source.finding(Check.PREPROCESSOR, start_line(node), text)

    def _pointers(self, source: SourceFile, defined: set[str]) -> Iterator[Finding]:
        callbacks = self.project.settings.allowlists.callbacks
        for query, problem in POINTER_CASTS:
            for node in captured(query, source.root):
                yield source.finding(Check.POINTERS, start_line(node), problem)
        for node in captured(ADDRESSES, source.root):
            name = node_text(node)
            if name in defined and not self.project.allow.excuses(callbacks, name):
                yield source.finding(Check.POINTERS, start_line(node), f"address of {name} taken")
