import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import tree_sitter_c
from tree_sitter import Language, Node, Parser

from markcom.critical.settings import CriticalSettings, FixedRules

C_LANGUAGE: Final = Language(tree_sitter_c.language())
UPPERCASE_RE: Final = re.compile(r"^[A-Z][A-Z0-9_]*$")
GUARD_RE: Final = re.compile(r"^[A-Z][A-Z0-9_]*_H$")
CONSTANT_VALUE_RE: Final = re.compile(r"^\(?-?[\w.]+\)?$")
BOUND_OPERATORS: Final = frozenset({"<", "<="})
LOOP_TYPES: Final = frozenset({"for_statement", "while_statement", "do_statement"})
POINTER_TYPES: Final = frozenset({"pointer_declarator", "abstract_pointer_declarator"})
FUNCTION_DECLARATOR_TYPES: Final = frozenset(
    {
        "function_declarator",
        "abstract_function_declarator",
    }
)
PARENTHESISED_TYPES: Final = frozenset(
    {
        "parenthesized_declarator",
        "abstract_parenthesized_declarator",
    }
)
CONDITIONAL_TYPES: Final = frozenset({"preproc_ifdef", "preproc_if"})
IFNDEF: Final = "#ifndef"
CONST: Final = "const"
EXTERN: Final = "extern"
AND: Final = "&&"


@dataclass(frozen=True)
class SourceFile:
    path: str
    name: str
    root: Node


def _text(node: Node | None) -> str:
    return "" if node is None or node.text is None else node.text.decode()


def _walk(node: Node) -> Iterator[Node]:
    stack: list[Node] = [node]
    while stack:
        current = stack.pop()
        yield current
        stack.extend(reversed(current.children))


def _declared_name(node: Node) -> str:
    current: Node | None = node
    while current is not None and current.type != "identifier":
        inner = current.child_by_field_name("declarator")
        current = inner or next(
            (c for c in current.named_children if c.type in PARENTHESISED_TYPES | {"identifier"}),
            None,
        )
    return _text(current)


def _line(source: SourceFile, node: Node) -> str:
    return f"{source.path}:{node.start_point.row + 1}"


def _functions(source: SourceFile) -> list[Node]:
    return [node for node in _walk(source.root) if node.type == "function_definition"]


def _calls(node: Node) -> Iterator[tuple[Node, str]]:
    for call in _walk(node):
        if call.type == "call_expression":
            callee = call.child_by_field_name("function")
            if callee is not None and callee.type == "identifier":
                yield call, _text(callee)


def _is_bound(clause: Node) -> bool:
    while clause.type in {"parenthesized_expression", "cast_expression"}:
        clause = clause.child_by_field_name("value") or clause.named_children[-1]
    return clause.type == "number_literal" or (
        clause.type == "identifier" and UPPERCASE_RE.match(_text(clause)) is not None
    )


def _clauses(condition: Node) -> Iterator[Node]:
    if (
        condition.type == "binary_expression"
        and _text(condition.child_by_field_name("operator")) == AND
    ):
        for side in ("left", "right"):
            child = condition.child_by_field_name(side)
            if child is not None:
                yield from _clauses(child)
    else:
        yield condition


def _is_bounded_for(loop: Node) -> bool:
    condition = loop.child_by_field_name("condition")
    return condition is not None and any(
        clause.type == "binary_expression"
        and _text(clause.child_by_field_name("operator")) in BOUND_OPERATORS
        and _is_bound(clause.child_by_field_name("right") or clause)
        for clause in _clauses(condition)
    )


def _is_forever(loop: Node) -> bool:
    return loop.type == "for_statement" and not any(
        loop.child_by_field_name(field) for field in ("initializer", "condition", "update")
    )


