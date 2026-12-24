import os
import sys
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Final

from cppcheck import get_cppcheck_dir

from markcom.commands import CommandRunner
from markcom.config import ConfigError
from markcom.critical.findings import Check, Finding
from markcom.critical.language import Project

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
    runner: CommandRunner, sources: Sequence[Path], project: Project
) -> Iterator[Finding]:
    if project.settings.compile_commands is None:
        unset: str = "critical.json needs compile_commands to check C"
        raise ConfigError(unset)
    compile_commands = project.base / project.settings.compile_commands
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
    checked = set(sources)
    for reported in result.stderr.splitlines():
        file, line, rule = reported.split(SEPARATOR, maxsplit=FIELDS)
        source = Path(file).resolve()
        # findings in other headers (a framework's, the C library's) belong to someone else
        if source not in checked:
            continue
        path = project.relative(source)
        if not project.deviations.excuses(path, rule.strip()):
            yield Finding(Check.CPPCHECK, f"{path}:{line}: {rule.strip()}")
