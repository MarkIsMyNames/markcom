from typing import Final

import tree_sitter_c
from tree_sitter import Language, Query

C_LANGUAGE: Final = Language(tree_sitter_c.language())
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
