import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from cppcheck import get_cppcheck_dir

from markcom.commands import CommandRunner

CPPCHECK: Final = str(get_cppcheck_dir() / "cppcheck")
# the MISRA addon runs under the current interpreter
PROGRAMS: Final = frozenset({CPPCHECK, sys.executable})
SEPARATOR: Final = ":"
# style turns on cppcheck's own warnings and the MISRA addon's; findings go to stderr
CPPCHECK_ARGS: Final = (
    "--addon=misra",
    f"--addon-python={sys.executable}",
    "--enable=style",
    f"--template={{file}}{SEPARATOR}{{line}}: {{id}}",
)


class CppcheckFailedError(RuntimeError): ...


def check_cppcheck(runner: CommandRunner, sources: Sequence[Path], base: Path) -> list[str]:
    includes = [f"-I{folder}" for folder in sorted({source.parent for source in sources})]
    command = [CPPCHECK]
    command.extend(CPPCHECK_ARGS)
    command.extend(includes)
    command.extend(str(source) for source in sources)

    result = runner.run(command)
    if result.returncode != os.EX_OK:
        failed: str = f"cppcheck exited with {result.returncode}"
        raise CppcheckFailedError(failed)
    findings = [line.partition(SEPARATOR) for line in result.stderr.splitlines()]
    return [
        f"{Path(file).relative_to(base, walk_up=True).as_posix()}{SEPARATOR}{rest}"
        for file, _, rest in findings
    ]
