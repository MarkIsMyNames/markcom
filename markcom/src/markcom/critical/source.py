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
    LOOPS,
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
    result: dict[str, list[str]] = {check: [] for check in Check}
    for finding in findings:
        result[finding.check].append(finding.text)
    result[Check.STALE_ALLOWLIST] = allow.stale()
    return result
