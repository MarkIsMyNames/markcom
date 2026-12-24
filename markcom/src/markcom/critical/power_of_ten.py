"""The Power of Ten rules SafeLint leaves looser than NASA wrote them, for every language."""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Final

from tree_sitter import Node

from markcom.critical.findings import Check, Finding
from markcom.critical.language import Project
from markcom.critical.syntax import (
    CONDITION,
    SourceFile,
    calls,
    descendants,
    enclosing_function,
    functions,
    identifiers,
    node_text,
    parameters,
    start_line,
    unqualified,
)

FOR: Final = "for_statement"
FOR_RUST: Final = "for_expression"
LOOP_RUST: Final = "loop_expression"
WHILE: Final = "while_statement"
LOOP_TYPES: Final = frozenset(
    {FOR, FOR_RUST, LOOP_RUST, WHILE, "while_expression", "do_statement", "do_while_statement"}
)
EMPTY_JAVASCRIPT: Final = "empty_statement"
FOR_CLAUSE_GO: Final = "for_clause"
# Python's and Go's for over a collection
ITERATES: Final = frozenset({"in", "range_clause"})
KIND_SUFFIX: Final = re.compile(r"_(statement|expression)$")
TRUE_PYTHON: Final = "True"
ENDLESS_RANGE: Final = ".."
OR: Final = re.compile(r"\|\||\bor\b")
BINARY: Final = frozenset({"binary_expression"})
BOUNDING_OPERATORS: Final = frozenset({"<", "<="})
# a number or an UPPERCASE constant, optionally cast, parenthesised or qualified
FIXED_BOUND: Final = re.compile(
    r"(\([a-z_0-9 ]+\))?\(?(\d[\w.']*|(\w+(\.|::|->))*[A-Z][A-Z0-9_]*)\)?"
)

ASSERT_TYPES: Final = frozenset({"assert_statement"})
IF_TYPES: Final = frozenset({"if_statement", "if_expression", "elif_clause", "else_if_clause"})
MATCH_RUST: Final = frozenset({"match_expression"})
DISCARD_TYPES: Final = frozenset({"cast_expression"})
VOID: Final = "void"
PYTHON: Final = "python"
SELF_PYTHON: Final = frozenset({"self", "cls"})
# C and C++ set a parameter aside with (void)name, the rest by starting its name with _
SET_ASIDE_WITH_VOID: Final = frozenset({"c", "cpp"})
UNUSED_PREFIX: Final = "_"


def _condition(loop: Node) -> Node | None:
    clause = next((child for child in loop.children if child.type == FOR_CLAUSE_GO), loop)
    condition = clause.child_by_field_name(CONDITION)
    # JavaScript's `for (;;)` holds an empty statement
    return None if condition is None or condition.type == EMPTY_JAVASCRIPT else condition


def _is_fixed_comparison(comparison: Node) -> bool:
    return node_text(comparison.child_by_field_name("operator")) in BOUNDING_OPERATORS and bool(
        FIXED_BOUND.fullmatch(node_text(comparison.child_by_field_name("right")))
    )


def _is_bounded(loop: Node) -> bool:
    if loop.type == FOR_RUST:
        return not node_text(loop.child_by_field_name("value")).strip("()").endswith(ENDLESS_RANGE)
    if loop.type != FOR:
        return False
    if any(child.type in ITERATES for child in loop.children):
        return True
    condition = _condition(loop)
    return (
        condition is not None
        and OR.search(node_text(condition)) is None
        and any(map(_is_fixed_comparison, descendants(condition, BINARY)))
    )


def _is_while_go(loop: Node) -> bool:
    # `for ready {}` has a bare condition where other loops have `(`, a clause or the body
    header = loop.children[1]
    return header.is_named and header.type not in {FOR_CLAUSE_GO, "block"}


def _is_endless(loop: Node) -> bool:
    if loop.type == FOR:
        return _condition(loop) is None and not _is_while_go(loop)
    # Python has no other endless loop
    return loop.type == LOOP_RUST or (
        loop.type == WHILE and node_text(loop.child_by_field_name(CONDITION)) == TRUE_PYTHON
    )


def _needs_no_check(language: str, parameter: str) -> bool:
    if language == PYTHON and parameter in SELF_PYTHON:
        return True
    return language not in SET_ASIDE_WITH_VOID and parameter.startswith(UNUSED_PREFIX)


def _checked_names(function: Node, assertions: frozenset[str]) -> set[str]:
    checks = list(descendants(function, ASSERT_TYPES))
    checks.extend(call for call, name in calls(function) if unqualified(name) in assertions)
    tested = (branch.child_by_field_name(CONDITION) for branch in descendants(function, IF_TYPES))
    matched = (match.child_by_field_name("value") for match in descendants(function, MATCH_RUST))
    checks.extend(node for node in (*tested, *matched) if node is not None)
    # set aside with (void)name when a callback's signature imposes it
    checks.extend(
        cast
        for cast in descendants(function, DISCARD_TYPES)
        if node_text(cast.child_by_field_name("type")) == VOID
    )
    return {name for check in checks for name in identifiers(check)}


@dataclass(frozen=True)
class PowerOfTenChecker:
    project: Project
    assertions: frozenset[str]

    def check(self, source: SourceFile) -> Iterator[Finding]:
        yield from self._loop_bounds(source)
        yield from self._dynamic_calls(source)
        yield from self._parameter_checks(source)

    def _loop_bounds(self, source: SourceFile) -> Iterator[Finding]:
        super_loops = self.project.settings.allowlists.super_loops
        for loop in descendants(source.root, LOOP_TYPES):
            name = enclosing_function(loop)
            if _is_bounded(loop) or (
                _is_endless(loop) and self.project.allow.excuses(super_loops, name)
            ):
                continue
            text = f"{name or source.path} has an unbounded {KIND_SUFFIX.sub('', loop.type)}"
            yield source.finding(Check.LOOP_BOUNDS, start_line(loop), text)

    def _dynamic_calls(self, source: SourceFile) -> Iterator[Finding]:
        for call, name in calls(source.root):
            if any(
                re.search(rf"(^|::|->|\.){re.escape(banned)}$", name)
                for banned in self.project.settings.dynamic_calls
            ):
                yield source.finding(Check.DYNAMIC_CALLS, start_line(call), f"calls {name}")

    def _parameter_checks(self, source: SourceFile) -> Iterator[Finding]:
        exempt = self.project.settings.allowlists.assertion_exempt
        for function, name in functions(source.root):
            checked = _checked_names(function, self.assertions)
            for parameter, parameter_name in parameters(function):
                if parameter_name in checked or _needs_no_check(source.language, parameter_name):
                    continue
                if self.project.allow.excuses(exempt, name):
                    continue
                text = f"{name} never checks {parameter_name}"
                yield source.finding(Check.PARAMETER_CHECKS, start_line(parameter), text)
