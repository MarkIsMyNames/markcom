"""What every SafeLint language's syntax tree has in common, read by node type and field name."""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from tree_sitter import Node, Query, QueryCursor

from markcom.critical.findings import Check, Finding

FOUND: Final = "found"
# tree-sitter counts rows and columns from 0, editors and compilers count from 1
FIRST_LINE: Final = 1
FIRST_COLUMN: Final = 1

BODY: Final = "body"
CONDITION: Final = "condition"
DECLARATOR: Final = "declarator"
NAME: Final = "name"
PARAMETERS: Final = "parameters"

FUNCTION_TYPES: Final = frozenset(
    {
        "arrow_function",
        "constructor_declaration",
        "function_declaration",
        "function_definition",
        "function_expression",
        "function_item",
        "generator_function_declaration",
        "method_declaration",
        "method_definition",
    }
)
CALL_TYPES: Final = frozenset(
    {
        "call",
        "call_expression",
        "function_call_expression",
        "macro_invocation",
        "member_call_expression",
        "method_invocation",
        "new_expression",
        "object_creation_expression",
        "scoped_call_expression",
    }
)
# the field naming what is called differs by grammar
CALLEE_FIELDS: Final = ("function", "macro", "constructor", NAME, "type")
IDENTIFIER_TYPES: Final = frozenset(
    {"identifier", "shorthand_property_identifier_pattern", "variable_name"}
)
UNPACKED_JAVASCRIPT: Final = frozenset({"array_pattern", "object_pattern"})
QUALIFIER: Final = re.compile(r"::|->|\.")


@dataclass(frozen=True)
class SourceFile:
    file: Path
    path: str
    language: str
    root: Node

    def finding(self, check: Check, line: int, text: str) -> Finding:
        return Finding(check, f"{self.path}:{line}: {text}")


def node_text(node: Node | None) -> str:
    return "" if node is None or node.text is None else node.text.decode()


def captured(query: Query, node: Node, capture: str = FOUND) -> list[Node]:
    return QueryCursor(query).captures(node).get(capture, [])


def start_line(node: Node) -> int:
    return node.start_point.row + FIRST_LINE


def node_at(root: Node, line: int, column_start: int | None, column_end: int | None) -> Node | None:
    if column_start is None or column_end is None:
        return None
    row = line - FIRST_LINE
    return root.descendant_for_point_range(
        (row, column_start - FIRST_COLUMN), (row, column_end - FIRST_COLUMN)
    )


def descendants(node: Node, types: frozenset[str]) -> Iterator[Node]:
    """In source order, the node itself included."""
    waiting = [node]
    while waiting:
        current = waiting.pop()
        if current.type in types:
            yield current
        waiting.extend(reversed(current.children))


def unqualified(name: str) -> str:
    return QUALIFIER.split(name)[-1]


def _innermost_declarator(function: Node) -> Node:
    # C and C++ wrap the name: `int *f(void)` is a pointer to a function declarator
    current = function
    while (inner := current.child_by_field_name(DECLARATOR)) is not None:
        current = inner
    return current


def function_name(function: Node) -> str:
    name = function.child_by_field_name(NAME)
    if name is None and function.child_by_field_name(DECLARATOR) is not None:
        name = _innermost_declarator(function)
    if name is None and function.parent is not None:
        # `const f = (x) => {}`: the variable names it
        name = function.parent.child_by_field_name(NAME)
    return unqualified(node_text(name))


def functions(root: Node) -> Iterator[tuple[Node, str]]:
    """Each function with a body and a name; inline callbacks belong to the function around them."""
    for function in descendants(root, FUNCTION_TYPES):
        name = function_name(function)
        if name and function.child_by_field_name(BODY) is not None:
            yield function, name


def enclosing_function(node: Node) -> str:
    current = node.parent
    while current is not None:
        if current.type in FUNCTION_TYPES and (name := function_name(current)):
            return name
        current = current.parent
    return ""


def calls(node: Node) -> Iterator[tuple[Node, str]]:
    for call in descendants(node, CALL_TYPES):
        fields = (call.child_by_field_name(field) for field in CALLEE_FIELDS)
        # PHP's `new Pool()` names no field
        callees = (*fields, *call.named_children)
        yield call, node_text(next((callee for callee in callees if callee is not None), None))


def identifiers(node: Node) -> list[str]:
    return [node_text(identifier) for identifier in descendants(node, IDENTIFIER_TYPES)]


def _parameter_list(function: Node) -> Node | None:
    current: Node | None = function
    while current is not None:
        parameters = current.child_by_field_name(PARAMETERS)
        if parameters is not None:
            return parameters
        current = current.child_by_field_name(DECLARATOR)
    return None


def parameters(function: Node) -> Iterator[tuple[Node, str]]:
    listed = _parameter_list(function)
    for parameter in [] if listed is None else listed.named_children:
        declarator = parameter.child_by_field_name(DECLARATOR)
        # Go names several at once (`a, b int`), Rust and TypeScript may unpack a pattern
        named = [
            *parameter.children_by_field_name(NAME),
            *parameter.children_by_field_name("pattern"),
        ]
        if parameter.type in UNPACKED_JAVASCRIPT:
            names = identifiers(parameter)
        elif named:
            names = [name for node in named for name in identifiers(node)]
        else:
            # the declared name leads: `*p`, `buf[N]`, `x: int`
            names = identifiers(declarator or parameter)[:1]
        for name in names:
            yield parameter, name
