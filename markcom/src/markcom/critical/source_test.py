import pytest

from markcom.critical.samples_test import SETTINGS, make_settings
from markcom.critical.settings import FixedRules, load_fixed_rules
from markcom.critical.source import check_sources

ALLOWLISTED = (
    "void task_run(void) { CHECK(1); CHECK(1); for (;;) {} }\n"
    "void on_event(void) { CHECK(1); CHECK(1); }\n"
    "void check_failed(void) {}\n"
)


def findings(tmp_path, source, name="planted.c", settings=None, rules=None):
    path = tmp_path / name
    path.write_text(source, encoding="utf-8")
    keep = tmp_path / "kept.c"
    keep.write_text(ALLOWLISTED + "static int kept;\n", encoding="utf-8")
    return check_sources(
        [path, keep], tmp_path, settings or make_settings(), rules or load_fixed_rules()
    )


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
    nasa = make_settings(dynamic_calls=["pool_take"])
    assert findings(tmp_path, source, settings=nasa)["dynamic_calls"] != []


def test_assertions_detects_planted(tmp_path):
    source = "int f(int x) { CHECK(x > 0); return x; }"
    assert findings(tmp_path, source)["assertions"] != []


@pytest.mark.parametrize(
    ("source", "changes"),
    [
        ("int f(int x) { CHECK(x > 0); if (x) { CHECK(x < 9); } return x; }", {}),
        (
            "int f(int x) { MY_ASSERT(x); MY_ASSERT(x); return x; }",
            {"assertion_names": ["CHECK", "MY_ASSERT"]},
        ),
    ],
)
def test_assertions_passes_asserted_and_configured(tmp_path, source, changes):
    assert findings(tmp_path, source, settings=make_settings(**changes))["assertions"] == []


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
    assert findings(tmp_path, source)["globals"] != []


def test_globals_allows_constants_and_declarations(tmp_path):
    source = (
        "static const int k = 1; enum { E = 2 }; typedef int t; extern int e;"
        " int p(void); struct s { int a; }; static const char *const n = 0;"
    )
    assert findings(tmp_path, source)["globals"] == []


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
        SETTINGS["assertion_define"] + "\n",
    ],
)
def test_preprocessor_detects_planted(tmp_path, source):
    assert findings(tmp_path, source)["preprocessor"] != []


@pytest.mark.parametrize(
    ("source", "name"),
    [
        ('#ifndef PLANTED_H\n#define PLANTED_H\n#include "x.h"\n#define LIMIT 10\n#endif\n', "p.h"),
        ("#define NEGATIVE (-1)\n#define RATE 0.5f\n", "planted.c"),
        (SETTINGS["assertion_define"] + "\n", "check.h"),
    ],
)
def test_preprocessor_allows_guard_constants_and_assertion(tmp_path, source, name):
    assert findings(tmp_path, source, name=name)["preprocessor"] == []


@pytest.mark.parametrize(
    "source",
    [
        "void f(int **p) { (void)p; }",
        "void f(char * const * p) { (void)p; }",
        "void f(void *p) { (void)(char **)p; }",
        "void (*hook)(void);",
        "typedef void (*hook_t)(void);",
        "void g(void) {} void f(void) { register_cb(g); }",
        "void g(void) {} void f(void) { cb = &g; }",
    ],
)
def test_pointers_detects_planted(tmp_path, source):
    assert findings(tmp_path, source)["pointers"] != []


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
    assert findings(tmp_path, source)["parse"] != []


@pytest.mark.parametrize("allowlist", ["super_loops", "callbacks", "assertion_exempt", "globals"])
def test_stale_allowlist_entries_are_findings(tmp_path, allowlist):
    lists = {**SETTINGS["allowlists"], allowlist: [*SETTINGS["allowlists"][allowlist], "x.c:gone"]}
    result = findings(tmp_path, "", settings=make_settings(allowlists=lists))
    assert result["stale_allowlist"] != []


def test_clean_code_has_no_findings(tmp_path):
    source = "static int twice(int x) { CHECK(x > 0); CHECK(x < LIMIT); return x * 2; }"
    assert all(found == [] for found in findings(tmp_path, source).values())


def test_fixed_rules_are_power_of_ten():
    rules = load_fixed_rules()
    assert (rules.max_function_lines, rules.min_assertions) == (60, 2)


def test_function_length_detects_planted(tmp_path):
    source = "int f(int x) {\n" + "  x++;\n" * 60 + "  return x;\n}\n"
    assert findings(tmp_path, source)["function_length"] != []


def test_function_length_passes_short_functions(tmp_path):
    assert findings(tmp_path, "int f(int x) {\n  return x;\n}\n")["function_length"] == []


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


def test_min_assertions_comes_from_the_rules(tmp_path):
    rules = FixedRules(max_function_lines=60, min_assertions=1, banned_calls=[])
    source = "int f(int x) { CHECK(x > 0); return x; }"
    assert findings(tmp_path, source, rules=rules)["assertions"] == []
