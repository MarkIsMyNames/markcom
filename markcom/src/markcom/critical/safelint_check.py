import copy
from collections.abc import Iterator, Sequence
from typing import Final

from safelint import DEFAULTS, SafetyEngine, Violation
from safelint.rules.blanket_suppression import BlanketSuppressionRule
from safelint.rules.c_rules import (
    ComplexMacroRule,
    ConditionalCompilationRule,
    DynamicAllocationRule,
    RestrictedPointersRule,
)
from safelint.rules.cpp_rules import DangerousCastsRule, RawNewDeleteRule
from safelint.rules.dataflow import NullDereferenceRule, ReturnValueIgnoredRule
from safelint.rules.documentation import MissingAssertionsRule
from safelint.rules.dynamic_code_execution import DynamicCodeExecutionRule
from safelint.rules.function_length import FunctionLengthRule
from safelint.rules.go_rules import EmptyErrorCheckRule
from safelint.rules.loop_safety import UnboundedLoopRule
from safelint.rules.rust_rules import (
    DangerousMemOpsRule,
    InteriorMutableStaticRule,
    NeedlessMutRule,
    ResultUnwrapOutsideTestsRule,
    SilentResultDiscardRule,
    TruncatingAsCastRule,
    UncheckedArithmeticOnInputRule,
    UndocumentedUnsafeRule,
)
from safelint.rules.state_purity import GlobalMutationRule

from markcom.critical.findings import Check, Finding
from markcom.critical.language import Project
from markcom.critical.settings import PowerOfTenLimits
from markcom.critical.syntax import SourceFile, functions, node_at, node_text, start_line

# on in SafeLint's defaults; markcom's loop_bounds is stricter
SAFELINT_OFF: Final = (UnboundedLoopRule.name,)

# off in SafeLint's defaults; each runs only on the languages it knows
SAFELINT_ON: Final = (
    # rule 3: no heap after start-up
    DynamicAllocationRule.name,
    RawNewDeleteRule.name,
    # rule 5: assertions
    MissingAssertionsRule.name,
    # rule 6: smallest scope
    InteriorMutableStaticRule.name,
    NeedlessMutRule.name,
    # rule 7: check return values and parameters
    EmptyErrorCheckRule.name,
    NullDereferenceRule.name,
    ResultUnwrapOutsideTestsRule.name,
    ReturnValueIgnoredRule.name,
    SilentResultDiscardRule.name,
    TruncatingAsCastRule.name,
    UncheckedArithmeticOnInputRule.name,
    # rule 8: simple preprocessor, no code made at run time
    ComplexMacroRule.name,
    ConditionalCompilationRule.name,
    DynamicCodeExecutionRule.name,
    # rule 9: restricted pointers
    DangerousCastsRule.name,
    DangerousMemOpsRule.name,
    RestrictedPointersRule.name,
    UndocumentedUnsafeRule.name,
    # rule 10: every analyser's warnings stay on
    BlanketSuppressionRule.name,
)
PYTHON: Final = "python"


class SourceNotCheckedError(RuntimeError): ...


def _safelint_config(
    language: str, limits: PowerOfTenLimits, assertions: frozenset[str]
) -> dict[str, object]:
    config = copy.deepcopy(DEFAULTS)
    # critical.json alone picks the files
    config["exclude_paths"] = []
    safelint_rules = config["rules"]
    for rule in safelint_rules.values():
        if "skip_test_code" in rule:
            rule["skip_test_code"] = False
        if "test_dirs" in rule:
            rule["test_dirs"] = []
    for name in SAFELINT_OFF:
        safelint_rules[name]["enabled"] = False
    for name in SAFELINT_ON:
        safelint_rules[name]["enabled"] = True
    safelint_rules[FunctionLengthRule.name]["max_lines"] = limits.max_function_lines
    # SafeLint keeps Python's list under the bare key
    suffix = "" if language == PYTHON else f"_{language}"
    safelint_rules[MissingAssertionsRule.name].update(
        {
            "min_assertions": limits.min_assertions,
            "test_functions_only": False,
            f"assertion_calls{suffix}": sorted(assertions),
        }
    )
    return config


def _excused(project: Project, source: SourceFile, found: Violation) -> bool:
    lists = project.settings.allowlists
    if found.rule == GlobalMutationRule.name:
        # SafeLint's columns span the global's name
        name = node_text(node_at(source.root, found.lineno, found.column_start, found.column_end))
        return project.allow.excuses(lists.globals, f"{source.file.name}:{name}")
    if found.rule == MissingAssertionsRule.name:
        return any(
            project.allow.excuses(lists.assertion_exempt, name)
            for function, name in functions(source.root)
            if start_line(function) == found.lineno
        )
    return False


def check_safelint(
    language: str,
    files: Sequence[SourceFile],
    project: Project,
    limits: PowerOfTenLimits,
    assertions: frozenset[str],
) -> Iterator[Finding]:
    engine = SafetyEngine(_safelint_config(language, limits, assertions))
    for source in files:
        result = engine.check_file(str(source.file))
        # suppressed findings still count: no inline suppressions
        violations = (*result.violations, *result.suppressed)
        if result.analysis_skipped and not violations:
            skipped: str = f"SafeLint could not check {source.path}"
            raise SourceNotCheckedError(skipped)
        for violation in violations:
            if _excused(project, source, violation):
                continue
            if project.deviations.excuses(source.path, violation.rule):
                continue
            text = f"{violation.rule}: {violation.message}"
            yield source.finding(Check.SAFELINT, violation.lineno, text)
