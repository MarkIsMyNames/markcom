import json

import pytest

from markcom.config import ConfigError, load_config
from markcom.nasa.scan import Scanner
from markcom.nasa.settings import NasaSettings

SETTINGS = {
    "assertion_names": ["CHECK", "configASSERT"],
    "assertion_define": "#define CHECK(cond) ((cond) ? (void)0 : check_failed(__FILE__, __LINE__))",
    "assertion_header": "check.h",
    "banned_calls": [
        "strcmp",
        "strcpy",
        "strcat",
        "strlen",
        "sprintf",
        "vsprintf",
        "gets",
        "atoi",
        "atol",
    ],
    "heap_calls": ["malloc", "calloc", "realloc", "free"],
    "dynamic_calls": ["xTaskCreate", "xQueueCreate"],
    "init_suffix": "_init",
    "max_function_lines": 60,
    "min_assertions": 2,
    "allowlists": {
        "super_loops": ["task_run"],
        "callbacks": ["on_event"],
        "assertion_exempt": ["check_failed"],
        "globals": ["kept.c:kept"],
    },
}


def settings(**changes):
    return NasaSettings.model_validate({**SETTINGS, **changes})


def planted(tmp_path, source, name="planted.c", nasa=None):
    path = tmp_path / name
    path.write_text(source, encoding="utf-8")
    return Scanner.scan([path], nasa or settings())


def test_settings_load_from_json(tmp_path):
    path = tmp_path / "nasa.json"
    path.write_text(json.dumps(SETTINGS), encoding="utf-8")
    assert load_config(path, NasaSettings).min_assertions == 2


