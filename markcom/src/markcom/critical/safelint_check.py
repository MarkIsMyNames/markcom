import copy
from collections.abc import Iterator, Mapping, Sequence
from itertools import chain
from typing import Final

from safelint import DEFAULTS, SafetyEngine, Violation

from markcom.critical.findings import Check, Finding
from markcom.critical.language import Project
from markcom.critical.settings import CONFIG
from markcom.critical.syntax import SourceFile, functions, node_at, node_text, start_line

MISSING_ASSERTIONS: Final = "missing_assertions"
GLOBAL_MUTATION: Final = "global_mutation"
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
    for name in CONFIG.safelint.off:
        safelint_rules[name]["enabled"] = False
    for name in chain.from_iterable(CONFIG.safelint.on.values()):
        safelint_rules[name]["enabled"] = True
    safelint_rules["function_length"]["max_lines"] = CONFIG.max_function_lines
    safelint_rules[MISSING_ASSERTIONS].update(
        min_assertions=CONFIG.min_assertions, test_functions_only=False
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
