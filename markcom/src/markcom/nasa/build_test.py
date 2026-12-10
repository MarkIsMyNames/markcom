import pytest

from markcom.nasa.build import missing_flags, tidy_problems

GOOD_CMAKE = "set(F -Wall -Werror=unused-result)\n"
GOOD_TIDY = "Checks: >\n  bugprone-*,\n  cert-*\nWarningsAsErrors: '*'\n"
FLAGS = ("-Werror=unused-result",)
CHECKS = ("bugprone-unused-return-value", "cert-err33-c")


def tidy_files(tmp_path, *texts):
    paths = []
    for index, text in enumerate(texts):
        folder = tmp_path / str(index)
        folder.mkdir()
        path = folder / ".clang-tidy"
        path.write_text(text, encoding="utf-8")
        paths.append(path)
    return paths


@pytest.mark.parametrize(("cmake", "found"), [(GOOD_CMAKE, False), ("set(F -Wall)\n", True)])
def test_missing_flags(tmp_path, cmake, found):
    path = tmp_path / "CMakeLists.txt"
    path.write_text(cmake, encoding="utf-8")
    assert bool(missing_flags([path], FLAGS)) is found


@pytest.mark.parametrize(
    "tidy",
    [
        "Checks: >\n  bugprone-*,\n  cert-*,\n  -cert-err33-c\nWarningsAsErrors: '*'\n",
        "Checks: >\n  cert-*\nWarningsAsErrors: '*'\n",
        "Checks: >\n  bugprone-*,\n  cert-*\n",
    ],
)
def test_tidy_problems_detects_planted(tmp_path, tidy):
    assert tidy_problems(tidy_files(tmp_path, tidy), CHECKS) != []


def test_tidy_problems_passes_good_file(tmp_path):
    assert tidy_problems(tidy_files(tmp_path, GOOD_TIDY), CHECKS) == []


def test_tidy_problems_catches_check_disabled_in_second_file(tmp_path):
    second = "Checks: >\n  -cert-err33-c\nWarningsAsErrors: '*'\n"
    assert tidy_problems(tidy_files(tmp_path, GOOD_TIDY, second), CHECKS) != []


def test_tidy_problems_skips_file_without_checks(tmp_path):
    second = "InheritParentConfig: true\nHeaderFilterRegex: '.*'\n"
    assert tidy_problems(tidy_files(tmp_path, GOOD_TIDY, second), CHECKS) == []


@pytest.mark.parametrize(
    ("cmake", "tidy"),
    [
        ("set(F -Wall -Wextra -Werror)\n", GOOD_TIDY),
        (GOOD_CMAKE, "Checks: >\n  bugprone-*\nWarningsAsErrors: ''\n"),
    ],
)
def test_rule_10_detects_planted(tmp_path, cmake, tidy):
    path = tmp_path / "CMakeLists.txt"
    path.write_text(cmake, encoding="utf-8")
    warning_flags = ("-Wall", "-Wextra", "-Werror", "-pedantic")
    found = missing_flags([path], warning_flags) + tidy_problems(tidy_files(tmp_path, tidy), ())
    assert found != []