@pytest.mark.parametrize(
    "content",
    [
        {k: v for k, v in SETTINGS.items() if k != "init_suffix"},
        {**SETTINGS, "surprise": 1},
        {**SETTINGS, "allowlists": {**SETTINGS["allowlists"], "extra": []}},
    ],
)
def test_bad_settings_raise_config_error(tmp_path, content):
    path = tmp_path / "nasa.json"
    path.write_text(json.dumps(content), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(path, NasaSettings)


@pytest.mark.parametrize(
    "source",
    [
        "void f(void) { goto out; out: return; }",
        "void f(void) { jmp_buf b; setjmp(b); }",
        "void f(void) { longjmp(b, 1); }",
        "void f(void) { f(); }",
        "void g(void); void f(void) { g(); } void g(void) { f(); }",
    ],
)
def test_rule_1_detects_planted(tmp_path, source):
    assert planted(tmp_path, source).rule_1_jumps_and_recursion() != []


def test_rule_1_passes_straight_code(tmp_path):
    source = "static int g(int x) { return x; } int f(int x) { return g(x); }"
    assert planted(tmp_path, source).rule_1_jumps_and_recursion() == []


@pytest.mark.parametrize(
    "source",
    [
        "void f(int n) { for (int i = 0; i < n; i++) {} }",
        "void f(int n) { while (n > 0) { n--; } }",
        "void f(int n) { do { n--; } while (n > 0); }",
        "void helper_run(void) { for (;;) {} }",
    ],
)
def test_rule_2_detects_planted(tmp_path, source):
    assert planted(tmp_path, source).rule_2_loop_bounds() != []


@pytest.mark.parametrize(
    "source",
    [
        "void f(void) { for (int i = 0; i < LIMIT; i++) {} }",
        "void f(int n) { for (int i = 0; i < n && i < 8U; i++) {} }",
        "void task_run(void) { for (;;) {} }",
    ],
)
def test_rule_2_passes_bounded_and_allowlisted_loops(tmp_path, source):
    assert planted(tmp_path, source).rule_2_loop_bounds() == []


@pytest.mark.parametrize(
    "source",
    [
        "void f(void) { int *p = malloc(4); free(p); }",
        "static void g(void) { free(0); } void f_init(void) { g(); } void h(void) { g(); }",
        "void t_init(void) { xTaskCreate(0, 0, 0, 0, 0, 0); }",
        "void q_init(void) { xQueueCreate(1, 1); }",
    ],
)
def test_rule_3_detects_planted(tmp_path, source):
    assert planted(tmp_path, source).rule_3_allocation() != []


def test_rule_3_allows_allocation_in_init(tmp_path):
    source = "static void g(void) { free(0); } void f_init(void) { g(); }"
    assert planted(tmp_path, source).rule_3_allocation() == []


def test_rule_3_uses_the_configured_heap_calls(tmp_path):
    source = "void f(void) { pool_take(); }"
    assert planted(tmp_path, source, nasa=settings(heap_calls=["pool_take"])).rule_3_allocation()


def test_rule_4_detects_planted(tmp_path):
    source = "int f(int x) {\n" + "  x++;\n" * 60 + "  return x;\n}\n"
    assert planted(tmp_path, source).rule_4_function_length() != []


def test_rule_4_passes_short_functions(tmp_path):
    assert planted(tmp_path, "int f(int x) {\n  return x;\n}\n").rule_4_function_length() == []


def test_rule_5_detects_planted(tmp_path):
    source = "int f(int x) { CHECK(x > 0); return x; }"
    assert planted(tmp_path, source).rule_5_assertions() != []


@pytest.mark.parametrize(
    ("source", "nasa"),
    [
        ("int f(int x) { CHECK(x > 0); CHECK(x < 9); return x; }", None),
        ("void check_failed(void) { }", None),
        (
            "int f(int x) { MY_ASSERT(x); MY_ASSERT(x); return x; }",
            {"assertion_names": ["MY_ASSERT"]},
        ),
    ],
)
def test_rule_5_passes_asserted_exempt_and_configured(tmp_path, source, nasa):
    scanner = planted(tmp_path, source, nasa=settings(**nasa) if nasa else None)
    assert scanner.rule_5_assertions() == []


@pytest.mark.parametrize(
    "source",
    [
        "int counter;",
        "struct s { int a; } shared;",
        "static int only_f; void f(void) { only_f++; }",
        "static int shared; void f(void) { shared++; } void g(void) { shared--; }",
    ],
)
def test_rule_6_detects_planted(tmp_path, source):
    assert planted(tmp_path, source).rule_6_globals() != []


def test_rule_6_allows_constants(tmp_path):
    source = "static const int k = 1; enum { E = 2 }; typedef int t; extern int e; int p(void);"
    assert planted(tmp_path, source).rule_6_globals() == []


def test_rule_6_allows_allowlisted_file_globals(tmp_path):
    assert planted(tmp_path, "static int kept;", name="kept.c").rule_6_globals() == []


@pytest.mark.parametrize(
    "source",
    [
        "#define JOIN(a, b) a##b\n",
        "#define LOG(...) printf(__VA_ARGS__)\n",
        "#define SQUARE(x) ((x) * (x))\n",
        "#if DEBUG\n#endif\n",
        "#ifdef DEBUG\n#endif\n",
        "#ifndef PLANTED_H\n#define OTHER_H\n#endif\n",
        "#define CHECK(cond) ((cond) ? (void)0 : check_failed(__FILE__, __LINE__))\n",
    ],
)
def test_rule_8_detects_planted(tmp_path, source):
    assert planted(tmp_path, source).rule_8_preprocessor() != []


def test_rule_8_allows_guard_constant_and_include(tmp_path):
    source = '#ifndef PLANTED_H\n#define PLANTED_H\n#include "x.h"\n#define LIMIT 10\n#endif\n'
    assert planted(tmp_path, source).rule_8_preprocessor() == []


def test_rule_8_allows_the_assertion_define_in_its_header(tmp_path):
    source = SETTINGS["assertion_define"] + "\n"
    assert planted(tmp_path, source, name="check.h").rule_8_preprocessor() == []


@pytest.mark.parametrize(
    "source",
    [
        "void f(int **p) { (void)p; }",
        "void f(char * const * p) { (void)p; }",
        "void (*hook)(void);",
        "void g(void) {} void f(void) { register_cb(g); }",
        "void g(void) {} void f(void) { cb = &g; }",
    ],
)
def test_rule_9_detects_planted(tmp_path, source):
    assert planted(tmp_path, source).rule_9_pointers() != []


def test_rule_9_allows_allowlisted_callbacks(tmp_path):
    source = "void on_event(void) {} void f(void) { register_cb(on_event); }"
    assert planted(tmp_path, source).rule_9_pointers() == []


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
    assert planted(tmp_path, source).banned_calls() != []


def test_banned_calls_passes_bounded_calls(tmp_path):
    source = "void f(char *a, char *b) { (void)strncmp(a, b, 4U); }"
    assert planted(tmp_path, source).banned_calls() == []
