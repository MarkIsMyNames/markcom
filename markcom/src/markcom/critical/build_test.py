import pytest

from markcom.critical.build import check_cmake, check_tidy
from markcom.critical.samples_test import CLEAN_TIDY, make_settings


def tidy_paths(tmp_path, *texts):
    paths = []
    for index, text in enumerate(texts):
        folder = tmp_path / str(index)
        folder.mkdir()
        path = folder / ".clang-tidy"
        path.write_text(text, encoding="utf-8")
        paths.append(path)
    return paths


@pytest.mark.parametrize(
    ("cmake", "found"),
    [
        ("set(F -Wall -Werror=unused-result)\n", False),
        ("set(F -Wall)\n", True),
        ("set(F -Werror=unused-result)\n", True),
    ],
)
def test_check_cmake(tmp_path, cmake, found):
    path = tmp_path / "CMakeLists.txt"
    path.write_text(cmake, encoding="utf-8")
    assert bool(check_cmake([path], make_settings())) is found


def test_check_tidy_passes_clean_file(tmp_path):
    assert check_tidy(tidy_paths(tmp_path, CLEAN_TIDY), make_settings()) == []


@pytest.mark.parametrize(
    "tidy",
    [
        CLEAN_TIDY.replace("  cert-*,\n", "  cert-*,\n  -cert-err33-c,\n"),
        CLEAN_TIDY.replace("  misc-no-recursion,\n", ""),
        CLEAN_TIDY.replace("  cert-*,\n", "  -*,\n"),
        CLEAN_TIDY.replace("WarningsAsErrors: '*'\n", ""),
        CLEAN_TIDY.replace("WarningsAsErrors: '*'", "WarningsAsErrors: ''"),
        CLEAN_TIDY.replace("LineThreshold: 60", "LineThreshold: 80"),
        CLEAN_TIDY.replace("  readability-function-size.LineThreshold: 60\n", ""),
        CLEAN_TIDY.replace(";atoi,strtol,checked", ""),
    ],
)
def test_check_tidy_detects_planted(tmp_path, tidy):
    assert check_tidy(tidy_paths(tmp_path, tidy), make_settings()) != []


def test_check_tidy_later_glob_reenables(tmp_path):
    tidy = CLEAN_TIDY.replace("  bugprone-*,\n", "  -*,\n  bugprone-*,\n")
    assert check_tidy(tidy_paths(tmp_path, tidy), make_settings()) == []


def test_check_tidy_accepts_check_options_as_a_list(tmp_path):
    tidy = CLEAN_TIDY.split("CheckOptions:")[0] + (
        "CheckOptions:\n"
        "  - key: readability-function-size.LineThreshold\n"
        "    value: 60\n"
        "  - key: bugprone-unsafe-functions.CustomFunctions\n"
        "    value: 'strcpy,strncpy,bounded;atoi,strtol,checked'\n"
    )
    assert check_tidy(tidy_paths(tmp_path, tidy), make_settings()) == []


def test_check_tidy_catches_check_disabled_in_second_file(tmp_path):
    second = "Checks: >\n  -cert-err33-c\nWarningsAsErrors: '*'\n"
    assert check_tidy(tidy_paths(tmp_path, CLEAN_TIDY, second), make_settings()) != []


def test_check_tidy_skips_file_without_checks(tmp_path):
    second = "InheritParentConfig: true\nHeaderFilterRegex: '.*'\n"
    assert check_tidy(tidy_paths(tmp_path, CLEAN_TIDY, second), make_settings()) == []
