import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final

import tree_sitter_c
from tree_sitter import Language, Node, Parser, Query, QueryCursor

from markcom.critical.settings import CriticalSettings, FixedRules


class NodeType(StrEnum):
    BINARY_EXPRESSION = "binary_expression"
    CALL_EXPRESSION = "call_expression"
    FOR_STATEMENT = "for_statement"
    FUNCTION_DECLARATOR = "function_declarator"
    ABSTRACT_FUNCTION_DECLARATOR = "abstract_function_declarator"
    IDENTIFIER = "identifier"
    INIT_DECLARATOR = "init_declarator"
    NUMBER_LITERAL = "number_literal"
    POINTER_DECLARATOR = "pointer_declarator"
    PREPROC_DEF = "preproc_def"
    PREPROC_FUNCTION_DEF = "preproc_function_def"
    STORAGE_CLASS_SPECIFIER = "storage_class_specifier"
    TYPE_QUALIFIER = "type_qualifier"


class Field(StrEnum):
    CONDITION = "condition"
    DECLARATOR = "declarator"
    FUNCTION = "function"
    NAME = "name"
    OPERATOR = "operator"
    VALUE = "value"


class Capture(StrEnum):
    BOUND = "bound"
    CALL = "call"
    FOUND = "found"
    FUNCTION = "function"
    GUARD = "guard"
    NAME = "name"


class Check(StrEnum):
    LOOP_BOUNDS = "loop_bounds"
    FUNCTION_LENGTH = "function_length"
    DYNAMIC_CALLS = "dynamic_calls"
    BANNED_CALLS = "banned_calls"
    ASSERTIONS = "assertions"
    GLOBALS = "globals"
    PREPROCESSOR = "preprocessor"
    POINTERS = "pointers"
    PARSE = "parse"
    STALE_ALLOWLIST = "stale_allowlist"


C_LANGUAGE: Final = Language(tree_sitter_c.language())
UPPERCASE_RE: Final = re.compile(r"^[A-Z][A-Z0-9_]*$")
CONSTANT_VALUE_RE: Final = re.compile(r"^\(?-?[\w.]+\)?$")
BOUND_OPERATORS: Final = frozenset({"<", "<="})
CONST: Final = "const"
EXTERN: Final = "extern"
AND: Final = "&&"
STATEMENT_SUFFIX: Final = "_statement"
FUNCTIONS: Final = Query(
    C_LANGUAGE,
    """(function_definition declarator: [
         (function_declarator declarator: (identifier) @name)
         (pointer_declarator declarator: (function_declarator declarator: (identifier) @name))
       ]) @function""",
)
CALLS: Final = Query(C_LANGUAGE, "(call_expression function: (identifier) @name) @call")
LOOPS: Final = Query(C_LANGUAGE, "[(for_statement) (while_statement) (do_statement)] @found")
BOUNDS: Final = Query(
    C_LANGUAGE,
    """(binary_expression operator: ["<" "<="] right: [
         (number_literal) @bound
         (identifier) @bound
         (cast_expression value: [(number_literal) (identifier)] @bound)
         (parenthesized_expression [(number_literal) (identifier)] @bound)
       ]) @clause""",
)
GLOBALS: Final = Query(
    C_LANGUAGE,
    "[(translation_unit (declaration) @found) (preproc_ifdef (declaration) @found)"
    " (preproc_if (declaration) @found)]",
)
DIRECTIVES: Final = Query(
    C_LANGUAGE,
    """[(preproc_if) (preproc_ifdef) (preproc_elif) (preproc_elifdef) (preproc_else)
        (preproc_def) (preproc_function_def) (preproc_call)] @found""",
)
DOUBLE_POINTERS: Final = Query(
    C_LANGUAGE,
    """[(pointer_declarator declarator: (pointer_declarator))
        (abstract_pointer_declarator declarator: (abstract_pointer_declarator))] @found""",
)
FUNCTION_POINTERS: Final = Query(
    C_LANGUAGE,
    """[(function_declarator declarator: (parenthesized_declarator))
        (abstract_function_declarator declarator: (abstract_parenthesized_declarator))] @found""",
)
FOREVER: Final = Query(C_LANGUAGE, "(for_statement !initializer !condition !update) @found")
IDENTIFIERS: Final = Query(C_LANGUAGE, "(identifier) @found")
# the file's first directives, ignoring comments: #ifndef X_H then #define X_H
GUARD: Final = Query(
    C_LANGUAGE,
    """(translation_unit . (comment)* . (preproc_ifdef "#ifndef" name: (identifier) @name
         . (comment)* . (preproc_def name: (identifier) @defined !value) @guard) @guard
       (#eq? @name @defined)
       (#match? @name "^[A-Z][A-Z0-9_]*_H$"))""",
)
PARSE_ERRORS: Final = Query(C_LANGUAGE, "[(ERROR) (MISSING)] @found")


