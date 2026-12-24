from abc import ABC, abstractmethod
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

from markcom.critical.findings import AllowlistUse, DeviationUse, Finding
from markcom.critical.settings import CriticalSettings


@dataclass(frozen=True)
class Project:
    base: Path
    settings: CriticalSettings
    allow: AllowlistUse
    deviations: DeviationUse

    def relative(self, path: Path) -> str:
        return path.relative_to(self.base, walk_up=True).as_posix()


class Language(ABC):
    suffixes: ClassVar[frozenset[str]]

    @abstractmethod
    def check(self, sources: Sequence[Path], project: Project) -> Iterator[Finding]: ...
