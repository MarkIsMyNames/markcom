import pytest

from markcom.critical import check_files
from markcom.critical.c.rules import load_c_rules
from markcom.critical.c.source_checks import CSourceChecker
from markcom.critical.findings import Check
from markcom.critical.language import LanguageExtras
from markcom.critical.samples_test import ASSERTION_DEFINE, SETTINGS, make_project, make_settings

ALLOWLISTED = (
    "void task_run(void) { CHECK(1); CHECK(1); for (;;) {} }\n"
    "void on_event(void) { CHECK(1); CHECK(1); }\n"
    "void register_all(void) { CHECK(1); CHECK(1); register_cb(on_event); }\n"
    "void check_failed(void) {}\n"
)


class HouseStyle(LanguageExtras):
    """The C extras without cppcheck, which static_analysis_test covers."""

    language = "c"
    assertion_names = frozenset(load_c_rules().assertion_names)

    def check(self, files, project):
        return CSourceChecker(project, load_c_rules()).check(files)


def safelint_rules(result):
    return {finding.split(": ")[1] for finding in result["safelint"]}


def findings(tmp_path, source, name="planted.c", settings=None):
    path = tmp_path / name
    path.write_text(source, encoding="utf-8")
    keep = tmp_path / "kept.c"
    keep.write_text(ALLOWLISTED + "static int kept;\n", encoding="utf-8")
    project = make_project(tmp_path, settings or make_settings())
    result = {check: [] for check in Check}
    for finding in check_files([path, keep], project, [HouseStyle()]):
        result[finding.check].append(finding.text)
    result[Check.STALE_ALLOWLIST] = project.allow.stale()
    return result


@pytest.mark.parametrize(
    "source",
    [
        "void f(int n) { for (int i = 0; i < n; i++) {} }",
        "void f(int n) { while (n > 0) { n--; } }",
        "void f(int n) { do { n--; } while (n > 0); }",
        "void helper_run(void) { for (;;) {} }",
    ],
)
def test_loop_bounds_detects_planted(tmp_path, source):
    assert findings(tmp_path, source)["loop_bounds"] != []


@pytest.mark.parametrize(
    "source",
    [
        "void f(void) { for (int i = 0; i < LIMIT; i++) {} }",
        "void f(int n) { for (int i = 0; i < n && i < 8U; i++) {} }",
        "void f(void) { for (int i = 0; i <= (int)LIMIT; i++) {} }",
    ],
)
def test_loop_bounds_passes_bounded_loops(tmp_path, source):
    assert findings(tmp_path, source)["loop_bounds"] == []


@pytest.mark.parametrize(
    "source",
    [
        "void t(void) { xTaskCreate(0, 0, 0, 0, 0, 0); }",
        "void q_init(void) { xQueueCreate(1, 1); }",
    ],
)
def test_dynamic_calls_detects_planted(tmp_path, source):
    assert findings(tmp_path, source)["dynamic_calls"] != []


def test_dynamic_calls_uses_the_setting(tmp_path):
    source = "void f(void) { pool_take(); }"
    settings = make_settings(dynamic_calls=["pool_take"])
    assert findings(tmp_path, source, settings=settings)["dynamic_calls"] != []


def test_heap_calls_are_findings_without_a_setting(tmp_path):
    source = "void f(void) { malloc(4U); }"
    assert "dynamic_allocation" in safelint_rules(findings(tmp_path, source))


def test_assertions_counts_only_check_without_project_names(tmp_path):
    source = "int f(int x) { configASSERT(x); CHECK(x < 9); return x; }"
    settings = make_settings(assertion_names=[])
    assert "missing_assertions" in safelint_rules(findings(tmp_path, source, settings=settings))


def test_assertions_detects_planted(tmp_path):
    source = "int f(int x) { CHECK(x > 0); return x; }"
    assert "missing_assertions" in safelint_rules(findings(tmp_path, source))


