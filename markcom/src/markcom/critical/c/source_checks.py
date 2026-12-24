from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from tree_sitter import Node, Parser

from markcom.critical.c.queries import (
    ADDRESSES,
    ALLOWED_DIRECTIVES,
    BOUNDS,
    C_LANGUAGE,
    CALLS,
    DIRECTIVES,
    FOREVER,
    FUNCTIONS,
    IDENTIFIERS,
    LOOPS,
    PARAMETER_TESTS,
    PARAMETERS,
    POINTER_CASTS,
)
from markcom.critical.c.rules import CRules
from markcom.critical.c.safelint_check import check_safelint
from markcom.critical.findings import Check, Finding
from markcom.critical.language import Project
from markcom.critical.syntax import SourceFile, captured, named, node_text, start_line

FOR: Final = "for"
CONDITION: Final = "condition"
OR: Final = "||"
STATEMENT_SUFFIX: Final = "_statement"


def _is_bounded_for(loop: Node) -> bool:
    condition = loop.child_by_field_name(CONDITION)
    return (
        condition is not None
        and OR not in node_text(condition)
        and bool(captured(BOUNDS, condition))
    )


@dataclass(frozen=True)
class SourceChecker:
    files: tuple[SourceFile, ...]
    project: Project
    rules: CRules

    def check(self) -> Iterator[Finding]:
        defined = {name for source in self.files for _, name in named(FUNCTIONS, source.root)}
        for source in self.files:
            yield from self._loop_bounds(source)
            yield from self._banned_calls(source)
            yield from self._preprocessor(source)
            yield from self._pointers(source, defined)
            yield from self._parameter_checks(source)

    def _loop_bounds(self, source: SourceFile) -> Iterator[Finding]:
        super_loops = self.project.settings.allowlists.super_loops
        for function, name in named(FUNCTIONS, source.root):
            forever = {loop.id for loop in captured(FOREVER, function)}
            loops = [loop for loop in captured(LOOPS, function, FOR) if not _is_bounded_for(loop)]
            loops.extend(captured(LOOPS, function))
            for loop in loops:
                if loop.id in forever and self.project.allow.excuses(super_loops, name):
                    continue
                text = f"{name} has an unbounded {loop.type.removesuffix(STATEMENT_SUFFIX)}"
                yield source.finding(Check.LOOP_BOUNDS, start_line(loop), text)

    def _banned_calls(self, source: SourceFile) -> Iterator[Finding]:
        for call, name in named(CALLS, source.root):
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

    def _parameter_checks(self, source: SourceFile) -> Iterator[Finding]:
        # Power of Ten rule 7: each parameter is checked in an assertion or an if,
        # or set aside with (void)name
        settings = self.project.settings
        assertions = frozenset({*self.rules.assertion_names, *settings.assertion_names})
        exempt = settings.allowlists.assertion_exempt
        for function, name in named(FUNCTIONS, source.root):
            checked = _checked_names(function, assertions)
            for declarator in captured(PARAMETERS, function):
                parameter = _parameter_name(declarator)
                if parameter in checked or self.project.allow.excuses(exempt, name):
                    continue
                text = f"{name} never checks {parameter}"
                yield source.finding(Check.PARAMETER_CHECKS, start_line(declarator), text)


def _parameter_name(declarator: Node) -> str:
    # the declared name is the first identifier: `*p`, `buf[]` and `p` all lead with it
    names = captured(IDENTIFIERS, declarator)
    return node_text(min(names, key=lambda node: node.start_byte)) if names else ""


def _checked_names(function: Node, assertions: frozenset[str]) -> set[str]:
    asserted = [call for call, name in named(CALLS, function) if name in assertions]
    checks = [*asserted, *captured(PARAMETER_TESTS, function)]
    return {
        node_text(identifier) for check in checks for identifier in captured(IDENTIFIERS, check)
    }


def check_sources(sources: Sequence[Path], project: Project, rules: CRules) -> Iterator[Finding]:
    parser = Parser(C_LANGUAGE)
    files = tuple(
        SourceFile(path, project.relative(path), parser.parse(path.read_bytes()).root_node)
        for path in sorted(sources)
    )
    yield from check_safelint(files, project, rules)
    yield from SourceChecker(files, project, rules).check()
