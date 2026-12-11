import copy
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final

import tree_sitter_c
from safelint import DEFAULTS, SafetyEngine
from tree_sitter import Language, Node, Parser, Query, QueryCursor

from markcom.critical.settings import CriticalSettings, FixedRules


class Check(StrEnum):
    SAFELINT = "safelint"
    LOOP_BOUNDS = "loop_bounds"
    BANNED_CALLS = "banned_calls"
    PREPROCESSOR = "preprocessor"
    POINTERS = "pointers"
    STALE_ALLOWLIST = "stale_allowlist"


class Allowlist(StrEnum):
    SUPER_LOOPS = "super_loops"
    CALLBACKS = "callbacks"
    ASSERTION_EXEMPT = "assertion_exempt"
    GLOBALS = "globals"


class SafelintRule(StrEnum):
    FUNCTION_LENGTH = "function_length"
    GLOBAL_MUTATION = "global_mutation"
    MISSING_ASSERTIONS = "missing_assertions"
    DYNAMIC_ALLOCATION = "dynamic_allocation"


class NodeType(StrEnum):
    BINARY_EXPRESSION = "binary_expression"
    FOR_STATEMENT = "for_statement"
    NUMBER_LITERAL = "number_literal"


class Field(StrEnum):
    CONDITION = "condition"
    DECLARATOR = "declarator"
    OPERATOR = "operator"
    VALUE = "value"


class Capture(StrEnum):
    BOUND = "bound"
    CALL = "call"
    FOUND = "found"
    FUNCTION = "function"
    GUARD = "guard"
    NAME = "name"


