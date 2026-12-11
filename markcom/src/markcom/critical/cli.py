import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from markcom.critical import check_project


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="markcom-critical",
        description="Check a C project against Power of Ten and MISRA C, set by its critical.json.",
    )
    parser.add_argument("settings", type=Path, help="the project's critical.json")
    settings: Path = parser.parse_args(argv).settings
    findings = check_project(settings)
    report = [
        f"{check}:\n" + "".join(f"  {finding}\n" for finding in found)
        for check, found in findings.items()
    ]
    sys.stdout.write("".join(report))
    return os.EX_DATAERR if findings else os.EX_OK
