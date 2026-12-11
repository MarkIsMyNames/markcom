import re
import shutil
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from cppcheck import get_cppcheck_dir

from markcom.commands import CommandRunner

CPPCHECK_DIR: Final = get_cppcheck_dir()
CPPCHECK: Final = str(CPPCHECK_DIR / "cppcheck")
MISRA_SCRIPT: Final = str(CPPCHECK_DIR / "addons" / "misra.py")
# misra.py runs under the current interpreter
PROGRAMS: Final = frozenset({CPPCHECK, sys.executable})
DUMP_SUFFIX: Final = ".dump"
FINDING_RE: Final = re.compile(
    r"^\[(?P<file>.+):(?P<line>\d+)\] \(style\) .*\[(?P<id>misra-c2012-[\d.]+)\]$"
)


class CppcheckFailedError(RuntimeError): ...


def _dump(runner: CommandRunner, command: Sequence[str]) -> None:
    result = runner.run(command)
    if result.returncode != 0 or result.stderr.strip():
        failed: str = f"cppcheck failed: {result.stderr.strip() or result.returncode}"
        raise CppcheckFailedError(failed)


def _findings(runner: CommandRunner, command: Sequence[str], copies: dict[str, str]) -> list[str]:
    # misra.py prints findings to stderr and exits non-zero when there are any
    result = runner.run(command)
    lines = [line for line in result.stderr.splitlines() if line.strip()]
    matches = [FINDING_RE.match(line) for line in lines]
    unexpected = [line for line, match in zip(lines, matches, strict=True) if match is None]
    if unexpected or (result.returncode != 0 and not lines):
        failed: str = f"misra.py failed: {unexpected or result.returncode}"
        raise CppcheckFailedError(failed)
    return [
        f"{copies[match['file']]}:{match['line']}: {match['id']}"
        for match in matches
        if match is not None
    ]


def check_misra(runner: CommandRunner, sources: Sequence[Path], base: Path) -> list[str]:
    includes = [f"-I{folder}" for folder in sorted({source.parent for source in sources})]
    with tempfile.TemporaryDirectory() as scratch:
        copies: dict[str, str] = {}
        dumps: list[str] = []
        for index, source in enumerate(sources):
            # numbered folders keep same-named files apart, even outside base
            copy = Path(scratch) / str(index) / source.name
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, copy)
            copies[str(copy)] = source.relative_to(base, walk_up=True).as_posix()
            # the copy sits elsewhere, so every source folder is an include path
            _dump(
                runner,
                [
                    CPPCHECK,
                    "--dump",
                    "--quiet",
                    *includes,
                    str(copy),
                ],
            )
            dumps.append(f"{copy}{DUMP_SUFFIX}")
        return _findings(
            runner, [sys.executable, MISRA_SCRIPT, "--quiet", "--no-summary", *dumps], copies
        )
