import json

import pytest

from markcom.config import ConfigError
from markcom.critical import UnsupportedLanguageError, check_project
from markcom.critical.safelint_check import SourceNotCheckedError
from markcom.critical.samples_test import (
    CHECK_HEADER,
    CLEAN_HEADER,
    CLEAN_SOURCE,
    SETTINGS,
    write_compile_commands,
)


@pytest.fixture
def project(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "twice.c").write_text(CLEAN_SOURCE, encoding="utf-8")
    (tmp_path / "src" / "twice.h").write_text(CLEAN_HEADER, encoding="utf-8")
    (tmp_path / "src" / "safe_assert.h").write_text(CHECK_HEADER, encoding="utf-8")
    settings = {**SETTINGS, "allowlists": {k: [] for k in SETTINGS["allowlists"]}}
    (tmp_path / "critical.json").write_text(json.dumps(settings), encoding="utf-8")
    write_compile_commands(tmp_path, [tmp_path / "src" / "twice.c", tmp_path / "src" / "bad.c"])
    return tmp_path


def test_clean_project_has_no_findings(project):
    assert check_project(project / "critical.json") == {}


def test_broken_project_reports_failing_checks(project):
    (project / "src" / "bad.c").write_text("int counter;\n#if X\n#endif\n", encoding="utf-8")
    assert {"cppcheck", "safelint", "preprocessor"} <= set(check_project(project / "critical.json"))


def test_excluded_files_are_not_checked(project):
    (project / "src" / "bad_test.c").write_text("int counter;\n", encoding="utf-8")
    settings = json.loads((project / "critical.json").read_text(encoding="utf-8"))
    (project / "critical.json").write_text(
        json.dumps({**settings, "exclude": ["**/*_test.c"]}), encoding="utf-8"
    )
    assert check_project(project / "critical.json") == {}


def test_empty_source_glob_raises(project):
    settings = json.loads((project / "critical.json").read_text(encoding="utf-8"))
    (project / "critical.json").write_text(
        json.dumps({**settings, "sources": ["nothing/*.c"]}), encoding="utf-8"
    )
    with pytest.raises(FileNotFoundError):
        check_project(project / "critical.json")


def write_settings(project, **changes):
    settings = json.loads((project / "critical.json").read_text(encoding="utf-8"))
    (project / "critical.json").write_text(json.dumps({**settings, **changes}), encoding="utf-8")


@pytest.mark.parametrize("name", ["notes.txt", "tool.py", "main.go"])
def test_sources_of_an_unsupported_language_raise(project, name):
    (project / "src" / name).write_text("x = 1\n", encoding="utf-8")
    write_settings(project, sources=[f"src/{name}"])
    with pytest.raises(UnsupportedLanguageError):
        check_project(project / "critical.json")


def test_c_without_compile_commands_raises(project):
    settings = json.loads((project / "critical.json").read_text(encoding="utf-8"))
    del settings["compile_commands"]
    (project / "critical.json").write_text(json.dumps(settings), encoding="utf-8")
    with pytest.raises(ConfigError):
        check_project(project / "critical.json")


def test_one_project_may_mix_languages(project):
    (project / "src" / "main.rs").write_text("fn main() { loop {} }\n", encoding="utf-8")
    write_settings(project, sources=["src/*.c", "src/*.h", "src/*.rs"])
    found = check_project(project / "critical.json")
    assert [finding.split(":")[0] for finding in found["loop_bounds"]] == ["src/main.rs"]


def test_files_safelint_cannot_read_raise(project):
    (project / "src" / "huge.rs").write_text("// x\n" * 1_300_000, encoding="utf-8")
    write_settings(project, sources=["src/*.rs"])
    with pytest.raises(SourceNotCheckedError):
        check_project(project / "critical.json")


