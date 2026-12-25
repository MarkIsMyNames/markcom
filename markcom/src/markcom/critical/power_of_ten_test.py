import pytest

from markcom.critical import check_files
from markcom.critical.findings import Check
from markcom.critical.samples_test import make_project, make_settings

ALLOWLISTS = {"super_loops": ["serve"], "callbacks": [], "assertion_exempt": [], "globals": []}

CLEAN = {
    "clean.rs": """\
const LIMIT: u32 = 4;

fn total(count: u32, scale: u32) -> u32 {
    assert!(count < LIMIT);
    assert!(scale > 0);
    let mut result: u32 = 0;
    for step in 0..LIMIT {
        result = result.saturating_add(step);
    }
    result
}
""",
    "clean.cpp": """\
constexpr int LIMIT = 4;

int total(int count, int scale) {
  assert(count < LIMIT);
  assert(scale > 0);
  int result = 0;
  for (int i = 0; i < LIMIT; ++i) {
    result += i * scale;
  }
  return result;
}
""",
}


def findings(tmp_path, name, source, **changes):
    path = tmp_path / name
    path.write_text(source, encoding="utf-8")
    settings = {"assertion_names": ["check"], "allowlists": ALLOWLISTS, **changes}
    project = make_project(tmp_path, make_settings(**settings))
    result = {check: [] for check in Check}
    for finding in check_files([path], project, []):
        result[finding.check].append(finding.text)
    return result


def safelint_rules(result):
    return {finding.split(": ")[1] for finding in result["safelint"]}


@pytest.mark.parametrize("name", CLEAN)
def test_clean_code_has_no_findings(tmp_path, name):
    result = findings(tmp_path, name, CLEAN[name])
    assert {check: found for check, found in result.items() if found} == {}


@pytest.mark.parametrize(
    ("name", "source"),
    [
        ("a.rs", "fn f(mut n: u32) { while n > 0 { n -= 1; } }"),
        ("a.rs", "fn f() { loop { break; } }"),
        ("a.rs", "fn f() { for i in 0.. { g(i); } }"),
        ("a.cpp", "void f(int n) { for (int i = 0; i < n; ++i) {} }"),
        ("a.cpp", "void f(int n) { do { --n; } while (n > 0); }"),
    ],
)
def test_loop_bounds_detects_planted(tmp_path, name, source):
    assert findings(tmp_path, name, source)["loop_bounds"] != []


@pytest.mark.parametrize(
    ("name", "source"),
    [
        ("a.rs", "fn f() { for x in items.iter() { g(x); } }"),
        ("a.cpp", "void f() { for (auto x : items) {} }"),
    ],
)
def test_loop_bounds_passes_loops_over_a_collection(tmp_path, name, source):
    assert findings(tmp_path, name, source)["loop_bounds"] == []


@pytest.mark.parametrize(
    ("name", "source"),
    [
        ("a.rs", "fn serve() { loop { step(); } }"),
        ("a.rs", "fn serve() { 'run: loop { step(); } }"),
        ("a.cpp", "void Server::serve() { for (;;) { step(); } }"),
    ],
)
def test_super_loops_may_be_endless(tmp_path, name, source):
    assert findings(tmp_path, name, source)["loop_bounds"] == []


@pytest.mark.parametrize(
    ("name", "source"),
    [
        ("a.rs", "fn serve() { while ready() { step(); } }"),
        ("a.cpp", "void serve() { for (int i = 0;; ++i) { step(); } }"),
    ],
)
def test_super_loops_excuse_only_endless_loops(tmp_path, name, source):
    assert findings(tmp_path, name, source)["loop_bounds"] != []


@pytest.mark.parametrize(
    ("name", "source"),
    [
        ("a.rs", "fn f(x: u32) -> u32 { x }"),
        ("a.cpp", "int f(const std::string &x) { return x.size(); }"),
        ("a.cpp", "int &A::f(int &x) { return x; }"),
        ("a.cpp", "void (*f(int x))(int y) { return g; }"),
        ("a.rs", "fn f((x, y): (u8, u8)) { if x > 0 { g(); } }"),
    ],
)
def test_parameter_checks_detects_planted(tmp_path, name, source):
    assert findings(tmp_path, name, source)["parameter_checks"] != []