@dataclass(frozen=True)
class SourceChecker:
    files: tuple[SourceFile, ...]
    settings: CriticalSettings
    rules: FixedRules

    @staticmethod
    def parse(
        paths: Sequence[Path], base: Path, settings: CriticalSettings, rules: FixedRules
    ) -> "SourceChecker":
        parser = Parser(C_LANGUAGE)
        return SourceChecker(
            tuple(
                SourceFile(
                    path.relative_to(base, walk_up=True).as_posix(),
                    path.name,
                    parser.parse(path.read_bytes()).root_node,
                )
                for path in sorted(paths)
            ),
            settings,
            rules,
        )

    def _defined(self) -> set[str]:
        return {
            _declared_name(function) for source in self.files for function in _functions(source)
        }

    def loop_bounds(self) -> list[str]:
        super_loops = set(self.settings.allowlists.super_loops)
        return [
            f"{_line(source, loop)}: {name} has an unbounded {loop.type.removesuffix('_statement')}"
            for source in self.files
            for function in _functions(source)
            for name in (_declared_name(function),)
            for loop in _walk(function)
            if loop.type in LOOP_TYPES
            and not (loop.type == "for_statement" and _is_bounded_for(loop))
            and not (_is_forever(loop) and name in super_loops)
        ]

    def _calls_to(self, names: Sequence[str]) -> list[str]:
        banned = set(names)
        return [
            f"{_line(source, call)}: calls {name}"
            for source in self.files
            for call, name in _calls(source.root)
            if name in banned
        ]

    def dynamic_calls(self) -> list[str]:
        return self._calls_to(self.settings.dynamic_calls)

    def banned_calls(self) -> list[str]:
        return self._calls_to(self.rules.banned_calls)

    def function_length(self) -> list[str]:
        return [
            f"{_line(source, function)}: {_declared_name(function)} is {length} lines"
            for source in self.files
            for function in _functions(source)
            for length in (function.end_point.row - function.start_point.row + 1,)
            if length > self.rules.max_function_lines
        ]

    def assertions(self) -> list[str]:
        names = {*self.rules.assertion_names, *self.settings.assertion_names}
        exempt = set(self.settings.allowlists.assertion_exempt)
        return [
            f"{_line(source, function)}: {name} has {count} assertions"
            for source in self.files
            for function in _functions(source)
            for name in (_declared_name(function),)
            for count in (sum(callee in names for _, callee in _calls(function)),)
            if count < self.rules.min_assertions and name not in exempt
        ]

    def _mutable_globals(self, source: SourceFile) -> Iterator[tuple[Node, str]]:
        for declaration in _walk(source.root):
            if declaration.type != "declaration" or declaration.parent is None:
                continue
            if declaration.parent.type not in {"translation_unit", *CONDITIONAL_TYPES}:
                continue
            words = {
                _text(child)
                for child in declaration.children
                if child.type in {"storage_class_specifier", "type_qualifier"}
            }
            if EXTERN in words:
                continue
            for declarator in declaration.children_by_field_name("declarator"):
                target = (
                    declarator.child_by_field_name("declarator")
                    if declarator.type == "init_declarator"
                    else declarator
                )
                if target is None or target.type == "function_declarator":
                    continue
                if target.type == "pointer_declarator":
                    is_const = any(
                        _text(child) == CONST
                        for child in target.children
                        if child.type == "type_qualifier"
                    )
                else:
                    is_const = CONST in words
                if not is_const:
                    yield declarator, _declared_name(declarator)

    def globals(self) -> list[str]:
        allowed = set(self.settings.allowlists.globals)
        return [
            f"{_line(source, node)}: mutable file-scope {name}"
            for source in self.files
            for node, name in self._mutable_globals(source)
            if f"{source.name}:{name}" not in allowed
        ]

    def _guard(self, source: SourceFile) -> set[int]:
        first = next((n for n in source.root.named_children if n.type != "comment"), None)
        if first is None or first.type != "preproc_ifdef" or _text(first.children[0]) != IFNDEF:
            return set()
        name = _text(first.child_by_field_name("name"))
        body = [n for n in first.named_children[1:] if n.type != "comment"]
        if not GUARD_RE.match(name) or not body or body[0].type != "preproc_def":
            return set()
        definer = body[0]
        if _text(definer.child_by_field_name("name")) != name or definer.child_by_field_name(
            "value"
        ):
            return set()
        return {first.id, definer.id}

    def _directive_allowed(self, source: SourceFile, node: Node, guard: set[int]) -> bool:
        if node.id in guard or node.type == "preproc_include":
            return True
        if node.type == "preproc_def":
            value = node.child_by_field_name("value")
            return (
                UPPERCASE_RE.match(_text(node.child_by_field_name("name"))) is not None
                and value is not None
                and CONSTANT_VALUE_RE.match(_text(value).strip()) is not None
            )
        if node.type == "preproc_function_def":
            return source.name == self.rules.assertion_header and " ".join(
                _text(node).split()
            ) == " ".join(self.rules.assertion_define.split())
        return False

    def preprocessor(self) -> list[str]:
        problems: list[str] = []
        for source in self.files:
            guard = self._guard(source)
            problems += [
                f"{_line(source, node)}: {_text(node).splitlines()[0].strip()}"
                for node in _walk(source.root)
                if node.type.startswith("preproc_")
                and node.type not in {"preproc_arg", "preproc_params", "preproc_directive"}
                and not self._directive_allowed(source, node, guard)
            ]
        return problems

    def pointers(self) -> list[str]:
        defined = self._defined()
        callbacks = set(self.settings.allowlists.callbacks)
        problems: list[str] = []
        for source in self.files:
            for node in _walk(source.root):
                if node.type in POINTER_TYPES and any(
                    child.type in POINTER_TYPES for child in node.named_children
                ):
                    problems.append(f"{_line(source, node)}: double pointer")
                elif node.type in FUNCTION_DECLARATOR_TYPES and any(
                    child.type in PARENTHESISED_TYPES for child in node.named_children
                ):
                    problems.append(f"{_line(source, node)}: function pointer")
                elif (
                    node.type == "identifier"
                    and _text(node) in defined - callbacks
                    and _takes_address(node)
                ):
                    problems.append(f"{_line(source, node)}: address of {_text(node)} taken")
        return problems

    def parse_errors(self) -> list[str]:
        return [
            f"{_line(source, node)}: cannot parse {_text(node)!r}"
            for source in self.files
            for node in _walk(source.root)
            if node.type == "ERROR" or node.is_missing
        ]

    def stale_allowlist(self) -> list[str]:
        defined = self._defined()
        allow = self.settings.allowlists
        found = {
            f"{source.name}:{name}"
            for source in self.files
            for _, name in self._mutable_globals(source)
        }
        return [
            f"{entry} matches nothing"
            for entries, known in (
                (allow.super_loops, defined),
                (allow.callbacks, defined),
                (allow.assertion_exempt, defined),
                (allow.globals, found),
            )
            for entry in entries
            if entry not in known
        ]


def _takes_address(node: Node) -> bool:
    parent = node.parent
    if parent is None or parent.type in FUNCTION_DECLARATOR_TYPES:
        return False
    return not (parent.type == "call_expression" and parent.child_by_field_name("function") == node)


def check_sources(
    paths: Sequence[Path], base: Path, settings: CriticalSettings, rules: FixedRules
) -> dict[str, list[str]]:
    checker = SourceChecker.parse(paths, base, settings, rules)
    return {
        "loop_bounds": checker.loop_bounds(),
        "function_length": checker.function_length(),
        "dynamic_calls": checker.dynamic_calls(),
        "banned_calls": checker.banned_calls(),
        "assertions": checker.assertions(),
        "globals": checker.globals(),
        "preprocessor": checker.preprocessor(),
        "pointers": checker.pointers(),
        "parse": checker.parse_errors(),
        "stale_allowlist": checker.stale_allowlist(),
    }
