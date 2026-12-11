import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from cppcheck import get_cppcheck_dir

from markcom.commands import CommandRunner
from markcom.critical.findings import DeviationUse

CPPCHECK: Final = str(get_cppcheck_dir() / "cppcheck")
# the MISRA addon runs under the current interpreter
PROGRAMS: Final = frozenset({CPPCHECK, sys.executable})
SEPARATOR: Final = ":"
HEADER_SUFFIX: Final = ".h"
# file:line: id splits into three
FIELDS: Final = 2
# style turns on cppcheck's own warnings and the MISRA addon's; findings go to stderr
CPPCHECK_ARGS: Final = (
    "--addon=misra",
    f"--addon-python={sys.executable}",
    "--enable=style",
    f"--template={{file}}{SEPARATOR}{{line}}: {{id}}",
)


class CppcheckFailedError(RuntimeError): ...


def check_cppcheck(
    runner: CommandRunner, sources: Sequence[Path], base: Path, deviations: DeviationUse
) -> list[str]:
    includes = [f"-I{folder}" for folder in sorted({source.parent for source in sources})]
    command = [CPPCHECK]
    command.extend(CPPCHECK_ARGS)
    command.extend(includes)
    # headers reach cppcheck through their sources; alone, every struct member looks unused
    command.extend(str(source) for source in sources if source.suffix != HEADER_SUFFIX)

    result = runner.run(command)
    if result.returncode != os.EX_OK:
        failed: str = f"cppcheck exited with {result.returncode}"
        raise CppcheckFailedError(failed)
    findings = [line.split(SEPARATOR, maxsplit=FIELDS) for line in result.stderr.splitlines()]
    paths = [
        (Path(file).relative_to(base, walk_up=True).as_posix(), line, rule.strip())
        for file, line, rule in findings
    ]
    return [
        f"{path}{SEPARATOR}{line}{SEPARATOR} {rule}"
        for path, line, rule in paths
        if not deviations.excuses(path, rule)
    ]
