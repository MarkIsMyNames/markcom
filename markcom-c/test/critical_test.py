from pathlib import Path

from markcom.critical import check_project

CRITICAL_SETTINGS = Path(__file__).parent.parent / "critical.json"


def test_markcom_c_meets_power_of_ten_and_misra_rules() -> None:
    assert check_project(CRITICAL_SETTINGS) == {}
