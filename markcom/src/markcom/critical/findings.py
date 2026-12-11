from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from tree_sitter import Node

from markcom.critical.settings import Allowlists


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


class AllowlistUse:
    """Excuses findings by allowlist entry and remembers which entries were used."""

    def __init__(self, allowlists: Allowlists) -> None:
        self._allowlists = allowlists
        self._used: list[tuple[list[str], str]] = []

    def excuses(self, allowlist: list[str], entry: str) -> bool:
        if entry not in allowlist:
            return False
        self._used.append((allowlist, entry))
        return True

    def stale(self) -> list[str]:
        # pydantic models iterate as (field, value): each allowlist with its name
        return [
            f"{kind} entry {entry} excuses nothing"
            for kind, entries in self._allowlists
            for entry in entries
            if not any(used is entries and name == entry for used, name in self._used)
        ]


@dataclass(frozen=True)
class Finding:
    check: Check
    text: str
