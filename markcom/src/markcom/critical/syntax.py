from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from tree_sitter import Node, Query, QueryCursor

from markcom.critical.findings import Check, Finding

FOUND: Final = "found"
NAME: Final = "name"
# tree-sitter counts rows and columns from 0, editors and compilers count from 1
FIRST_LINE: Final = 1
FIRST_COLUMN: Final = 1


@dataclass(frozen=True)
class SourceFile:
    file: Path
    path: str
    root: Node

    def finding(self, check: Check, line: int, text: str) -> Finding:
        return Finding(check, f"{self.path}:{line}: {text}")


def node_text(node: Node | None) -> str:
    return "" if node is None or node.text is None else node.text.decode()


def captured(query: Query, node: Node, capture: str = FOUND) -> list[Node]:
    return QueryCursor(query).captures(node).get(capture, [])


def start_line(node: Node) -> int:
    return node.start_point.row + FIRST_LINE


def named(query: Query, node: Node) -> Iterator[tuple[Node, str]]:
    for _, captures in QueryCursor(query).matches(node):
        (match,) = captures[FOUND]
        (name,) = captures[NAME]
        yield match, node_text(name)


def node_at(root: Node, line: int, column_start: int | None, column_end: int | None) -> Node | None:
    if column_start is None or column_end is None:
        return None
    row = line - FIRST_LINE
    return root.descendant_for_point_range(
        (row, column_start - FIRST_COLUMN), (row, column_end - FIRST_COLUMN)
    )