# markcom's own checks are stricter where these overlap them
SAFELINT_OFF: Final = (
    "unbounded_loops",
    "complex_macro",
    "conditional_compilation",
    "restricted_pointers",
)
C_LANGUAGE: Final = Language(tree_sitter_c.language())
UPPERCASE_RE: Final = re.compile(r"^[A-Z][A-Z0-9_]*$")
CONSTANT_VALUE_RE: Final = re.compile(r"^\(?-?[\w.]+\)?$")
LOOP_JOINS: Final = frozenset({"&&", "<", "<="})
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
FOREVER: Final = Query(C_LANGUAGE, "(for_statement !initializer !condition !update) @found")
BOUNDS: Final = Query(
    C_LANGUAGE,
    """(binary_expression operator: ["<" "<="] right: [
         (number_literal) @bound
         (identifier) @bound
         (cast_expression value: [(number_literal) (identifier)] @bound)
         (parenthesized_expression [(number_literal) (identifier)] @bound)
       ])""",
)
GLOBALS: Final = Query(
    C_LANGUAGE,
    """[(translation_unit (declaration declarator: (_) @found))
        (preproc_ifdef (declaration declarator: (_) @found))
        (preproc_if (declaration declarator: (_) @found))]""",
)
DIRECTIVES: Final = Query(
    C_LANGUAGE,
    """[(preproc_if) (preproc_ifdef) (preproc_elif) (preproc_elifdef) (preproc_else)
        (preproc_call) (preproc_def) (preproc_function_def)] @found""",
)
# the file's first directives, ignoring comments: #ifndef X_H then #define X_H
GUARD: Final = Query(
    C_LANGUAGE,
    """(translation_unit . (comment)* . (preproc_ifdef "#ifndef" name: (identifier) @name
         . (comment)* . (preproc_def name: (identifier) @defined !value) @guard) @guard
       (#eq? @name @defined)
       (#match? @name "^[A-Z][A-Z0-9_]*_H$"))""",
)
CONSTANT_DEFINES: Final = Query(
    C_LANGUAGE,
    """(preproc_def name: (identifier) @name value: (preproc_arg)) @found
       (#match? @name "^[A-Z][A-Z0-9_]*$")""",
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
POINTER_PROBLEMS: Final = (
    (DOUBLE_POINTERS, "double pointer"),
    (FUNCTION_POINTERS, "function pointer"),
)
# a function name used as a value: not called, not declared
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


@dataclass(frozen=True)
class SourceFile:
    file: Path
    path: str
    root: Node


@dataclass(frozen=True)
class Finding:
    check: Check
    text: str
    # the allowlist entry that would excuse this finding; None when nothing can
    excuse: tuple[Allowlist, str] | None


def _text(node: Node | None) -> str:
    return "" if node is None or node.text is None else node.text.decode()


def _found(query: Query, node: Node, capture: Capture = Capture.FOUND) -> list[Node]:
    return QueryCursor(query).captures(node).get(capture, [])


def _line(node: Node) -> int:
    return node.start_point.row + 1


def _pairs(query: Query, node: Node, first: Capture) -> Iterator[tuple[Node, str]]:
    for _, captures in QueryCursor(query).matches(node):
        (found,) = captures[first]
        (name,) = captures[Capture.NAME]
        yield found, _text(name)


def _declared_name(node: Node) -> str:
    current: Node | None = node
    while current is not None and current.child_by_field_name(Field.DECLARATOR) is not None:
        current = current.child_by_field_name(Field.DECLARATOR)
    return _text(current)


def _is_constant(define: Node) -> bool:
    return (
        CONSTANT_VALUE_RE.match(_text(define.child_by_field_name(Field.VALUE)).strip()) is not None
    )


def _is_bounded_for(loop: Node) -> bool:
    condition = loop.child_by_field_name(Field.CONDITION)
    # a bound is a `<`/`<=` clause of the condition reached only through `&&`
    return condition is not None and any(
        bound.type == NodeType.NUMBER_LITERAL or UPPERCASE_RE.match(_text(bound)) is not None
        for bound in _found(BOUNDS, condition, Capture.BOUND)
        if all(
            _text(parent.child_by_field_name(Field.OPERATOR)) in LOOP_JOINS
            for parent in _parents(bound, condition)
        )
    )


def _parents(node: Node, top: Node) -> Iterator[Node]:
    current = node.parent
    while current is not None and current != top:
        if current.type == NodeType.BINARY_EXPRESSION:
            yield current
        current = current.parent


def _safelint_config(settings: CriticalSettings, rules: FixedRules) -> dict[str, object]:
    config = copy.deepcopy(DEFAULTS)
    safelint_rules = config["rules"]
    for name in SAFELINT_OFF:
        safelint_rules[name]["enabled"] = False
    safelint_rules[SafelintRule.FUNCTION_LENGTH]["max_lines"] = rules.max_function_lines
    assertion_calls = list(rules.assertion_names)
    assertion_calls.extend(settings.assertion_names)
    safelint_rules[SafelintRule.MISSING_ASSERTIONS].update(
        enabled=True,
        min_assertions=rules.min_assertions,
        test_functions_only=False,
        assertion_calls_c=assertion_calls,
    )
    allocation = safelint_rules[SafelintRule.DYNAMIC_ALLOCATION]
    allocation["enabled"] = True
    allocation["allocation_calls_c"].extend(settings.dynamic_calls)
    return config


@dataclass(frozen=True)
class SourceChecker:
    files: tuple[SourceFile, ...]
    settings: CriticalSettings
    rules: FixedRules

    def _defined(self) -> set[str]:
        return {
            name
            for source in self.files
            for _, name in _pairs(FUNCTIONS, source.root, Capture.FUNCTION)
        }

    def _safelint_excuse(
        self, source: SourceFile, rule: str, line: int
    ) -> tuple[Allowlist, str] | None:
        if rule == SafelintRule.GLOBAL_MUTATION:
            names = [
                _declared_name(node) for node in _found(GLOBALS, source.root) if _line(node) == line
            ]
            return (Allowlist.GLOBALS, f"{source.file.name}:{names[-1]}") if names else None
        if rule == SafelintRule.MISSING_ASSERTIONS:
            functions = [
                name
                for function, name in _pairs(FUNCTIONS, source.root, Capture.FUNCTION)
                if _line(function) <= line <= function.end_point.row + 1
            ]
            return (Allowlist.ASSERTION_EXEMPT, functions[-1]) if functions else None
        return None

    def safelint(self) -> Iterator[Finding]:
        engine = SafetyEngine(_safelint_config(self.settings, self.rules))
        for source in self.files:
            result = engine.check_file(str(source.file))
            # suppressed findings still count: no inline suppressions
            violations = list(result.violations)
            violations.extend(result.suppressed)
            for violation in violations:
                yield Finding(
                    Check.SAFELINT,
                    f"{source.path}:{violation.lineno}: {violation.rule}: {violation.message}",
                    self._safelint_excuse(source, violation.rule, violation.lineno),
                )

    def loop_bounds(self) -> Iterator[Finding]:
        for source in self.files:
            for function, name in _pairs(FUNCTIONS, source.root, Capture.FUNCTION):
                forever = {loop.id for loop in _found(FOREVER, function)}
                for loop in _found(LOOPS, function):
                    if loop.type == NodeType.FOR_STATEMENT and _is_bounded_for(loop):
                        continue
                    kind = loop.type.removesuffix(STATEMENT_SUFFIX)
                    yield Finding(
                        Check.LOOP_BOUNDS,
                        f"{source.path}:{_line(loop)}: {name} has an unbounded {kind}",
                        (Allowlist.SUPER_LOOPS, name) if loop.id in forever else None,
                    )

    def banned_calls(self) -> Iterator[Finding]:
        banned = set(self.rules.banned_calls)
        for source in self.files:
            for call, name in _pairs(CALLS, source.root, Capture.CALL):
                if name in banned:
                    yield Finding(
                        Check.BANNED_CALLS, f"{source.path}:{_line(call)}: calls {name}", None
                    )

    def preprocessor(self) -> Iterator[Finding]:
        assertion = " ".join(self.rules.assertion_define.split())
        for source in self.files:
            allowed = {node.id for node in _found(GUARD, source.root, Capture.GUARD)} | {
                node.id for node in _found(CONSTANT_DEFINES, source.root) if _is_constant(node)
            }
            for node in _found(DIRECTIVES, source.root):
                is_assertion = (
                    source.file.name == self.rules.assertion_header
                    and " ".join(_text(node).split()) == assertion
                )
                if node.id not in allowed and not is_assertion:
                    yield Finding(
                        Check.PREPROCESSOR,
                        f"{source.path}:{_line(node)}: {node.type} not allowed",
                        None,
                    )

    def pointers(self) -> Iterator[Finding]:
        defined = self._defined()
        for source in self.files:
            for query, problem in POINTER_PROBLEMS:
                for node in _found(query, source.root):
                    yield Finding(Check.POINTERS, f"{source.path}:{_line(node)}: {problem}", None)
            for node in _found(ADDRESSES, source.root):
                name = _text(node)
                if name in defined:
                    yield Finding(
                        Check.POINTERS,
                        f"{source.path}:{_line(node)}: address of {name} taken",
                        (Allowlist.CALLBACKS, name),
                    )


def check_sources(
    paths: Sequence[Path], base: Path, settings: CriticalSettings, rules: FixedRules
) -> dict[str, list[str]]:
    parser = Parser(C_LANGUAGE)
    checker = SourceChecker(
        tuple(
            SourceFile(
                path,
                path.relative_to(base, walk_up=True).as_posix(),
                parser.parse(path.read_bytes()).root_node,
            )
            for path in sorted(paths)
        ),
        settings,
        rules,
    )
    findings: list[Finding] = []
    findings.extend(checker.safelint())
    findings.extend(checker.loop_bounds())
    findings.extend(checker.banned_calls())
    findings.extend(checker.preprocessor())
    findings.extend(checker.pointers())
    allowed = {kind: set(getattr(settings.allowlists, kind)) for kind in Allowlist}
    used = {
        f.excuse for f in findings if f.excuse is not None and f.excuse[1] in allowed[f.excuse[0]]
    }
    result: dict[str, list[str]] = {check: [] for check in Check}
    for finding in findings:
        if finding.excuse not in used:
            result[finding.check].append(finding.text)
    result[Check.STALE_ALLOWLIST] = [
        f"{kind} entry {entry} excuses nothing"
        for kind in Allowlist
        for entry in sorted(allowed[kind])
        if (kind, entry) not in used
    ]
    return result
