from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from tree_sitter import Node, Parser

from markcom.critical.findings import Check, Excuse, Finding, SourceFile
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
    POINTER_PROBLEMS,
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

    def loop_bounds(self) -> Iterator[Finding]:
        for source in self.files:
            for function, name in named(FUNCTIONS, source.root):
                forever = {loop.id for loop in captured(FOREVER, function)}
                loops = [
                    loop for loop in captured(LOOPS, function, FOR) if not _is_bounded_for(loop)
                ]
                loops.extend(captured(LOOPS, function))
                for loop in loops:
                    kind = loop.type.removesuffix(STATEMENT_SUFFIX)
                    excuse = Excuse(self.settings.allowlists.super_loops, name)
                    yield Finding(
                        Check.LOOP_BOUNDS,
                        f"{source.path}:{start_line(loop)}: {name} has an unbounded {kind}",
                        excuse if loop.id in forever else None,
                    )

    def banned_calls(self) -> Iterator[Finding]:
        for source in self.files:
            for call, name in named(CALLS, source.root):
                if name in self.rules.banned_calls:
                    text = f"{source.path}:{start_line(call)}: calls {name}"
                    yield Finding(Check.BANNED_CALLS, text, None)

    def preprocessor(self) -> Iterator[Finding]:
        assertion = " ".join(self.rules.assertion_define.split())
        for source in self.files:
            allowed = {node.id for node in captured(ALLOWED_DIRECTIVES, source.root)}
            in_header = source.file.name == self.rules.assertion_header
            for node in captured(DIRECTIVES, source.root):
                is_assertion = in_header and " ".join(node_text(node).split()) == assertion
                if node.id not in allowed and not is_assertion:
                    text = f"{source.path}:{start_line(node)}: {node.type} not allowed"
                    yield Finding(Check.PREPROCESSOR, text, None)

    def pointers(self) -> Iterator[Finding]:
        defined = {name for source in self.files for _, name in named(FUNCTIONS, source.root)}
        for source in self.files:
            for query, problem in POINTER_PROBLEMS:
                for node in captured(query, source.root):
                    text = f"{source.path}:{start_line(node)}: {problem}"
                    yield Finding(Check.POINTERS, text, None)
            for node in captured(ADDRESSES, source.root):
                name = node_text(node)
                if name in defined:
                    yield Finding(
                        Check.POINTERS,
                        f"{source.path}:{start_line(node)}: address of {name} taken",
                        Excuse(self.settings.allowlists.callbacks, name),
                    )


def check_sources(
    paths: Sequence[Path], base: Path, settings: CriticalSettings, rules: FixedRules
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
    checker = SourceChecker(files, settings, rules)
    findings: list[Finding] = []
    findings.extend(check_safelint(files, settings, rules))
    findings.extend(checker.loop_bounds())
    findings.extend(checker.banned_calls())
    findings.extend(checker.preprocessor())
    findings.extend(checker.pointers())
    used = [finding.excuse for finding in findings if finding.excuse and finding.excuse.applies()]
    result: dict[str, list[str]] = {check: [] for check in Check}
    for finding in findings:
        if finding.excuse not in used:
            result[finding.check].append(finding.text)
    # pydantic models iterate as (field, value): each allowlist with its name
    result[Check.STALE_ALLOWLIST] = [
        f"{kind} entry {entry} excuses nothing"
        for kind, entries in settings.allowlists
        for entry in entries
        if Excuse(entries, entry) not in used
    ]
    return result