@dataclass(frozen=True)
class SourceFile:
    path: str
    name: str
    root: Node


def _text(node: Node | None) -> str:
    return "" if node is None or node.text is None else node.text.decode()


def _found(query: Query, node: Node, capture: Capture = Capture.FOUND) -> list[Node]:
    return QueryCursor(query).captures(node).get(capture, [])


def _line(source: SourceFile, node: Node) -> str:
    return f"{source.path}:{node.start_point.row + 1}"


def _functions(node: Node) -> Iterator[tuple[Node, str]]:
    for _, captures in QueryCursor(FUNCTIONS).matches(node):
        (function,) = captures[Capture.FUNCTION]
        (name,) = captures[Capture.NAME]
        yield function, _text(name)


def _calls(node: Node) -> Iterator[tuple[Node, str]]:
    for _, captures in QueryCursor(CALLS).matches(node):
        (call,) = captures[Capture.CALL]
        (name,) = captures[Capture.NAME]
        yield call, _text(name)


def _is_bounded_for(loop: Node) -> bool:
    condition = loop.child_by_field_name(Field.CONDITION)
    # a bound is any `<`/`<=` clause of the condition joined only by `&&`
    return condition is not None and any(
        bound.type == NodeType.NUMBER_LITERAL or UPPERCASE_RE.match(_text(bound)) is not None
        for bound in _found(BOUNDS, condition, Capture.BOUND)
        if _joined_by_and(bound, condition)
    )


def _joined_by_and(node: Node, condition: Node) -> bool:
    current = node.parent
    while current is not None and current != condition:
        operator = current.child_by_field_name(Field.OPERATOR)
        if current.type == NodeType.BINARY_EXPRESSION and _text(operator) not in {
            AND,
            *BOUND_OPERATORS,
        }:
            return False
        current = current.parent
    return True


def _loop_kind(loop: Node) -> str:
    return loop.type.removesuffix(STATEMENT_SUFFIX)


def _forever_loops(node: Node) -> set[int]:
    return {loop.id for loop in _found(FOREVER, node)}


def _declared_name(node: Node) -> str:
    current: Node | None = node
    while current is not None and current.type != NodeType.IDENTIFIER:
        current = current.child_by_field_name(Field.DECLARATOR)
    return _text(current)


def _is_mutable(declaration: Node, declarator: Node) -> bool:
    words = {
        _text(child)
        for child in declaration.children
        if child.type in {NodeType.STORAGE_CLASS_SPECIFIER, NodeType.TYPE_QUALIFIER}
    }
    target = (
        declarator.child_by_field_name(Field.DECLARATOR)
        if declarator.type == NodeType.INIT_DECLARATOR
        else declarator
    )
    if EXTERN in words or target is None or target.type == NodeType.FUNCTION_DECLARATOR:
        return False
    if target.type == NodeType.POINTER_DECLARATOR:
        return not any(
            _text(child) == CONST
            for child in target.children
            if child.type == NodeType.TYPE_QUALIFIER
        )
    return CONST not in words


def _mutable_globals(source: SourceFile) -> Iterator[tuple[Node, str]]:
    for declaration in _found(GLOBALS, source.root):
        for declarator in declaration.children_by_field_name(Field.DECLARATOR):
            if _is_mutable(declaration, declarator):
                yield declarator, _declared_name(declarator)


def _guard(source: SourceFile) -> set[int]:
    return {node.id for node in _found(GUARD, source.root, Capture.GUARD)}


