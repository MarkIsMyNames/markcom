from abc import ABC, abstractmethod
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

from markcom.critical.findings import AllowlistUse, DeviationUse, Finding
from markcom.critical.settings import CriticalSettings
from markcom.critical.syntax import SourceFile


@dataclass(frozen=True)
class Project:
    base: Path
    settings: CriticalSettings
    allow: AllowlistUse
    deviations: DeviationUse

    def relative(self, path: Path) -> str:
        return path.relative_to(self.base, walk_up=True).as_posix()


class LanguageExtras(ABC):
    """Checks one language needs on top of the general Power of Ten ones."""

    # SafeLint's name for the language
    language: ClassVar[str]

    @property
    @abstractmethod
    def assertion_names(self) -> frozenset[str]:
        """The only assertions that count, besides the project's own."""

    @abstractmethod
    def check(self, files: Sequence[SourceFile], project: Project) -> Iterator[Finding]: ...