@pytest.mark.parametrize("folder", ["build", "tests"])
def test_no_folder_is_skipped(project, folder):
    (project / folder).mkdir()
    (project / folder / "bad.rs").write_text(
        "fn f() {\n" + "    g();\n" * 61 + "}\n", encoding="utf-8"
    )
    write_settings(project, sources=[f"{folder}/*.rs"])
    found = check_project(project / "critical.json")["safelint"]
    assert any("function_length" in finding for finding in found)


@pytest.mark.parametrize(
    "content",
    [
        {k: v for k, v in SETTINGS.items() if k != "allowlists"},
        {**SETTINGS, "surprise": 1},
        {**SETTINGS, "max_function_lines": 80},
        {**SETTINGS, "allowlists": {**SETTINGS["allowlists"], "extra": []}},
        {k: v for k, v in SETTINGS.items() if k != "deviations"},
        {**SETTINGS, "deviations": [{"rule": "misra-c2012-8.7", "files": "src/*.c"}]},
    ],
)
def test_bad_settings_raise_config_error(project, content):
    (project / "critical.json").write_text(json.dumps(content), encoding="utf-8")
    with pytest.raises(ConfigError):
        check_project(project / "critical.json")


def test_settings_in_a_subfolder_reach_sources_above_it(project):
    (project / "e2e").mkdir()
    settings = json.loads((project / "critical.json").read_text(encoding="utf-8"))
    sources = [f"../{pattern}" for pattern in settings["sources"]]
    (project / "e2e" / "critical.json").write_text(
        json.dumps(
            {
                **settings,
                "sources": sources,
                "compile_commands": "../compile_commands.json",
            }
        ),
        encoding="utf-8",
    )
    (project / "src" / "bad.c").write_text("int counter;\n", encoding="utf-8")
    found = check_project(project / "e2e" / "critical.json")
    assert any(finding.startswith("../src/bad.c:") for finding in found["safelint"])
    assert any(finding.startswith("../src/bad.c:") for finding in found["cppcheck"])


def write_deviations(project, deviations):
    settings = json.loads((project / "critical.json").read_text(encoding="utf-8"))
    (project / "critical.json").write_text(
        json.dumps({**settings, "deviations": deviations}), encoding="utf-8"
    )


@pytest.mark.parametrize(
    ("source", "rule", "check"),
    [
        ("int counter;\n", "misra-c2012-8.4", "cppcheck"),
        ("int counter;\n", "global_mutation", "safelint"),
    ],
)
def test_deviation_drops_its_rule_in_its_files(project, source, rule, check):
    (project / "src" / "bad.c").write_text(source, encoding="utf-8")
    write_deviations(project, [{"rule": rule, "files": "src/bad.c", "reason": "planted"}])
    found = check_project(project / "critical.json").get(check, [])
    assert not any(rule in finding for finding in found)


def test_deviation_leaves_other_files_alone(project):
    (project / "src" / "bad.c").write_text("int counter;\n", encoding="utf-8")
    rule = "misra-c2012-8.4"
    write_deviations(project, [{"rule": rule, "files": "src/other.c", "reason": "planted"}])
    found = check_project(project / "critical.json")
    assert any(rule in finding for finding in found["cppcheck"])


def test_unused_deviation_is_a_finding(project):
    write_deviations(
        project, [{"rule": "misra-c2012-8.7", "files": "src/*.c", "reason": "library API"}]
    )
    assert check_project(project / "critical.json")["stale_deviation"] != []


def test_projects_without_c_need_no_compile_commands(tmp_path):
    (tmp_path / "main.rs").write_text("fn main() { loop {} }\n", encoding="utf-8")
    lists = {k: [] for k in SETTINGS["allowlists"]}
    settings = {**SETTINGS, "sources": ["*.rs"], "allowlists": lists}
    del settings["compile_commands"]
    (tmp_path / "critical.json").write_text(json.dumps(settings), encoding="utf-8")
    assert "loop_bounds" in check_project(tmp_path / "critical.json")