def _takes_address(node: Node) -> bool:
    parent = node.parent
    return not (
        parent is None
        or parent.type in {NodeType.FUNCTION_DECLARATOR, NodeType.ABSTRACT_FUNCTION_DECLARATOR}
        or (
            parent.type == NodeType.CALL_EXPRESSION
            and parent.child_by_field_name(Field.FUNCTION) == node
        )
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
        return {name for source in self.files for _, name in _functions(source.root)}

    def _each(self, query: Query) -> Iterator[tuple[SourceFile, Node]]:
        for source in self.files:
            for node in _found(query, source.root):
                yield source, node

    def loop_bounds(self) -> list[str]:
        super_loops = set(self.settings.allowlists.super_loops)
        return [
            f"{_line(source, loop)}: {name} has an unbounded {_loop_kind(loop)}"
            for source in self.files
            for function, name in _functions(source.root)
            for loop in _found(LOOPS, function)
            if not (loop.type == NodeType.FOR_STATEMENT and _is_bounded_for(loop))
            and not (loop.id in _forever_loops(function) and name in super_loops)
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
            f"{_line(source, function)}: {name} is {length} lines"
            for source in self.files
            for function, name in _functions(source.root)
            for length in (function.end_point.row - function.start_point.row + 1,)
            if length > self.rules.max_function_lines
        ]

    def assertions(self) -> list[str]:
        names = {*self.rules.assertion_names, *self.settings.assertion_names}
        exempt = set(self.settings.allowlists.assertion_exempt)
        return [
            f"{_line(source, function)}: {name} has {count} assertions"
            for source in self.files
            for function, name in _functions(source.root)
            for count in (sum(callee in names for _, callee in _calls(function)),)
            if count < self.rules.min_assertions and name not in exempt
        ]

    def globals(self) -> list[str]:
        allowed = set(self.settings.allowlists.globals)
        return [
            f"{_line(source, node)}: mutable file-scope {name}"
            for source in self.files
            for node, name in _mutable_globals(source)
            if f"{source.name}:{name}" not in allowed
        ]

    def _directive_allowed(self, source: SourceFile, node: Node) -> bool:
        if node.type == NodeType.PREPROC_DEF:
            value = node.child_by_field_name(Field.VALUE)
            return (
                UPPERCASE_RE.match(_text(node.child_by_field_name(Field.NAME))) is not None
                and value is not None
                and CONSTANT_VALUE_RE.match(_text(value).strip()) is not None
            )
        return (
            node.type == NodeType.PREPROC_FUNCTION_DEF
            and source.name == self.rules.assertion_header
            and " ".join(_text(node).split()) == " ".join(self.rules.assertion_define.split())
        )

    def preprocessor(self) -> list[str]:
        guards = {source.path: _guard(source) for source in self.files}
        return [
            f"{_line(source, node)}: {node.type} not allowed"
            for source, node in self._each(DIRECTIVES)
            if node.id not in guards[source.path] and not self._directive_allowed(source, node)
        ]

    def pointers(self) -> list[str]:
        taken = self._defined() - set(self.settings.allowlists.callbacks)
        return (
            [
                f"{_line(source, node)}: double pointer"
                for source, node in self._each(DOUBLE_POINTERS)
            ]
            + [
                f"{_line(source, node)}: function pointer"
                for source, node in self._each(FUNCTION_POINTERS)
            ]
            + [
                f"{_line(source, node)}: address of {_text(node)} taken"
                for source, node in self._each(IDENTIFIERS)
                if _text(node) in taken and _takes_address(node)
            ]
        )

    def parse_errors(self) -> list[str]:
        return [
            f"{_line(source, node)}: cannot parse {_text(node)!r}"
            for source, node in self._each(PARSE_ERRORS)
        ]

    def stale_allowlist(self) -> list[str]:
        defined = self._defined()
        allow = self.settings.allowlists
        found = {
            f"{source.name}:{name}" for source in self.files for _, name in _mutable_globals(source)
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


def check_sources(
    paths: Sequence[Path], base: Path, settings: CriticalSettings, rules: FixedRules
) -> dict[str, list[str]]:
    checker = SourceChecker.parse(paths, base, settings, rules)
    return {
        Check.LOOP_BOUNDS: checker.loop_bounds(),
        Check.FUNCTION_LENGTH: checker.function_length(),
        Check.DYNAMIC_CALLS: checker.dynamic_calls(),
        Check.BANNED_CALLS: checker.banned_calls(),
        Check.ASSERTIONS: checker.assertions(),
        Check.GLOBALS: checker.globals(),
        Check.PREPROCESSOR: checker.preprocessor(),
        Check.POINTERS: checker.pointers(),
        Check.PARSE: checker.parse_errors(),
        Check.STALE_ALLOWLIST: checker.stale_allowlist(),
    }
