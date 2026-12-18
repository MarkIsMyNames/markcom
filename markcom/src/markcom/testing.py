import subprocess
from collections.abc import Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import override

import pytest

from markcom.commands import CommandResult, CommandRunner


@dataclass(frozen=True)
class ScriptedResult:
    returncode: int
    stdout: str


SUCCEEDED: ScriptedResult = ScriptedResult(0, "")


def completed(
    args: Sequence[str], returncode: int = 0, stderr: str = "", stdout: str = ""
) -> CommandResult:
    return subprocess.CompletedProcess(tuple(args), returncode, stdout, stderr)


# Answers each command from a script keyed by argument prefixes; anything unscripted fails.
class FakeCommands:
    def __init__(self, script: Mapping[tuple[str, ...], ScriptedResult]) -> None:
        self._script: dict[tuple[str, ...], ScriptedResult] = dict(script)
        self._answered: set[tuple[tuple[str, ...], str | None]] = set()

    def runner_for(self, programs: frozenset[str]) -> CommandRunner:
        return FakeRunner(self, programs)

    def answered(self, args: Sequence[str], stdin_text: str | None) -> bool:
        return (tuple(args), stdin_text) in self._answered

    # For commands whose later arguments are temporary paths, so only their start is known.
    def answered_starting(self, prefix: Sequence[str]) -> list[tuple[str, ...]]:
        start: tuple[str, ...] = tuple(prefix)
        return sorted(args for args, _ in self._answered if args[: len(start)] == start)

    def answer(self, args: Sequence[str], stdin_text: str | None) -> CommandResult:
        key: tuple[str, ...] = tuple(args)
        # The longest scripted prefix wins, so one entry covers every call of a kind.
        prefixes: list[tuple[str, ...]] = [
            prefix for prefix in self._script if key[: len(prefix)] == prefix
        ]
        if not prefixes:
            message: str = f"unscripted command: {key} with input {stdin_text!r}"
            raise AssertionError(message)
        result: ScriptedResult = self._script[max(prefixes, key=len)]
        self._answered.add((key, stdin_text))
        return completed(key, result.returncode, stdout=result.stdout)


class FakeRunner(CommandRunner):
    def __init__(self, commands: FakeCommands, programs: frozenset[str]) -> None:
        self._commands: FakeCommands = commands
        self._programs: frozenset[str] = programs

    @override
    def run(self, args: Sequence[str], stdin_text: str | None = None) -> CommandResult:
        self._check_allowed(args)
        return self._commands.answer(args, stdin_text)

    # CommandRunner requires it, but no fake script covers a process left running.
    @override
    def run_in_background(
        self, args: Sequence[str], stop_timeout: timedelta
    ) -> AbstractContextManager[None]:
        message: str = f"FakeRunner can't run {args[0]} in the background for {stop_timeout}"
        raise NotImplementedError(message)

    # The same refusal as SubprocessRunner's.
    def _check_allowed(self, args: Sequence[str]) -> None:
        if args[0] not in self._programs:
            not_allowed: str = f"{args[0]} is not one of the programs this runner may start"
            raise PermissionError(not_allowed)


class RealCommandError(AssertionError): ...


# subprocess.run's and Popen's keyword values, as markcom's runners pass them.
type ProcessOption = str | bool | Mapping[str, str] | None


def _refuse_real_command(args: Sequence[str], **options: ProcessOption) -> None:
    del options
    message: str = f"a test tried to run a real command: {args}"
    raise RealCommandError(message)


# Keeps a test off the real machine: no real commands, and its own HOME and git config.
@pytest.fixture
def isolate_from_the_machine(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(subprocess, "run", _refuse_real_command)
    monkeypatch.setattr(subprocess, "Popen", _refuse_real_command)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / ".gitconfig"))
