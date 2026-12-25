import copy
from collections.abc import Iterator, Mapping, Sequence
from typing import Final

from safelint import DEFAULTS, SafetyEngine, Violation

from markcom.critical.findings import Check, Finding
from markcom.critical.language import Project
from markcom.critical.syntax import SourceFile, functions, node_at, node_text, start_line

# on in SafeLint's defaults; markcom's loop_bounds is stricter
SAFELINT_OFF: Final = ("unbounded_loops",)

# off in SafeLint's defaults; each runs only on the languages it knows
SAFELINT_ON: Final = (
    # rule 3: no heap after start-up
    "dynamic_allocation",
    "raw_new_delete",
    # rule 5: assertions
    "missing_assertions",
    # rule 6: smallest scope
    "interior_mutable_static",
    "needless_mut",
    # rule 7: check return values and parameters
    "empty_error_check",
    "null_dereference",
    "result_unwrap_outside_tests",
    "return_value_ignored",
    "silent_result_discard",
    "truncating_as_cast",
    "unchecked_arithmetic_on_input",
    # rule 8: simple preprocessor, no code made at run time
    "complex_macro",
    "conditional_compilation",
    "dynamic_code_execution",
    # rule 9: restricted pointers
    "dangerous_casts",
    "dangerous_mem_ops",
    "restricted_pointers",
    "undocumented_unsafe",
    # rule 10: every analyser's warnings stay on
    "blanket_suppression",
)
MISSING_ASSERTIONS: Final = "missing_assertions"
GLOBAL_MUTATION: Final = "global_mutation"
MAX_FUNCTION_LINES: Final = 60
MIN_ASSERTIONS: Final = 2
# SafeLint keeps Python's list under the bare key
PYTHON: Final = "python"


class SourceNotCheckedError(RuntimeError): ...


def _safelint_config(assertions: Mapping[str, frozenset[str]]) -> dict[str, object]:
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
    safelint_rules["function_length"]["max_lines"] = MAX_FUNCTION_LINES
    safelint_rules[MISSING_ASSERTIONS].update(
        min_assertions=MIN_ASSERTIONS, test_functions_only=False
    )
    for language, names in assertions.items():
        key = "assertion_calls" if language == PYTHON else f"assertion_calls_{language}"
        safelint_rules[MISSING_ASSERTIONS][key] = sorted(names)
    return config


def _excused(project: Project, source: SourceFile, found: Violation) -> bool:
    lists = project.settings.allowlists
    if found.rule == GLOBAL_MUTATION:
        # SafeLint's columns span the global's name
        name = node_text(node_at(source.root, found.lineno, found.column_start, found.column_end))
        return project.allow.excuses(lists.globals, f"{source.file.name}:{name}")
    if found.rule == MISSING_ASSERTIONS:
        return any(
            project.allow.excuses(lists.assertion_exempt, name)
            for function, name in functions(source.root)
            if start_line(function) == found.lineno
        )
    return False


def check_safelint(
    files: Sequence[SourceFile], project: Project, assertions: Mapping[str, frozenset[str]]
) -> Iterator[Finding]:
    engine = SafetyEngine(_safelint_config(assertions))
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
