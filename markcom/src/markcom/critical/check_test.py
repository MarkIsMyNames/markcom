import json

import pytest

from markcom.config import ConfigError
from markcom.critical import check_project
from markcom.critical.samples_test import (
    CHECK_HEADER,
    CLEAN_HEADER,
    CLEAN_SOURCE,
    SETTINGS,
)


@pytest.fixture
def project(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "twice.c").write_text(CLEAN_SOURCE, encoding="utf-8")
    (tmp_path / "src" / "twice.h").write_text(CLEAN_HEADER, encoding="utf-8")
    (tmp_path / "src" / "check.h").write_text(CHECK_HEADER, encoding="utf-8")
    settings = {**SETTINGS, "allowlists": {k: [] for k in SETTINGS["allowlists"]}}
    (tmp_path / "critical.json").write_text(json.dumps(settings), encoding="utf-8")
    return tmp_path


def test_clean_project_has_no_findings(project):
    assert check_project(project / "critical.json") == {}


def test_broken_project_reports_failing_checks(project):
    (project / "src" / "bad.c").write_text("int counter;\n#if X\n#endif\n", encoding="utf-8")
    assert {"cppcheck", "safelint", "preprocessor"} <= set(check_project(project / "critical.json"))


def test_empty_source_glob_raises(project):
    settings = json.loads((project / "critical.json").read_text(encoding="utf-8"))
    (project / "critical.json").write_text(
        json.dumps({**settings, "sources": ["nothing/*.c"]}), encoding="utf-8"
    )
    with pytest.raises(FileNotFoundError):
        check_project(project / "critical.json")


@pytest.mark.parametrize(
    "content",
    [
        {k: v for k, v in SETTINGS.items() if k != "allowlists"},
        {**SETTINGS, "surprise": 1},
        {**SETTINGS, "max_function_lines": 80},
        {**SETTINGS, "allowlists": {**SETTINGS["allowlists"], "extra": []}},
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
        json.dumps({**settings, "sources": sources}), encoding="utf-8"
    )
    (project / "src" / "bad.c").write_text("int counter;\n", encoding="utf-8")
    found = check_project(project / "e2e" / "critical.json")
    assert any(finding.startswith("../src/bad.c:") for finding in found["safelint"])
    assert any(finding.startswith("../src/bad.c:") for finding in found["cppcheck"])