@pytest.mark.parametrize(
    "source",
    [
        "int f(int x) { CHECK(x > 0); if (x) { CHECK(x < 9); } return x; }",
        "int f(int x) { configASSERT(x); CHECK(x < 9); return x; }",
    ],
)
def test_assertions_passes_asserted_functions(tmp_path, source):
    assert "missing_assertions" not in safelint_rules(findings(tmp_path, source))


@pytest.mark.parametrize(
    "source",
    [
        "int counter;",
        "struct s { int a; } shared;",
        "static int only_f; void f(void) { only_f++; }",
        "static int buffer[4];",
        "static const char *name;",
    ],
)
def test_globals_detects_planted(tmp_path, source):
    assert "global_mutation" in safelint_rules(findings(tmp_path, source))


def test_globals_allows_constants_and_declarations(tmp_path):
    source = (
        "static const int k = 1; enum { E = 2 }; typedef int t; extern int e;"
        " int p(void); struct s { int a; }; static const char *const n = 0;"
    )
    assert "global_mutation" not in safelint_rules(findings(tmp_path, source))


@pytest.mark.parametrize(
    "source",
    [
        "#define JOIN(a, b) a##b\n",
        "#define LOG(...) printf(__VA_ARGS__)\n",
        "#define SQUARE(x) ((x) * (x))\n",
        "#if DEBUG\n#endif\n",
        "#ifdef DEBUG\n#endif\n",
        "#ifndef PLANTED_H\n#define OTHER_H\n#endif\n",
        "#pragma once\n",
        "#undef LIMIT\n",
        ASSERTION_DEFINE + "\n",
    ],
)
def test_preprocessor_detects_planted(tmp_path, source):
    assert findings(tmp_path, source)["preprocessor"] != []


@pytest.mark.parametrize(
    ("source", "name"),
    [
        ('#ifndef PLANTED_H\n#define PLANTED_H\n#include "x.h"\n#define LIMIT 10\n#endif\n', "p.h"),
        ("#define NEGATIVE (-1)\n#define RATE 0.5f\n", "planted.c"),
        (ASSERTION_DEFINE + "\n", "safe_assert.h"),
    ],
)
def test_preprocessor_allows_guard_constants_and_assertion(tmp_path, source, name):
    assert findings(tmp_path, source, name=name)["preprocessor"] == []


@pytest.mark.parametrize(
    "source",
    [
        "void f(void *p) { (void)(char **)p; }",
        "void f(void *p) { (void)(void (*)(void))p; }",
        "void g(void) {} void f(void) { register_cb(g); }",
        "void g(void) {} void f(void) { cb = &g; }",
    ],
)
def test_pointers_detects_planted(tmp_path, source):
    assert findings(tmp_path, source)["pointers"] != []


@pytest.mark.parametrize(
    "source",
    [
        "void f(int **p) { (void)p; }",
        "void f(char * const * p) { (void)p; }",
        "void (*hook)(void);",
        "typedef void (*hook_t)(void);",
    ],
)
def test_restricted_pointers_detects_planted(tmp_path, source):
    assert "restricted_pointers" in safelint_rules(findings(tmp_path, source))


@pytest.mark.parametrize(
    "source",
    [
        "void f(void) { register_cb(on_event); }",
        "int g(int x) { return x; } int f(int x) { return g(x); }",
        "void f(const char *p) { (void)p; }",
    ],
)
def test_pointers_passes_calls_and_callbacks(tmp_path, source):
    assert findings(tmp_path, source)["pointers"] == []


def test_parse_reports_unknown_attribute_macros(tmp_path):
    source = "IRAM_ATTR void isr(void) { }"
    assert "parse" in safelint_rules(findings(tmp_path, source))


@pytest.mark.parametrize("allowlist", ["super_loops", "callbacks", "assertion_exempt", "globals"])
def test_stale_allowlist_entries_are_findings(tmp_path, allowlist):
    lists = {**SETTINGS["allowlists"], allowlist: [*SETTINGS["allowlists"][allowlist], "x.c:gone"]}
    result = findings(tmp_path, "", settings=make_settings(allowlists=lists))
    assert result["stale_allowlist"] != []


