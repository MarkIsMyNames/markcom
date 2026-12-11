import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import tree_sitter_c
from tree_sitter import Language, Node, Parser, Query, QueryCursor

from markcom.critical.settings import CriticalSettings, FixedRules

C_LANGUAGE: Final = Language(tree_sitter_c.language())
UPPERCASE_RE: Final = re.compile(r"^[A-Z][A-Z0-9_]*$")
GUARD_RE: Final = re.compile(r"^[A-Z][A-Z0-9_]*_H$")
CONSTANT_VALUE_RE: Final = re.compile(r"^\(?-?[\w.]+\)?$")
BOUND_OPERATORS: Final = frozenset({"<", "<="})
IFNDEF: Final = "#ifndef"
CONST: Final = "const"
EXTERN: Final = "extern"
FUNCTIONS: Final = Query(
    C_LANGUAGE,
    """(function_definition declarator: [
         (function_declarator declarator: (identifier) @name)
         (pointer_declarator declarator: (function_declarator declarator: (identifier) @name))
       ]) @function""",
)
CALLS: Final = Query(C_LANGUAGE, "(call_expression function: (identifier) @name) @call")
LOOPS: Final = Query(C_LANGUAGE, "[(for_statement) (while_statement) (do_statement)] @loop")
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
IDENTIFIERS: Final = Query(C_LANGUAGE, "(identifier) @found")
PARSE_ERRORS: Final = Query(C_LANGUAGE, "[(ERROR) (MISSING)] @found")


@dataclass(frozen=True)
class SourceFile:
    path: str
    name: str
    root: Node


def _text(node: Node | None) -> str:
    return "" if node is None or node.text is None else node.text.decode()


def _found(query: Query, node: Node, capture: str = "found") -> list[Node]:
    return QueryCursor(query).captures(node).get(capture, [])


def _line(source: SourceFile, node: Node) -> str:
    return f"{source.path}:{node.start_point.row + 1}"


def _functions(node: Node) -> Iterator[tuple[Node, str]]:
    for _, captures in QueryCursor(FUNCTIONS).matches(node):
        yield captures["function"][0], _text(captures["name"][0])


def _calls(node: Node) -> Iterator[tuple[Node, str]]:
    for _, captures in QueryCursor(CALLS).matches(node):
        yield captures["call"][0], _text(captures["name"][0])


def _is_bounded_for(loop: Node) -> bool:
    condition = loop.child_by_field_name("condition")
    # a bound is any `<`/`<=` clause of the condition joined only by `&&`
    return condition is not None and any(
        bound.type == "number_literal" or UPPERCASE_RE.match(_text(bound)) is not None
        for bound in _found(BOUNDS, condition, "bound")
        if _joined_by_and(bound, condition)
    )


def _joined_by_and(node: Node, condition: Node) -> bool:
    current = node.parent
    while current is not None and current != condition:
        operator = current.child_by_field_name("operator")
        if current.type == "binary_expression" and _text(operator) not in {"&&", *BOUND_OPERATORS}:
            return False
        current = current.parent
    return True


def _is_forever(loop: Node) -> bool:
    return loop.type == "for_statement" and not any(
        loop.child_by_field_name(field) for field in ("initializer", "condition", "update")
    )


def _declared_name(node: Node) -> str:
    current: Node | None = node
    while current is not None and current.type != "identifier":
        current = current.child_by_field_name("declarator")
    return _text(current)


def _is_mutable(declaration: Node, declarator: Node) -> bool:
    words = {
        _text(child)
        for child in declaration.children
        if child.type in {"storage_class_specifier", "type_qualifier"}
    }
    target = (
        declarator.child_by_field_name("declarator")
        if declarator.type == "init_declarator"
        else declarator
    )
    if EXTERN in words or target is None or target.type == "function_declarator":
        return False
    if target.type == "pointer_declarator":
        return not any(
            _text(child) == CONST for child in target.children if child.type == "type_qualifier"
        )
    return CONST not in words


def _mutable_globals(source: SourceFile) -> Iterator[tuple[Node, str]]:
    for declaration in _found(GLOBALS, source.root):
        for declarator in declaration.children_by_field_name("declarator"):
            if _is_mutable(declaration, declarator):
                yield declarator, _declared_name(declarator)


def _guard(source: SourceFile) -> set[int]:
    first = next((n for n in source.root.named_children if n.type != "comment"), None)
    if first is None or first.type != "preproc_ifdef" or _text(first.children[0]) != IFNDEF:
        return set()
    name = _text(first.child_by_field_name("name"))
    definer = next((n for n in first.named_children[1:] if n.type != "comment"), None)
    if (
        not GUARD_RE.match(name)
        or definer is None
        or definer.type != "preproc_def"
        or _text(definer.child_by_field_name("name")) != name
        or definer.child_by_field_name("value") is not None
    ):
        return set()
    return {first.id, definer.id}


def _takes_address(node: Node) -> bool:
    parent = node.parent
    return not (
        parent is None
        or parent.type in {"function_declarator", "abstract_function_declarator"}
        or (parent.type == "call_expression" and parent.child_by_field_name("function") == node)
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
            f"{_line(source, loop)}: {name} has an unbounded {loop.type.removesuffix('_statement')}"
            for source in self.files
            for function, name in _functions(source.root)
            for loop in _found(LOOPS, function, "loop")
            if not (loop.type == "for_statement" and _is_bounded_for(loop))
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
        if node.type == "preproc_def":
            value = node.child_by_field_name("value")
            return (
                UPPERCASE_RE.match(_text(node.child_by_field_name("name"))) is not None
                and value is not None
                and CONSTANT_VALUE_RE.match(_text(value).strip()) is not None
            )
        return (
            node.type == "preproc_function_def"
            and source.name == self.rules.assertion_header
            and " ".join(_text(node).split()) == " ".join(self.rules.assertion_define.split())
        )

    def preprocessor(self) -> list[str]:
        guards = {source.path: _guard(source) for source in self.files}
        return [
            f"{_line(source, node)}: {_text(node).splitlines()[0].strip()}"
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
