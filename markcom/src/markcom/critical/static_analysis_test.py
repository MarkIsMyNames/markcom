import os

import pytest

from markcom.commands import SubprocessRunner
from markcom.critical.findings import DeviationUse
from markcom.critical.samples_test import write_compile_commands
from markcom.critical.static_analysis import PROGRAMS, check_cppcheck

CLEAN = "static int twice(int x)\n{\n    return x * 2;\n}\n"


def run(tmp_path, source):
    path = tmp_path / "planted.c"
    path.write_text(source, encoding="utf-8")
    commands = write_compile_commands(tmp_path, [path])
    runner = SubprocessRunner(PROGRAMS, os.environ)
    return check_cppcheck(runner, [path], tmp_path, commands, DeviationUse([]))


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
    assert sorted(p.name for p in tmp_path.iterdir()) == ["compile_commands.json", "planted.c"]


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
    commands = write_compile_commands(tmp_path, [source])
    runner = SubprocessRunner(PROGRAMS, os.environ)
    found = check_cppcheck(runner, [header, source], tmp_path, commands, DeviationUse([]))
    assert not any("unusedStructMember" in finding for finding in found)


def test_check_cppcheck_reports_an_ignored_return_value(tmp_path):
    # Power of Ten rule 7's other half: MISRA 17.7
    source = (
        "static int one(void)\n{\n    return 1;\n}\nvoid f(void);\nvoid f(void)\n{\n    one();\n}\n"
    )
    assert any("misra-c2012-17.7" in finding for finding in run(tmp_path, source))


def test_check_cppcheck_takes_include_paths_and_defines_from_compile_commands(tmp_path):
    (tmp_path / "inc").mkdir()
    (tmp_path / "inc" / "one.h").write_text("int one(void);\n", encoding="utf-8")
    source = tmp_path / "use.c"
    source.write_text(
        '#include "one.h"\nint use(void);\nint use(void)\n{\n    return one() + LEVEL;\n}\n',
        encoding="utf-8",
    )
    commands = write_compile_commands(tmp_path, [source], f"-I{tmp_path / 'inc'} -DLEVEL=2")
    runner = SubprocessRunner(PROGRAMS, os.environ)
    found = check_cppcheck(runner, [source], tmp_path, commands, DeviationUse([]))
    assert not any("17.3" in finding or "misra-config" in finding for finding in found)


def test_check_cppcheck_drops_findings_outside_the_sources(tmp_path):
    (tmp_path / "inc").mkdir()
    (tmp_path / "inc" / "theirs.h").write_text("int counter;\n", encoding="utf-8")
    source = tmp_path / "mine.c"
    source.write_text('#include "theirs.h"\n', encoding="utf-8")
    commands = write_compile_commands(tmp_path, [source], f"-I{tmp_path / 'inc'}")
    runner = SubprocessRunner(PROGRAMS, os.environ)
    found = check_cppcheck(runner, [source], tmp_path, commands, DeviationUse([]))
    assert not any(finding.startswith("inc/") for finding in found)


def test_check_cppcheck_without_compile_commands_raises(tmp_path):
    runner = SubprocessRunner(PROGRAMS, os.environ)
    with pytest.raises(FileNotFoundError):
        check_cppcheck(
            runner, [tmp_path / "a.c"], tmp_path, tmp_path / "none.json", DeviationUse([])
        )