def test_clean_code_has_no_findings(tmp_path):
    source = "static int twice(int x) { CHECK(x > 0); CHECK(x < LIMIT); return x * 2; }"
    assert all(found == [] for found in findings(tmp_path, source).values())


def test_function_length_detects_planted(tmp_path):
    source = "int f(int x) {\n" + "  x++;\n" * 60 + "  return x;\n}\n"
    assert "function_length" in safelint_rules(findings(tmp_path, source))


def test_function_length_passes_short_functions(tmp_path):
    result = findings(tmp_path, "int f(int x) {\n  return x;\n}\n")
    assert "function_length" not in safelint_rules(result)


@pytest.mark.parametrize(
    "call",
    [
        "strcmp(a, b)",
        "strcpy(a, b)",
        "strcat(a, b)",
        "strlen(a)",
        "sprintf(a, b)",
        "vsprintf(a, b, c)",
        "gets(a)",
        "atoi(a)",
        "atol(a)",
    ],
)
def test_banned_calls_detects_planted(tmp_path, call):
    source = f"void f(char *a, char *b, int c) {{ (void){call}; }}"
    assert findings(tmp_path, source)["banned_calls"] != []


def test_banned_calls_passes_bounded_calls(tmp_path):
    source = "void f(char *a, char *b) { (void)strncmp(a, b, 4U); }"
    assert findings(tmp_path, source)["banned_calls"] == []


@pytest.mark.parametrize(
    ("source", "rule"),
    [
        ("void f(void) { goto out; out: return; }", "nonlocal_jumps"),
        ("void f(void) { f(); }", "no_recursion"),
    ],
)
def test_safelint_reports_power_of_ten_rules(tmp_path, source, rule):
    assert rule in safelint_rules(findings(tmp_path, source))


def test_allowlists_filter_safelint_findings(tmp_path):
    result = findings(tmp_path, "")
    assert not any(finding.startswith("kept.c:") for finding in result["safelint"])


def test_inline_suppressions_still_count(tmp_path):
    source = "int counter; // nosafe: SAFE302\n"
    assert "global_mutation" in safelint_rules(findings(tmp_path, source))


@pytest.mark.parametrize(
    "source",
    [
        "int f(int x, int y) { CHECK(x > 0); CHECK(x < 9); return x + y; }",
        "int f(const char *p) { CHECK(1); CHECK(1); return *p; }",
        "int f(int buf[]) { CHECK(1); CHECK(1); return buf[0]; }",
        "int *f(int *p) { CHECK(1); CHECK(1); return p; }",
        "int f(int self) { CHECK(1); CHECK(1); return self; }",
        "int f(int _x) { CHECK(1); CHECK(1); return _x; }",
    ],
)
def test_parameter_checks_detects_planted(tmp_path, source):
    assert findings(tmp_path, source)["parameter_checks"] != []


@pytest.mark.parametrize(
    "source",
    [
        "int f(int x, int y) { CHECK(x > 0); CHECK(y < 9); return x + y; }",
        "int f(const char *p) { CHECK(p != 0); configASSERT(*p); return *p; }",
        "int f(void) { CHECK(1); CHECK(1); return 0; }",
        "int f(int *p) { CHECK(1); CHECK(1); if (p != 0) { *p = 1; } return 0; }",
        "int f(int unused) { CHECK(1); CHECK(1); (void)unused; return 0; }",
    ],
)
def test_parameter_checks_passes_checked_parameters(tmp_path, source):
    assert findings(tmp_path, source)["parameter_checks"] == []


def test_parameter_checks_skips_assertion_exempt(tmp_path):
    source = "void check_failed(int line) { }"
    assert findings(tmp_path, source, name="kept2.c")["parameter_checks"] == []
