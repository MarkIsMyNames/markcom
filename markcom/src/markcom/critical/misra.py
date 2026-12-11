import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from cppcheck import get_cppcheck_dir
from pydantic import Field

from markcom.commands import CommandRunner
from markcom.config import ExternalModel

CPPCHECK: Final = str(get_cppcheck_dir() / "cppcheck")
# the MISRA addon runs under the current interpreter
PROGRAMS: Final = frozenset({CPPCHECK, sys.executable})
MISRA_PREFIX: Final = "misra-c2012-"
ERROR_LEVEL: Final = "error"
# the addon's findings are style warnings, so style must be on; SARIF goes to stderr
CPPCHECK_ARGS: Final = (
    "--addon=misra",
    f"--addon-python={sys.executable}",
    "--enable=style",
    "--output-format=sarif",
)


class SarifArtifact(ExternalModel):
    uri: str


class SarifRegion(ExternalModel):
    start_line: int = Field(alias="startLine")


class SarifPhysicalLocation(ExternalModel):
    artifact_location: SarifArtifact = Field(alias="artifactLocation")
    region: SarifRegion


class SarifLocation(ExternalModel):
    physical_location: SarifPhysicalLocation = Field(alias="physicalLocation")


class SarifResult(ExternalModel):
    rule_id: str = Field(alias="ruleId")
    level: str
    locations: list[SarifLocation]


class SarifRun(ExternalModel):
    results: list[SarifResult]


class SarifLog(ExternalModel):
    runs: list[SarifRun]


class CppcheckFailedError(RuntimeError): ...


def check_misra(runner: CommandRunner, sources: Sequence[Path], base: Path) -> list[str]:
    includes = [f"-I{folder}" for folder in sorted({source.parent for source in sources})]
    command = [CPPCHECK]
    command.extend(CPPCHECK_ARGS)
    command.extend(includes)
    command.extend(str(source) for source in sources)

    result = runner.run(command)
    if result.returncode != os.EX_OK:
        failed: str = f"cppcheck exited with {result.returncode}"
        raise CppcheckFailedError(failed)
    results = [
        found for run in SarifLog.model_validate_json(result.stderr).runs for found in run.results
    ]
    errors = [found.rule_id for found in results if found.level == ERROR_LEVEL]
    if errors:
        failed = f"cppcheck failed: {errors}"
        raise CppcheckFailedError(failed)
    return [
        f"{Path(location.artifact_location.uri).relative_to(base, walk_up=True).as_posix()}"
        f":{location.region.start_line}: {found.rule_id}"
        for found in results
        if found.rule_id.startswith(MISRA_PREFIX)
        for location in (place.physical_location for place in found.locations)
    ]
