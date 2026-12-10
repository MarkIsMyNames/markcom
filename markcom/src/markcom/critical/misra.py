import re
import shutil
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from markcom.commands import CommandRunner

CPPCHECK: Final = "cppcheck"
ADDON_FOLDERS: Final = ("share/Cppcheck/addons", "share/cppcheck/addons")
MISRA_SCRIPT: Final = "misra.py"
DUMP_SUFFIX: Final = ".dump"
FINDING_RE: Final = re.compile(
    r"^\[(?P<file>.+):(?P<line>\d+)\] \(style\) .*\[(?P<id>misra-c2012-[\d.]+)\]$"
)


class CppcheckMissingError(FileNotFoundError): ...


class CppcheckFailedError(RuntimeError): ...


def _cppcheck() -> Path:
    found = shutil.which(CPPCHECK)
    if found is None:
        missing: str = "cppcheck is not on PATH"
        raise CppcheckMissingError(missing)
    return Path(found).resolve()


def _misra_script(cppcheck: Path) -> Path:
    prefix = cppcheck.parent.parent
    for folder in ADDON_FOLDERS:
        script = prefix / folder / MISRA_SCRIPT
        if script.is_file():
            return script
    missing: str = f"{MISRA_SCRIPT} not found under {prefix}"
    raise CppcheckMissingError(missing)


def find_programs() -> frozenset[str]:
    return frozenset({str(_cppcheck()), sys.executable})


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


def check_misra(runner: CommandRunner, sources: Sequence[Path], root: Path) -> list[str]:
    cppcheck = _cppcheck()
    script = _misra_script(cppcheck)
    includes = [f"-I{folder}" for folder in sorted({source.parent for source in sources})]
    with tempfile.TemporaryDirectory() as scratch:
        copies: dict[str, str] = {}
        dumps: list[str] = []
        for source in sources:
            relative = source.relative_to(root)
            copy = Path(scratch) / relative
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, copy)
            copies[str(copy)] = relative.as_posix()
            # the copy sits elsewhere, so every source folder is an include path
            _dump(
                runner,
                [
                    str(cppcheck),
                    "--dump",
                    "--quiet",
                    *includes,
                    str(copy),
                ],
            )
            dumps.append(f"{copy}{DUMP_SUFFIX}")
        return _findings(
            runner, [sys.executable, str(script), "--quiet", "--no-summary", *dumps], copies
        )
