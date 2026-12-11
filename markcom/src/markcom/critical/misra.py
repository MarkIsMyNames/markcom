import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from cppcheck import get_cppcheck_dir

from markcom.commands import CommandRunner

CPPCHECK: Final = str(get_cppcheck_dir() / "cppcheck")
# the MISRA addon runs under the current interpreter
PROGRAMS: Final = frozenset({CPPCHECK, sys.executable})
MISRA_PREFIX: Final = "misra-c2012-"
ERROR_SEVERITY: Final = "error"
FIELD_SEPARATOR: Final = "\t"
FIELDS: Final = 4
# the addon's findings are style warnings, so style must be on
CPPCHECK_ARGS: Final = (
    "--addon=misra",
    f"--addon-python={sys.executable}",
    "--enable=style",
    "--quiet",
    "--template={file}\t{line}\t{severity}\t{id}",
)


class CppcheckFailedError(RuntimeError): ...


def check_misra(runner: CommandRunner, sources: Sequence[Path], base: Path) -> list[str]:
    includes = [f"-I{folder}" for folder in sorted({source.parent for source in sources})]
    result = runner.run([CPPCHECK, *CPPCHECK_ARGS, *includes, *map(str, sources)])
    rows = [line.split(FIELD_SEPARATOR) for line in result.stderr.splitlines() if line.strip()]
    failures = [row for row in rows if len(row) != FIELDS or row[2] == ERROR_SEVERITY]
    if result.returncode != 0 or failures:
        failed: str = f"cppcheck failed: {failures or result.returncode}"
        raise CppcheckFailedError(failed)
    return [
        f"{Path(file).relative_to(base, walk_up=True).as_posix()}:{line}: {finding}"
        for file, line, _, finding in rows
        if finding.startswith(MISRA_PREFIX)
    ]
