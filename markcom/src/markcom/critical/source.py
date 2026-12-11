from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from tree_sitter import Node, Parser

from markcom.critical.findings import AllowlistUse, Check, DeviationUse, Finding, SourceFile
from markcom.critical.queries import (
    ADDRESSES,
    ALLOWED_DIRECTIVES,
    BOUNDS,
    C_LANGUAGE,
    CALLS,
    DIRECTIVES,
    FOREVER,
    FUNCTIONS,
    IDENTIFIERS,
    LOOPS,
    PARAMETER_TESTS,
    PARAMETERS,
    POINTER_CASTS,
    captured,
    named,
    node_text,
    start_line,
)
from markcom.critical.safelint_check import check_safelint
from markcom.critical.settings import CriticalSettings, FixedRules

FOR: Final = "for"
CONDITION: Final = "condition"
OR: Final = "||"
STATEMENT_SUFFIX: Final = "_statement"


def _is_bounded_for(loop: Node) -> bool:
    condition = loop.child_by_field_name(CONDITION)
    return (
        condition is not None
        and OR not in node_text(condition)
        and bool(captured(BOUNDS, condition))
    )


@dataclass(frozen=True)
class SourceChecker:
    files: tuple[SourceFile, ...]
    settings: CriticalSettings
    rules: FixedRules
    allow: AllowlistUse

    def loop_bounds(self) -> Iterator[Finding]:
        for source in self.files:
            for function, name in named(FUNCTIONS, source.root):
                forever = {loop.id for loop in captured(FOREVER, function)}
                loops = [
                    loop for loop in captured(LOOPS, function, FOR) if not _is_bounded_for(loop)
                ]
                loops.extend(captured(LOOPS, function))
                super_loops = self.settings.allowlists.super_loops
                for loop in loops:
                    if loop.id in forever and self.allow.excuses(super_loops, name):
                        continue
                    kind = loop.type.removesuffix(STATEMENT_SUFFIX)
                    yield Finding(
                        Check.LOOP_BOUNDS,
                        f"{source.path}:{start_line(loop)}: {name} has an unbounded {kind}",
                    )

    def banned_calls(self) -> Iterator[Finding]:
        for source in self.files:
            for call, name in named(CALLS, source.root):
                if name in self.rules.banned_calls:
                    text = f"{source.path}:{start_line(call)}: calls {name}"
                    yield Finding(Check.BANNED_CALLS, text)

    def preprocessor(self) -> Iterator[Finding]:
        assertion = " ".join(self.rules.assertion_define.split())
        for source in self.files:
            allowed = {node.id for node in captured(ALLOWED_DIRECTIVES, source.root)}
            in_header = source.file.name == self.rules.assertion_header
            for node in captured(DIRECTIVES, source.root):
                is_assertion = in_header and " ".join(node_text(node).split()) == assertion
                if node.id not in allowed and not is_assertion:
                    text = f"{source.path}:{start_line(node)}: {node.type} not allowed"
                    yield Finding(Check.PREPROCESSOR, text)

    def pointers(self) -> Iterator[Finding]:
        defined = {name for source in self.files for _, name in named(FUNCTIONS, source.root)}
        for source in self.files:
            for query, problem in POINTER_CASTS:
                for node in captured(query, source.root):
                    text = f"{source.path}:{start_line(node)}: {problem}"
                    yield Finding(Check.POINTERS, text)
            for node in captured(ADDRESSES, source.root):
                name = node_text(node)
                if name in defined and not self.allow.excuses(
                    self.settings.allowlists.callbacks, name
                ):
                    text = f"{source.path}:{start_line(node)}: address of {name} taken"
                    yield Finding(Check.POINTERS, text)

    def parameter_checks(self) -> Iterator[Finding]:
        # Power of Ten rule 7: each parameter is checked in an assertion or an if,
        # or set aside with (void)name
        assertions = frozenset({*self.rules.assertion_names, *self.settings.assertion_names})
        exempt = self.settings.allowlists.assertion_exempt
        for source in self.files:
            for function, name in named(FUNCTIONS, source.root):
                checked = _checked_names(function, assertions)
                for declarator in captured(PARAMETERS, function):
                    parameter = _parameter_name(declarator)
                    if parameter in checked or self.allow.excuses(exempt, name):
                        continue
                    line = start_line(declarator)
                    text = f"{source.path}:{line}: {name} never checks {parameter}"
                    yield Finding(Check.PARAMETER_CHECKS, text)


def _parameter_name(declarator: Node) -> str:
    # the declared name is the first identifier: `*p`, `buf[]` and `p` all lead with it
    names = captured(IDENTIFIERS, declarator)
    return node_text(min(names, key=lambda node: node.start_byte)) if names else ""


def _checked_names(function: Node, assertions: frozenset[str]) -> set[str]:
    asserted = [call for call, name in named(CALLS, function) if name in assertions]
    checks = [*asserted, *captured(PARAMETER_TESTS, function)]
    return {
        node_text(identifier) for check in checks for identifier in captured(IDENTIFIERS, check)
    }


def check_sources(
    paths: Sequence[Path],
    base: Path,
    settings: CriticalSettings,
    rules: FixedRules,
    deviations: DeviationUse,
) -> dict[str, list[str]]:
    parser = Parser(C_LANGUAGE)
    files = tuple(
        SourceFile(
            path,
            path.relative_to(base, walk_up=True).as_posix(),
            parser.parse(path.read_bytes()).root_node,
        )
        for path in sorted(paths)
    )
    allow = AllowlistUse(settings.allowlists)
    checker = SourceChecker(files, settings, rules, allow)
    findings: list[Finding] = []
    findings.extend(check_safelint(files, settings, rules, allow, deviations))
    findings.extend(checker.loop_bounds())
    findings.extend(checker.banned_calls())
    findings.extend(checker.preprocessor())
    findings.extend(checker.pointers())
    findings.extend(checker.parameter_checks())
    result: dict[str, list[str]] = {check: [] for check in Check}
    for finding in findings:
        result[finding.check].append(finding.text)
    result[Check.STALE_ALLOWLIST] = allow.stale()
    return result
