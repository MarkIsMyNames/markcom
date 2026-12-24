import pytest

from markcom.critical import check_files
from markcom.critical.findings import Check
from markcom.critical.samples_test import make_project, make_settings

ALLOWLISTS = {"super_loops": ["serve"], "callbacks": [], "assertion_exempt": [], "globals": []}

CLEAN = {
    "clean.py": """\
LIMIT = 4


def total(values: list[int], scale: int) -> int:
    assert len(values) < LIMIT
    assert scale > 0
    result = 0
    for value in values:
        result += value * scale
    return result
""",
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
    "clean.go": """\
package clean

const LIMIT = 4

func total(count int, scale int) int {
	check(count < LIMIT)
	check(scale > 0)
	result := 0
	for i := 0; i < LIMIT; i++ {
		result += i * scale
	}
	return result
}
""",
    "Clean.java": """\
class Clean {
  static final int LIMIT = 4;

  static int total(int count, int scale) {
    assert count < LIMIT;
    assert scale > 0;
    int result = 0;
    for (int i = 0; i < Clean.LIMIT; i++) {
      result += i * scale;
    }
    return result;
  }
}
""",
    "clean.js": """\
const LIMIT = 4;

function total(count, scale) {
  console.assert(count < LIMIT);
  console.assert(scale > 0);
  let result = 0;
  for (let i = 0; i < LIMIT; i++) {
    result += i * scale;
  }
  return result;
}
""",
    "clean.ts": """\
const LIMIT = 4;

const total = (count: number, scale: number): number => {
  console.assert(count < LIMIT);
  console.assert(scale > 0);
  let result = 0;
  for (let i = 0; i < LIMIT; i++) {
    result += i * scale;
  }
  return result;
};
""",
    "clean.php": """\
<?php
const LIMIT = 4;

function total(int $count, int $scale): int {
  check($count < LIMIT);
  check($scale > 0);
  $result = 0;
  for ($i = 0; $i < LIMIT; $i++) {
    $result += $i * $scale;
  }
  return $result;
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
        ("a.py", "def f(n):\n    while n > 0:\n        n -= 1\n"),
        ("a.py", "while True:\n    pass\n"),
        ("a.rs", "fn f(mut n: u32) { while n > 0 { n -= 1; } }"),
        ("a.rs", "fn f() { loop { break; } }"),
        ("a.rs", "fn f() { for i in 0.. { g(i); } }"),
        ("a.cpp", "void f(int n) { for (int i = 0; i < n; ++i) {} }"),
        ("a.cpp", "void f(int n) { do { --n; } while (n > 0); }"),
        ("a.go", "package a\nfunc f(n int) { for i := 0; i < n; i++ {} }"),
        ("a.go", "package a\nfunc f(n int) { for n > 0 { n-- } }"),
        ("a.go", "package a\nfunc f() { for {} }"),
        ("a.go", "package a\nfunc f(n int) { for n < 4 { g() } }"),
        ("A.java", "class A { void f(int n) { for (int i = 0; i < n; i++) {} } }"),
        ("A.java", "class A { void f(int n) { while (n > 0) { n--; } } }"),
        ("a.js", "function f(n) { for (let i = 0; i < n; i++) {} }"),
        ("a.js", "function f(n) { for (let i = 0; i < 4 || n; i++) {} }"),
        ("a.ts", "const f = (n: number) => { while (n > 0) { n--; } };"),
        ("a.php", "<?php function f($n) { for ($i = 0; $i < $n; $i++) {} }"),
        ("a.php", "<?php function f($n) { while ($n > 0) { $n--; } }"),
    ],
)
def test_loop_bounds_detects_planted(tmp_path, name, source):
    assert findings(tmp_path, name, source)["loop_bounds"] != []


@pytest.mark.parametrize(
    ("name", "source"),
    [
        ("a.py", "def f():\n    for x in range(4):\n        g(x)\n"),
        ("a.rs", "fn f() { for x in items.iter() { g(x); } }"),
        ("a.cpp", "void f() { for (auto x : items) {} }"),
        ("a.go", "package a\nfunc f() { for _, x := range items { g(x) } }"),
        ("A.java", "class A { void f() { for (int x : items) {} } }"),
        ("a.js", "function f() { for (const x of items) {} }"),
        ("a.php", "<?php function f() { foreach ($items as $x) {} }"),
    ],
)
def test_loop_bounds_passes_loops_over_a_collection(tmp_path, name, source):
    assert findings(tmp_path, name, source)["loop_bounds"] == []


@pytest.mark.parametrize(
    ("name", "source"),
    [
        ("a.py", "def serve():\n    while True:\n        step()\n"),
        ("a.rs", "fn serve() { loop { step(); } }"),
        ("a.rs", "fn serve() { 'run: loop { step(); } }"),
        ("a.cpp", "void Server::serve() { for (;;) { step(); } }"),
        ("a.go", "package a\nfunc serve() { for { step() } }"),
        ("A.java", "class A { void serve() { for (;;) { step(); } } }"),
        ("a.js", "const serve = () => { for (;;) { step(); } };"),
        ("a.php", "<?php function serve() { for (;;) { step(); } }"),
    ],
)
def test_super_loops_may_be_endless(tmp_path, name, source):
    assert findings(tmp_path, name, source)["loop_bounds"] == []


@pytest.mark.parametrize(
    ("name", "source"),
    [
        ("a.py", "def serve(n):\n    while n:\n        step()\n"),
        ("a.go", "package a\nfunc serve() { for ready { step() } }"),
        ("a.go", "package a\nfunc serve() { for i := 0; i < n; i++ { step() } }"),
        ("a.rs", "fn serve() { while ready() { step(); } }"),
        ("a.cpp", "void serve() { for (int i = 0;; ++i) { step(); } }"),
    ],
)
def test_super_loops_excuse_only_endless_loops(tmp_path, name, source):
    assert findings(tmp_path, name, source)["loop_bounds"] != []


@pytest.mark.parametrize(
    ("name", "source"),
    [
        ("a.py", "def f(x: int, y=1, *rest):\n    assert x\n    assert y\n"),
        ("a.rs", "fn f(x: u32) -> u32 { x }"),
        ("a.cpp", "int f(const std::string &x) { return x.size(); }"),
        ("a.go", "package a\nfunc f(x, y int) int { check(x > 0); return x + y }"),
        ("A.java", "class A { int f(int x) { return x; } }"),
        ("a.js", "function f({ x, y }) { check(x); return x + y; }"),
        ("a.ts", "const f = (x: number) => { return x; };"),
        ("a.php", "<?php function f(int $x) { return $x; }"),
    ],
)
def test_parameter_checks_detects_planted(tmp_path, name, source):
    assert findings(tmp_path, name, source)["parameter_checks"] != []


@pytest.mark.parametrize(
    ("name", "source"),
    [
        ("a.py", "class A:\n    def f(self, x):\n        if x:\n            g()\n"),
        ("a.rs", "impl A { fn f(&self, x: Option<u8>) { if let Some(y) = x { g(y); } } }"),
        ("a.rs", "fn f(x: Mode, _unused: u8) { match x { Mode::On => g(), Mode::Off => h() } }"),
        ("a.cpp", "void f(int x) { (void)x; }"),
        ("a.go", "package a\nfunc f(x, y int) { if x > y { g() } }"),
        ("A.java", "class A { void f(int x) { assert x > 0 : x; } }"),
        ("a.php", "<?php function f(int $x) { if ($x > 0) { g(); } }"),
    ],
)
def test_parameter_checks_passes_checked_parameters(tmp_path, name, source):
    assert findings(tmp_path, name, source)["parameter_checks"] == []


@pytest.mark.parametrize(
    ("name", "source", "banned"),
    [
        ("a.py", "def f():\n    pool.take()\n", "take"),
        ("a.rs", "fn f() { let v = Vec::new(); }", "Vec::new"),
        ("a.rs", "fn f() { let v = std::vec::Vec::new(); }", "Vec::new"),
        ("a.rs", "fn f() { let v = vec![0; 4]; }", "vec"),
        ("a.cpp", "void f() { auto p = std::make_unique<int>(4); }", "make_unique<int>"),
        ("a.go", "package a\nfunc f() { x := make([]int, 4) }", "make"),
        ("A.java", "class A { void f() { new Buffer(4); } }", "Buffer"),
        ("a.js", "function f() { new Pool(4); }", "Pool"),
        ("a.php", "<?php function f() { new Pool(4); }", "Pool"),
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
        ("a.py", "def f():\n    f()\n", "no_recursion"),
        ("a.rs", "fn f() { f(); }", "no_recursion"),
        ("a.cpp", "void f() { f(); }", "no_recursion"),
        ("a.go", "package a\nfunc f() { f() }", "no_recursion"),
        ("A.java", "class A { void f() { f(); } }", "no_recursion"),
        ("a.js", "function f() { f(); }", "no_recursion"),
        ("a.ts", "function f(): void { f(); }", "no_recursion"),
        ("a.php", "<?php function f() { f(); }", "no_recursion"),
        ("a.cpp", "void f() { int *p = new int(4); }", "raw_new_delete"),
        ("a.cpp", "void f() { auto p = reinterpret_cast<int *>(q); }", "dangerous_casts"),
        ("a.cpp", "#if DEBUG\n#endif\n", "conditional_compilation"),
        ("a.cpp", "int counter;\n", "global_mutation"),
        ("a.rs", "fn f() { g().unwrap(); }", "result_unwrap_outside_tests"),
        ("a.rs", "fn f() { unsafe { g(); } }", "undocumented_unsafe"),
        ("a.py", "def f():\n    eval('1')\n", "dynamic_code_execution"),
    ],
)
def test_safelint_reports_power_of_ten_rules(tmp_path, name, source, rule):
    assert rule in safelint_rules(findings(tmp_path, name, source))


def test_unparsable_source_is_a_finding(tmp_path):
    assert "parse" in safelint_rules(findings(tmp_path, "a.rs", "fn f( {"))