@pytest.mark.parametrize(
    ("name", "source"),
    [
        ("a.rs", "impl A { fn f(&self, x: Option<u8>) { if let Some(y) = x { g(y); } } }"),
        ("a.rs", "fn f(x: Mode, _unused: u8) { match x { Mode::On => g(), Mode::Off => h() } }"),
        ("a.cpp", "void f(int x) { (void)x; }"),
        ("a.cpp", "void f(int, std::array<int, N>) {}"),
    ],
)
def test_parameter_checks_passes_checked_parameters(tmp_path, name, source):
    assert findings(tmp_path, name, source)["parameter_checks"] == []


@pytest.mark.parametrize(
    ("name", "source", "banned"),
    [
        ("a.rs", "fn f() { let v = Vec::new(); }", "Vec::new"),
        ("a.rs", "fn f() { let v = std::vec::Vec::new(); }", "Vec::new"),
        ("a.rs", "fn f() { let v = vec![0; 4]; }", "vec"),
        ("a.cpp", "void f() { auto p = std::make_unique<int>(4); }", "make_unique<int>"),
    ],
)
def test_dynamic_calls_detects_planted(tmp_path, name, source, banned):
    assert findings(tmp_path, name, source, dynamic_calls=[banned])["dynamic_calls"] != []


def test_dynamic_calls_matches_whole_names(tmp_path):
    source = "fn f() { let v = MyVec::new(); }"
    assert findings(tmp_path, "a.rs", source, dynamic_calls=["Vec::new"])["dynamic_calls"] == []


@pytest.mark.parametrize("name", CLEAN)
def test_every_language_counts_two_assertions_a_function(tmp_path, name):
    lines = CLEAN[name].splitlines(keepends=True)
    fewer = "".join(line for line in lines if "scale > 0" not in line)
    assert "missing_assertions" in safelint_rules(findings(tmp_path, name, fewer))


@pytest.mark.parametrize("name", CLEAN)
def test_every_language_caps_function_length(tmp_path, name):
    lines = CLEAN[name].splitlines(keepends=True)
    longer = "".join("\n" * 60 + line if "scale > 0" in line else line for line in lines)
    assert "function_length" in safelint_rules(findings(tmp_path, name, longer))


@pytest.mark.parametrize(
    ("name", "source", "rule"),
    [
        ("a.rs", "fn f() { f(); }", "no_recursion"),
        ("a.cpp", "void f() { f(); }", "no_recursion"),
        ("a.cpp", "void f() { int *p = new int(4); }", "raw_new_delete"),
        ("a.cpp", "void f() { auto p = reinterpret_cast<int *>(q); }", "dangerous_casts"),
        ("a.cpp", "#if DEBUG\n#endif\n", "conditional_compilation"),
        ("a.cpp", "int counter;\n", "global_mutation"),
        ("a.rs", "fn f() { g().unwrap(); }", "result_unwrap_outside_tests"),
        ("a.rs", "fn f() { unsafe { g(); } }", "undocumented_unsafe"),
    ],
)
def test_safelint_reports_power_of_ten_rules(tmp_path, name, source, rule):
    assert rule in safelint_rules(findings(tmp_path, name, source))


