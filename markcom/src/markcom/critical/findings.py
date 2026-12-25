from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePosixPath

from markcom.critical.settings import Allowlists, Deviation


class Check(StrEnum):
    CPPCHECK = "cppcheck"
    SAFELINT = "safelint"
    INDIRECT_RECURSION = "indirect_recursion"
    MUTABLE_STATICS = "mutable_statics"
    LOOP_BOUNDS = "loop_bounds"
    DYNAMIC_CALLS = "dynamic_calls"
    BANNED_CALLS = "banned_calls"
    PREPROCESSOR = "preprocessor"
    POINTERS = "pointers"
    PARAMETER_CHECKS = "parameter_checks"
    STALE_ALLOWLIST = "stale_allowlist"
    STALE_DEVIATION = "stale_deviation"


@dataclass(frozen=True)
class Finding:
    check: Check
    text: str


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

    def stale(self) -> list[Finding]:
        # pydantic models iterate as (field, value): each allowlist with its name
        return [
            Finding(Check.STALE_ALLOWLIST, f"{kind} entry {entry} excuses nothing")
            for kind, entries in self._allowlists
            for entry in entries
            if not any(used is entries and name == entry for used, name in self._used)
        ]


class DeviationUse:
    """Excuses findings a deviation covers and remembers which deviations were used."""

    def __init__(self, deviations: list[Deviation]) -> None:
        self._deviations = deviations
        self._used: list[Deviation] = []

    def excuses(self, path: str, rule: str) -> bool:
        matching = [
            deviation
            for deviation in self._deviations
            if deviation.rule == rule and PurePosixPath(path).full_match(deviation.files)
        ]
        self._used.extend(matching)
        return bool(matching)

    def stale(self) -> list[Finding]:
        return [
            Finding(
                Check.STALE_DEVIATION,
                f"deviation {deviation.rule} for {deviation.files} excuses nothing",
            )
            for deviation in self._deviations
            if deviation not in self._used
        ]
