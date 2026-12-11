from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from tree_sitter import Node


class Check(StrEnum):
    SAFELINT = "safelint"
    LOOP_BOUNDS = "loop_bounds"
    BANNED_CALLS = "banned_calls"
    PREPROCESSOR = "preprocessor"
    POINTERS = "pointers"
    STALE_ALLOWLIST = "stale_allowlist"


@dataclass(frozen=True)
class SourceFile:
    file: Path
    path: str
    root: Node


@dataclass(frozen=True)
class Excuse:
    allowlist: list[str]
    entry: str

    def applies(self) -> bool:
        return self.entry in self.allowlist


@dataclass(frozen=True)
class Finding:
    check: Check
    text: str
    excuse: Excuse | None
