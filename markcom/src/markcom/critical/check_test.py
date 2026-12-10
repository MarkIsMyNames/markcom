import json

import pytest

from markcom.config import ConfigError
from markcom.critical import check_project
from markcom.critical.samples_test import (
    CHECK_HEADER,
    CLEAN_CMAKE,
    CLEAN_HEADER,
    CLEAN_SOURCE,
    CLEAN_TIDY,
    SETTINGS,
)


@pytest.fixture
def project(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "twice.c").write_text(CLEAN_SOURCE, encoding="utf-8")
    (tmp_path / "src" / "twice.h").write_text(CLEAN_HEADER, encoding="utf-8")
    (tmp_path / "src" / "check.h").write_text(CHECK_HEADER, encoding="utf-8")
    (tmp_path / ".clang-tidy").write_text(CLEAN_TIDY, encoding="utf-8")
    (tmp_path / "CMakeLists.txt").write_text(CLEAN_CMAKE, encoding="utf-8")
    settings = {**SETTINGS, "allowlists": {k: [] for k in SETTINGS["allowlists"]}}
    (tmp_path / "critical.json").write_text(json.dumps(settings), encoding="utf-8")
    return tmp_path


def test_clean_project_has_no_findings(project):
    assert check_project(project / "critical.json") == {}


def test_broken_project_reports_failing_checks(project):
    (project / "src" / "bad.c").write_text("int counter;\n#if X\n#endif\n", encoding="utf-8")
    (project / "CMakeLists.txt").write_text("set(F)\n", encoding="utf-8")
    assert {"misra", "globals", "preprocessor", "cmake"} <= set(
        check_project(project / "critical.json")
    )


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
        {k: v for k, v in SETTINGS.items() if k != "min_assertions"},
        {**SETTINGS, "surprise": 1},
        {**SETTINGS, "allowlists": {**SETTINGS["allowlists"], "extra": []}},
    ],
)
def test_bad_settings_raise_config_error(project, content):
    (project / "critical.json").write_text(json.dumps(content), encoding="utf-8")
    with pytest.raises(ConfigError):
        check_project(project / "critical.json")
