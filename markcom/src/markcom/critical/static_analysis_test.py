import os

import pytest

from markcom.commands import SubprocessRunner
from markcom.critical.findings import DeviationUse
from markcom.critical.static_analysis import PROGRAMS, check_cppcheck

CLEAN = "static int twice(int x)\n{\n    return x * 2;\n}\n"


def run(tmp_path, source):
    path = tmp_path / "planted.c"
    path.write_text(source, encoding="utf-8")
    runner = SubprocessRunner(PROGRAMS, os.environ)
    return check_cppcheck(runner, [path], tmp_path, DeviationUse([]))


@pytest.mark.parametrize(
    ("source", "rule"),
    [
        ("void f(void)\n{\n    goto out;\nout:\n    return;\n}\n", "15.1"),
        ("void f(void);\nvoid f(void)\n{\n    f();\n}\n", "17.2"),
        ("#include <stdlib.h>\nvoid f(void)\n{\n    free(0);\n}\n", "21.3"),
        (
            "#include <setjmp.h>\nstatic jmp_buf b;\nvoid f(void)\n{\n    longjmp(b, 1);\n}\n",
            "21.4",
        ),
    ],
)
def test_check_cppcheck_reports_rule(tmp_path, source, rule):
    assert any(f"misra-c2012-{rule}" in finding for finding in run(tmp_path, source))


def test_check_cppcheck_passes_clean_code(tmp_path):
    assert run(tmp_path, CLEAN) == []


def test_check_cppcheck_leaves_no_dump_files(tmp_path):
    run(tmp_path, CLEAN)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["planted.c"]


def test_check_cppcheck_reports_paths_relative_to_base(tmp_path):
    found = run(tmp_path, "int counter;\n")
    assert found != []
    assert all(finding.startswith("planted.c:") for finding in found)


@pytest.mark.parametrize(
    ("source", "check"),
    [
        ("static int f(void)\n{\n    int unused = 1;\n    return 0;\n}\n", "unreadVariable"),
        ("void f(void)\n{\n    int x = ;\n}\n", "syntaxError"),
    ],
)
def test_check_cppcheck_reports_its_own_findings(tmp_path, source, check):
    assert any(finding.endswith(f": {check}") for finding in run(tmp_path, source))


def test_check_cppcheck_reads_headers_through_their_sources(tmp_path):
    header = tmp_path / "pair.h"
    header.write_text("struct pair {\n    int left;\n    int right;\n};\n", encoding="utf-8")
    source = tmp_path / "pair.c"
    source.write_text(
        '#include "pair.h"\nint sum(const struct pair *p)\n{\n    return p->left + p->right;\n}\n',
        encoding="utf-8",
    )
    runner = SubprocessRunner(PROGRAMS, os.environ)
    found = check_cppcheck(runner, [header, source], tmp_path, DeviationUse([]))
    assert not any("unusedStructMember" in finding for finding in found)
