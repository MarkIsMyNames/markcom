import copy
from collections.abc import Iterator
from typing import Final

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

from markcom.critical.findings import Check, Excuse, Finding, SourceFile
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

# markcom's own checks are stricter where these overlap them
SAFELINT_OFF: Final = (
    UnboundedLoopRule.name,
    ComplexMacroRule.name,
    ConditionalCompilationRule.name,
)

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


def _excuse(settings: CriticalSettings, source: SourceFile, rule: str, line: int) -> Excuse | None:
    allow = settings.allowlists
    if rule == GlobalMutationRule.name:
        # a declarator's first identifier is the name it declares
        names = (
            node_text(min(captured(IDENTIFIERS, node), key=lambda name: name.start_byte))
            for node in captured(GLOBALS, source.root)
            if start_line(node) == line
        )
        name = next(names, None)
        return None if name is None else Excuse(allow.globals, f"{source.file.name}:{name}")
    if rule == MissingAssertionsRule.name:
        # the innermost enclosing function comes last
        enclosing = [
            name
            for function, name in named(FUNCTIONS, source.root)
            if start_line(function) <= line <= end_line(function)
        ]
        function_name = next(reversed(enclosing), None)
        return None if function_name is None else Excuse(allow.assertion_exempt, function_name)
    return None


def check_safelint(
    files: tuple[SourceFile, ...], settings: CriticalSettings, rules: FixedRules
) -> Iterator[Finding]:
    engine = SafetyEngine(_safelint_config(settings, rules))
    for source in files:
        result = engine.check_file(str(source.file))
        # suppressed findings still count: no inline suppressions
        violations = list(result.violations)
        violations.extend(result.suppressed)
        for violation in violations:
            yield Finding(
                Check.SAFELINT,
                f"{source.path}:{violation.lineno}: {violation.rule}: {violation.message}",
                _excuse(settings, source, violation.rule, violation.lineno),
            )
