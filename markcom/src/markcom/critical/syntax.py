"""What the C, C++ and Rust syntax trees have in common, read by node type and field name."""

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
PATTERN: Final = "pattern"

FUNCTION_TYPES: Final = frozenset({"function_definition", "function_item"})
CALL_TYPES: Final = frozenset({"call_expression", "macro_invocation", "new_expression"})
# the field naming what is called, by call type
CALLEE_FIELDS: Final = ("function", "macro", "type")
IDENTIFIER_TYPES: Final = frozenset({"identifier"})
# these wrap a declarator without naming the field
WRAPPER_TYPES: Final = frozenset({"parenthesized_declarator", "reference_declarator"})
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


def _declarators(function: Node) -> Iterator[Node]:
    """From the function down to its name: `int *f(void)` wraps a function declarator."""
    current: Node | None = function
    while current is not None:
        yield current
        inner = current.child_by_field_name(DECLARATOR)
        if inner is None and current.type in WRAPPER_TYPES:
            inner = current.named_children[0]
        current = inner


def qualified_name(function: Node) -> str:
    # Rust names the function itself, C and C++ its innermost declarator
    *_, innermost = _declarators(function)
    return node_text(function.child_by_field_name(NAME) or innermost)


def function_name(function: Node) -> str:
    return unqualified(qualified_name(function))


def functions(root: Node) -> Iterator[tuple[Node, str]]:
    """Each function with a body; lambdas and closures belong to the function around them."""
    for function in descendants(root, FUNCTION_TYPES):
        if function.child_by_field_name(BODY) is not None:
            yield function, function_name(function)


def enclosing_function(node: Node) -> str:
    current = node.parent
    while current is not None:
        if current.type in FUNCTION_TYPES:
            return function_name(current)
        current = current.parent
    return ""


def calls(node: Node) -> Iterator[tuple[Node, str]]:
    for call in descendants(node, CALL_TYPES):
        fields = (call.child_by_field_name(field) for field in CALLEE_FIELDS)
        yield call, node_text(next((field for field in fields if field is not None), None))


def identifiers(node: Node) -> list[str]:
    return [node_text(identifier) for identifier in descendants(node, IDENTIFIER_TYPES)]


def parameters(function: Node) -> Iterator[tuple[Node, str]]:
    innermost: list[Node] = []
    for node in _declarators(function):
        # a function returning a function pointer has two lists; its own is the inner one
        if (listed := node.child_by_field_name(PARAMETERS)) is not None:
            innermost = listed.named_children
    for parameter in innermost:
        pattern = parameter.child_by_field_name(PATTERN)
        declarator = parameter.child_by_field_name(DECLARATOR)
        # Rust may unpack several names
        names = [] if pattern is None else identifiers(pattern)
        if declarator is not None:
            # the declared name leads: `*p`, `buf[N]`
            names = identifiers(declarator)[:1]
        for name in names:
            yield parameter, name
