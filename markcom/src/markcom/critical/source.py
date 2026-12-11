import copy
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final

import tree_sitter_c
from safelint import DEFAULTS, SafetyEngine
from safelint.rules.c_rules import (
    ComplexMacroRule,
    ConditionalCompilationRule,
    DynamicAllocationRule,
    RestrictedPointersRule,
)
from safelint.rules.documentation import MissingAssertionsRule
from safelint.rules.function_length import FunctionLengthRule
from safelint.rules.loop_safety import UnboundedLoopRule
from safelint.rules.state_purity import GlobalMutationRule
from tree_sitter import Language, Node, Parser, Query, QueryCursor

from markcom.critical.settings import CriticalSettings, FixedRules


class Check(StrEnum):
    SAFELINT = "safelint"
    LOOP_BOUNDS = "loop_bounds"
    BANNED_CALLS = "banned_calls"
    PREPROCESSOR = "preprocessor"
    POINTERS = "pointers"
    STALE_ALLOWLIST = "stale_allowlist"


# markcom's own checks are stricter where these overlap them
SAFELINT_OFF: Final = (
    UnboundedLoopRule.name,
    ComplexMacroRule.name,
    ConditionalCompilationRule.name,
    RestrictedPointersRule.name,
)
FOUND: Final = "found"
NAME: Final = "name"
FOR: Final = "for"
CONDITION: Final = "condition"
OR: Final = "||"
STATEMENT_SUFFIX: Final = "_statement"
C_LANGUAGE: Final = Language(tree_sitter_c.language())
FUNCTIONS: Final = Query(
    C_LANGUAGE,
    """(function_definition declarator: [
         (function_declarator declarator: (identifier) @name)
         (pointer_declarator declarator: (function_declarator declarator: (identifier) @name))
       ]) @found""",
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
GLOBALS: Final = Query(
    C_LANGUAGE,
    """[(translation_unit (declaration declarator: (_) @found))
        (preproc_ifdef (declaration declarator: (_) @found))
        (preproc_if (declaration declarator: (_) @found))]""",
)
IDENTIFIERS: Final = Query(C_LANGUAGE, "(identifier) @found")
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
POINTER_PROBLEMS: Final = (
    (
        Query(
            C_LANGUAGE,
            """[(pointer_declarator declarator: (pointer_declarator))
                (abstract_pointer_declarator declarator: (abstract_pointer_declarator))] @found""",
        ),
        "double pointer",
    ),
    (
        Query(
            C_LANGUAGE,
            """[(function_declarator declarator: (parenthesized_declarator))
                (abstract_function_declarator declarator: (abstract_parenthesized_declarator))
               ] @found""",
        ),
        "function pointer",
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


@dataclass(frozen=True)
class SourceFile:
    file: Path
    path: str
    root: Node


@dataclass(frozen=True)
class Finding:
    check: Check
    text: str
    # the allowlist that may excuse this finding, and the entry that would; None when none can
    excuse: tuple[Sequence[str], str] | None


def _text(node: Node | None) -> str:
    return "" if node is None or node.text is None else node.text.decode()


def _found(query: Query, node: Node, capture: str = FOUND) -> list[Node]:
    return QueryCursor(query).captures(node).get(capture, [])


def _line(node: Node) -> int:
    return node.start_point.row + 1


def _named(query: Query, node: Node) -> Iterator[tuple[Node, str]]:
    for _, captures in QueryCursor(query).matches(node):
        (found,) = captures[FOUND]
        (name,) = captures[NAME]
        yield found, _text(name)


def _is_bounded_for(loop: Node) -> bool:
    condition = loop.child_by_field_name(CONDITION)
    return condition is not None and OR not in _text(condition) and bool(_found(BOUNDS, condition))


def _safelint_config(settings: CriticalSettings, rules: FixedRules) -> dict[str, object]:
    config = copy.deepcopy(DEFAULTS)
    safelint_rules = config["rules"]
    for name in SAFELINT_OFF:
        safelint_rules[name]["enabled"] = False
    safelint_rules[FunctionLengthRule.name]["max_lines"] = rules.max_function_lines
    assertion_calls = list(rules.assertion_names)
    assertion_calls.extend(settings.assertion_names)
    safelint_rules[MissingAssertionsRule.name].update(
        enabled=True,
        min_assertions=rules.min_assertions,
        test_functions_only=False,
        assertion_calls_c=assertion_calls,
    )
    allocation = safelint_rules[DynamicAllocationRule.name]
    allocation["enabled"] = True
    allocation["allocation_calls_c"].extend(settings.dynamic_calls)
    return config


@dataclass(frozen=True)
class SourceChecker:
    files: tuple[SourceFile, ...]
    settings: CriticalSettings
    rules: FixedRules

    def _safelint_excuse(
        self, source: SourceFile, rule: str, line: int
    ) -> tuple[Sequence[str], str] | None:
        allow = self.settings.allowlists
        if rule == GlobalMutationRule.name:
            # a declarator's first identifier is the name it declares
            names = [
                _text(min(_found(IDENTIFIERS, node), key=lambda name: name.start_byte))
                for node in _found(GLOBALS, source.root)
                if _line(node) == line
            ]
            return (allow.globals, f"{source.file.name}:{names[-1]}") if names else None
        if rule == MissingAssertionsRule.name:
            functions = [
                name
                for function, name in _named(FUNCTIONS, source.root)
                if _line(function) <= line <= function.end_point.row + 1
            ]
            return (allow.assertion_exempt, functions[-1]) if functions else None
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
            for function, name in _named(FUNCTIONS, source.root):
                forever = {loop.id for loop in _found(FOREVER, function)}
                loops = [loop for loop in _found(LOOPS, function, FOR) if not _is_bounded_for(loop)]
                loops.extend(_found(LOOPS, function))
                for loop in loops:
                    kind = loop.type.removesuffix(STATEMENT_SUFFIX)
                    yield Finding(
                        Check.LOOP_BOUNDS,
                        f"{source.path}:{_line(loop)}: {name} has an unbounded {kind}",
                        (self.settings.allowlists.super_loops, name)
                        if loop.id in forever
                        else None,
                    )

    def banned_calls(self) -> Iterator[Finding]:
        for source in self.files:
            for call, name in _named(CALLS, source.root):
                if name in self.rules.banned_calls:
                    yield Finding(
                        Check.BANNED_CALLS, f"{source.path}:{_line(call)}: calls {name}", None
                    )

    def preprocessor(self) -> Iterator[Finding]:
        assertion = " ".join(self.rules.assertion_define.split())
        for source in self.files:
            allowed = {node.id for node in _found(ALLOWED_DIRECTIVES, source.root)}
            in_header = source.file.name == self.rules.assertion_header
            for node in _found(DIRECTIVES, source.root):
                is_assertion = in_header and " ".join(_text(node).split()) == assertion
                if node.id not in allowed and not is_assertion:
                    text = f"{source.path}:{_line(node)}: {node.type} not allowed"
                    yield Finding(Check.PREPROCESSOR, text, None)

    def pointers(self) -> Iterator[Finding]:
        defined = {name for source in self.files for _, name in _named(FUNCTIONS, source.root)}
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
                        (self.settings.allowlists.callbacks, name),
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
    excused = [
        finding
        for finding in findings
        if finding.excuse is not None and finding.excuse[1] in finding.excuse[0]
    ]
    result: dict[str, list[str]] = {check: [] for check in Check}
    for finding in findings:
        if finding not in excused:
            result[finding.check].append(finding.text)
    # pydantic models iterate as (field, value): each allowlist with its name
    result[Check.STALE_ALLOWLIST] = [
        f"{kind} entry {entry} excuses nothing"
        for kind, entries in settings.allowlists
        for entry in entries
        if not any(f.excuse[0] is entries and f.excuse[1] == entry for f in excused if f.excuse)
    ]
    return result
