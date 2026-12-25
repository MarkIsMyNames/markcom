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
    NAME,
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
LOOP_TYPES: Final = frozenset(
    {
        FOR,
        FOR_RUST,
        "do_statement",
        "loop_expression",
        "while_expression",
        "while_statement",
    }
)
KIND_SUFFIX: Final = re.compile(r"_(statement|expression)$")
# C's and C++'s `for (;;)`, Rust's `loop {`
ENDLESS: Final = re.compile(r"for\s*\(\s*;\s*;\s*\)|('\w+\s*:\s*)?loop\s*\{")
ENDLESS_RANGE: Final = ".."
OR: Final = re.compile(r"\|\||\bor\b")
BINARY: Final = frozenset({"binary_expression"})
BOUNDING_OPERATORS: Final = frozenset({"<", "<="})
# a number or an UPPERCASE constant, optionally cast, parenthesised or qualified
FIXED_BOUND: Final = re.compile(
    r"(\([a-z_0-9 ]+\))?\(?(\d[\w.']*|(\w+(\.|::|->))*[A-Z][A-Z0-9_]*)\)?"
)

IF_TYPES: Final = frozenset({"if_statement", "if_expression"})
MATCH_RUST: Final = frozenset({"match_expression"})
DISCARD_TYPES: Final = frozenset({"cast_expression"})
VOID: Final = "void"
# C and C++ set a parameter aside with (void)name, Rust by starting its name with _
RUST: Final = "rust"
UNUSED_PREFIX: Final = "_"
STATIC_RUST: Final = frozenset({"static_item"})
MUTABLE_RUST: Final = "mutable_specifier"


def _is_fixed_comparison(comparison: Node) -> bool:
    return node_text(comparison.child_by_field_name("operator")) in BOUNDING_OPERATORS and bool(
        FIXED_BOUND.fullmatch(node_text(comparison.child_by_field_name("right")))
    )


def _is_bounded(loop: Node) -> bool:
    if loop.type == FOR_RUST:
        return not node_text(loop.child_by_field_name("value")).strip("()").endswith(ENDLESS_RANGE)
    if loop.type != FOR:
        return False
    condition = loop.child_by_field_name(CONDITION)
    return (
        condition is not None
        and OR.search(node_text(condition)) is None
        and any(map(_is_fixed_comparison, descendants(condition, BINARY)))
    )


def _checked_names(function: Node, assertions: frozenset[str]) -> set[str]:
    checks = [call for call, name in calls(function) if unqualified(name) in assertions]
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
        yield from self._mutable_statics(source)

    def _loop_bounds(self, source: SourceFile) -> Iterator[Finding]:
        super_loops = self.project.settings.allowlists.super_loops
        for loop in descendants(source.root, LOOP_TYPES):
            name = enclosing_function(loop)
            if _is_bounded(loop) or (
                ENDLESS.match(node_text(loop)) and self.project.allow.excuses(super_loops, name)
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
                set_aside = source.language == RUST and parameter_name.startswith(UNUSED_PREFIX)
                if parameter_name in checked or set_aside:
                    continue
                if self.project.allow.excuses(exempt, name):
                    continue
                text = f"{name} never checks {parameter_name}"
                yield source.finding(Check.PARAMETER_CHECKS, start_line(parameter), text)

    def _mutable_statics(self, source: SourceFile) -> Iterator[Finding]:
        # SafeLint's global_mutation skips Rust
        for static in descendants(source.root, STATIC_RUST):
            name = node_text(static.child_by_field_name(NAME))
            if all(child.type != MUTABLE_RUST for child in static.children) or (
                self.project.allow.excuses(
                    self.project.settings.allowlists.globals, f"{source.file.name}:{name}"
                )
            ):
                continue
            text = f"{name} is a mutable static"
            yield source.finding(Check.MUTABLE_STATICS, start_line(static), text)
