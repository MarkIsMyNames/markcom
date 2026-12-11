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
    runner: CommandRunner,
    sources: Sequence[Path],
    base: Path,
    compile_commands: Path,
    deviations: DeviationUse,
) -> list[str]:
    if not compile_commands.is_file():
        missing: str = f"{compile_commands} not found: build the project first"
        raise FileNotFoundError(missing)
    command = [CPPCHECK]
    command.extend(CPPCHECK_ARGS)
    command.append(f"--project={compile_commands}")
    # headers reach cppcheck through their sources; alone, every struct member looks unused
    command.extend(
        f"--file-filter={source}" for source in sources if source.suffix != HEADER_SUFFIX
    )

    result = runner.run(command)
    if result.returncode != os.EX_OK:
        failed: str = f"cppcheck exited with {result.returncode}"
        raise CppcheckFailedError(failed)
    findings = [line.split(SEPARATOR, maxsplit=FIELDS) for line in result.stderr.splitlines()]
    # findings in other headers (a framework's, the C library's) belong to someone else
    checked = set(sources)
    paths = [
        (Path(file).resolve().relative_to(base, walk_up=True).as_posix(), line, rule.strip())
        for file, line, rule in findings
        if Path(file).resolve() in checked
    ]
    return [
        f"{path}{SEPARATOR}{line}{SEPARATOR} {rule}"
        for path, line, rule in paths
        if not deviations.excuses(path, rule)
    ]
