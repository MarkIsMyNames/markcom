from collections.abc import Iterator
from typing import Final

import tree_sitter_c
from tree_sitter import Language, Node, Query, QueryCursor

FOUND: Final = "found"
NAME: Final = "name"
# tree-sitter counts rows and columns from 0, editors and compilers count from 1
FIRST_LINE: Final = 1
FIRST_COLUMN: Final = 1
C_LANGUAGE: Final = Language(tree_sitter_c.language())
FUNCTIONS: Final = Query(
    C_LANGUAGE,
    """(function_definition declarator: [
         (function_declarator declarator: (identifier) @name)
         (pointer_declarator declarator: (function_declarator declarator: (identifier) @name))
       ]) @found""",
)
# each named parameter of a function definition
PARAMETERS: Final = Query(
    C_LANGUAGE,
    """(function_definition declarator: [
         (function_declarator
           parameters: (parameter_list (parameter_declaration declarator: (_) @found)))
         (pointer_declarator declarator: (function_declarator
           parameters: (parameter_list (parameter_declaration declarator: (_) @found))))
       ])""",
)
IDENTIFIERS: Final = Query(C_LANGUAGE, "(identifier) @found")
# a parameter tested by an if, or set aside with (void)name when a callback's signature imposes it
PARAMETER_TESTS: Final = Query(
    C_LANGUAGE,
    """[(if_statement condition: (_) @found)
        (expression_statement (cast_expression
          type: (type_descriptor type: (primitive_type) @void (#eq? @void "void"))
          value: (identifier) @found))]""",
)
CALLS: Final = Query(C_LANGUAGE, "(call_expression function: (identifier) @name) @found")
LOOPS: Final = Query(C_LANGUAGE, "(for_statement) @for [(while_statement) (do_statement)] @found")
FOREVER: Final = Query(C_LANGUAGE, "(for_statement !initializer !condition !update) @found")
# `<`/`<=` a number or an UPPERCASE constant, optionally cast or parenthesised
BOUNDS: Final = Query(
    C_LANGUAGE,
    r"""(binary_expression operator: ["<" "<="] right: [
          (number_literal)
          (cast_expression value: (number_literal))
          (parenthesized_expression (number_literal))] @found)
        (binary_expression operator: ["<" "<="] right: [
          (identifier)
          (cast_expression value: (identifier))
          (parenthesized_expression (identifier))] @found
         (#match? @found "^(\\([a-z_0-9]+\\))?\\(?[A-Z][A-Z0-9_]*\\)?$"))""",
)
DIRECTIVES: Final = Query(
    C_LANGUAGE,
    """[(preproc_if) (preproc_ifdef) (preproc_elif) (preproc_elifdef) (preproc_else)
        (preproc_call) (preproc_def) (preproc_function_def)] @found""",
)
# allowed directives: the include guard, and `#define NAME value` with a plain value
ALLOWED_DIRECTIVES: Final = Query(
    C_LANGUAGE,
    r"""(translation_unit . (comment)* . (preproc_ifdef "#ifndef" name: (identifier) @name
          . (comment)* . (preproc_def name: (identifier) @defined !value) @found) @found
         (#eq? @name @defined)
         (#match? @name "^[A-Z][A-Z0-9_]*_H$"))
        (preproc_def name: (identifier) @constant value: (preproc_arg) @value
         (#match? @constant "^[A-Z][A-Z0-9_]*$")
         (#match? @value "^\\s*\\(?-?[\\w.]+\\)?\\s*$")) @found""",
)
# SafeLint's restricted_pointers covers declarators; casts are left to these
POINTER_CASTS: Final = (
    (
        Query(
            C_LANGUAGE,
            "(abstract_pointer_declarator declarator: (abstract_pointer_declarator)) @found",
        ),
        "cast to a double pointer",
    ),
    (
        Query(
            C_LANGUAGE,
            "(abstract_function_declarator declarator: (abstract_parenthesized_declarator)) @found",
        ),
        "cast to a function pointer",
    ),
)
# a name used as a value: not called and not declared
ADDRESSES: Final = Query(
    C_LANGUAGE,
    """[(argument_list (identifier) @found)
        (argument_list (pointer_expression argument: (identifier) @found))
        (assignment_expression right: (identifier) @found)
        (assignment_expression right: (pointer_expression argument: (identifier) @found))
        (init_declarator value: (identifier) @found)
        (init_declarator value: (pointer_expression argument: (identifier) @found))
        (return_statement (identifier) @found)
        (conditional_expression (identifier) @found)]""",
)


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