@pytest.mark.parametrize(
    ("name", "source"),
    [
        ("a.c", "void g(void) { f(); } void f(void) { g(); }"),
        ("a.c", "void f(void) { g(); } void g(void) { h(); } void h(void) { f(); }"),
        ("a.cpp", "void g() { f<int>(); } template <class T> void f() { g(); }"),
        ("a.cpp", "class A { void f() { this->g(); } void g() { f(); } };"),
        ("a.cpp", "void A::f() { b->g(); } void B::g() { A::f(); }"),
        ("a.cpp", "class A : B { void f() { g(); } }; class B { void g() { a.f(); } };"),
        ("a.cpp", "int &f() { return g(); } int &g() { return f(); }"),
        ("a.rs", "fn f() { g(); } fn g() { f(); }"),
        ("a.rs", "fn f() { g::<u8>(); } fn g<T>() { crate::f(); }"),
        ("a.rs", "impl A { fn f(&self) { self.g(); } fn g(&self) { Self::f(self); } }"),
        (
            "a.rs",
            "impl<T> A<T> { fn f(b: B) { b.pool().g(); } } impl B { fn g() { A::<u8>::f(); } }",
        ),
        ("a.rs", "trait T { fn f(&self) { self.g(); } fn g(&self) { self.f(); } }"),
    ],
)
def test_indirect_recursion_detects_planted(tmp_path, name, source):
    assert findings(tmp_path, name, source)["indirect_recursion"] != []


@pytest.mark.parametrize(
    ("name", "source"),
    [
        ("a.c", "void f(void) { g(); h(); } void g(void) { h(); } void h(void) {}"),
        ("a.rs", "impl A { fn new() { B::make(); } } impl B { fn make() { Vec::new(); } }"),
        (
            "a.rs",
            "impl A { fn new() { B::make(); } } impl B { fn make() { B::new(); } fn new() {} }",
        ),
        ("a.rs", "impl A { fn f() { x.f(); } } impl B { fn f() { x.f(); } }"),
        ("a.rs", "fn take() { pool.give(); } impl P { fn give(&self) { self.list.take(); } }"),
    ],
)
def test_indirect_recursion_passes_calls_without_a_cycle(tmp_path, name, source):
    assert findings(tmp_path, name, source)["indirect_recursion"] == []


def test_indirect_recursion_reports_every_cycle(tmp_path):
    source = "fn a() { b(); } fn b() { a(); } fn c() { d(); } fn d() { c(); }"
    assert len(findings(tmp_path, "a.rs", source)["indirect_recursion"]) == 2


def recursion_between(tmp_path, first, second):
    (tmp_path / "a.c").write_text(first, encoding="utf-8")
    (tmp_path / "b.c").write_text(second, encoding="utf-8")
    project = make_project(tmp_path, make_settings(allowlists=ALLOWLISTS))
    found = check_files([tmp_path / "a.c", tmp_path / "b.c"], project, [])
    return [finding for finding in found if finding.check == Check.INDIRECT_RECURSION]


def test_indirect_recursion_crosses_files(tmp_path):
    assert recursion_between(tmp_path, "void f(void) { g(); }", "void g(void) { f(); }") != []


def test_a_static_function_hides_another_files(tmp_path):
    first = "static void init(void) { g(); }"
    second = "static void init(void) {} void g(void) { init(); }"
    assert recursion_between(tmp_path, first, second) == []


def test_a_deviation_excuses_indirect_recursion(tmp_path):
    source = "fn f() { g(); } fn g() { f(); }"
    deviation = {"rule": "indirect_recursion", "files": "a.rs", "reason": "planted"}
    result = findings(tmp_path, "a.rs", source, deviations=[deviation])
    assert result["indirect_recursion"] == []


def test_mutable_statics_detects_planted(tmp_path):
    assert findings(tmp_path, "a.rs", "static mut COUNT: u32 = 0;")["mutable_statics"] != []


def test_mutable_statics_passes_constants(tmp_path):
    assert findings(tmp_path, "a.rs", "static LIMIT: u32 = 4;")["mutable_statics"] == []


def test_mutable_statics_may_be_allowlisted(tmp_path):
    lists = {**ALLOWLISTS, "globals": ["a.rs:COUNT"]}
    result = findings(tmp_path, "a.rs", "static mut COUNT: u32 = 0;", allowlists=lists)
    assert result["mutable_statics"] == []


@pytest.mark.parametrize(("name", "source"), [("a.rs", "fn f( {"), ("a.c", "int f {} }")])
def test_unparsable_source_is_a_finding(tmp_path, name, source):
    assert "parse" in safelint_rules(findings(tmp_path, name, source))
