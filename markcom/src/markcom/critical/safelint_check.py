import copy
from collections.abc import Iterator
from typing import Final

from safelint import DEFAULTS, SafetyEngine
from safelint.rules.c_rules import (
    DynamicAllocationRule,
    RestrictedPointersRule,
)
from safelint.rules.documentation import MissingAssertionsRule
from safelint.rules.function_length import FunctionLengthRule
from safelint.rules.loop_safety import UnboundedLoopRule
from safelint.rules.state_purity import GlobalMutationRule
from tree_sitter import Node

from markcom.critical.findings import AllowlistUse, Check, Finding, SourceFile
from markcom.critical.queries import (
    FUNCTIONS,
    GLOBALS,
    IDENTIFIERS,
    captured,
    end_line,
    named,
    node_text,
    start_line,
)
from markcom.critical.settings import CriticalSettings, FixedRules

# on in SafeLint's defaults; markcom's loop_bounds is stricter
SAFELINT_OFF: Final = (UnboundedLoopRule.name,)

# off in SafeLint's defaults
SAFELINT_ON: Final = (
    RestrictedPointersRule.name,
    MissingAssertionsRule.name,
    DynamicAllocationRule.name,
)


def _safelint_config(settings: CriticalSettings, rules: FixedRules) -> dict[str, object]:
    config = copy.deepcopy(DEFAULTS)
    safelint_rules = config["rules"]
    for name in SAFELINT_OFF:
        safelint_rules[name]["enabled"] = False
    for name in SAFELINT_ON:
        safelint_rules[name]["enabled"] = True
    safelint_rules[FunctionLengthRule.name]["max_lines"] = rules.max_function_lines
    assertion_calls = list(rules.assertion_names)
    assertion_calls.extend(settings.assertion_names)
    safelint_rules[MissingAssertionsRule.name].update(
        min_assertions=rules.min_assertions,
        test_functions_only=False,
        assertion_calls_c=assertion_calls,
    )
    safelint_rules[DynamicAllocationRule.name]["allocation_calls_c"].extend(settings.dynamic_calls)
    return config


def _declared_name(declarator: Node) -> str:
    # a declarator's first identifier is the name it declares
    return node_text(min(captured(IDENTIFIERS, declarator), key=lambda name: name.start_byte))


def _excused(
    allow: AllowlistUse, settings: CriticalSettings, source: SourceFile, rule: str, line: int
) -> bool:
    lists = settings.allowlists
    if rule == GlobalMutationRule.name:
        return any(
            allow.excuses(lists.globals, f"{source.file.name}:{_declared_name(node)}")
            for node in captured(GLOBALS, source.root)
            if start_line(node) == line
        )
    if rule == MissingAssertionsRule.name:
        # the innermost enclosing function comes last
        enclosing = [
            name
            for function, name in named(FUNCTIONS, source.root)
            if start_line(function) <= line <= end_line(function)
        ]
        innermost = next(reversed(enclosing), None)
        return innermost is not None and allow.excuses(lists.assertion_exempt, innermost)
    return False


def check_safelint(
    files: tuple[SourceFile, ...],
    settings: CriticalSettings,
    rules: FixedRules,
    allow: AllowlistUse,
) -> Iterator[Finding]:
    engine = SafetyEngine(_safelint_config(settings, rules))
    for source in files:
        result = engine.check_file(str(source.file))
        # suppressed findings still count: no inline suppressions
        violations = list(result.violations)
        violations.extend(result.suppressed)
        for violation in violations:
            if not _excused(allow, settings, source, violation.rule, violation.lineno):
                yield Finding(
                    Check.SAFELINT,
                    f"{source.path}:{violation.lineno}: {violation.rule}: {violation.message}",
                )
