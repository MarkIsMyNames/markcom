import logging
import os
import signal
import subprocess
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from datetime import timedelta
from threading import Event
from time import monotonic
from typing import override

logger: logging.Logger = logging.getLogger(__name__)

# Callers type results and failures without importing subprocess (ruff S404).
type CommandResult = subprocess.CompletedProcess[str]
CommandFailedError = subprocess.CalledProcessError

CANCEL_CHECK_INTERVAL: timedelta = timedelta(milliseconds=100)


class CommandTimeoutError(Exception):
    def __init__(self, name: str, time_limit: timedelta) -> None:
        super().__init__(f"{name} was stopped at its time limit of {time_limit}")


class CommandCancelledError(Exception): ...


@dataclass(frozen=True)
class RunLimits:
    time_limit: timedelta
    cancelled: Event


def _communicate(
    process: subprocess.Popen[str], name: str, stdin_text: str | None, limits: RunLimits
) -> tuple[str, str]:
    deadline: float = monotonic() + limits.time_limit.total_seconds()
    unsent: str | None = stdin_text
    while True:
        try:
            return process.communicate(unsent, CANCEL_CHECK_INTERVAL.total_seconds())
        except subprocess.TimeoutExpired:
            # the first call keeps the input; passing it again is an error
            unsent = None
            if limits.cancelled.is_set():
                raise CommandCancelledError(name) from None
            if monotonic() >= deadline:
                raise CommandTimeoutError(name, limits.time_limit) from None


class CommandRunner(ABC):
    # never raises for an exit code: caller reads returncode or calls check_returncode()
    @abstractmethod
    def run(
        self, args: Sequence[str], stdin_text: str | None = None, limits: RunLimits | None = None
    ) -> CommandResult: ...

    # terminated on leaving the with block, killed after stop_timeout
    @abstractmethod
    def run_in_background(
        self, args: Sequence[str], stop_timeout: timedelta
    ) -> AbstractContextManager[None]: ...


class SubprocessRunner(CommandRunner):
    # subprocess finds programs on environment's PATH, not the parent's
    def __init__(self, programs: frozenset[str], environment: Mapping[str, str]) -> None:
        self._programs: frozenset[str] = programs
        self._environment: dict[str, str] = dict(environment)

    @override
    def run(
        self, args: Sequence[str], stdin_text: str | None = None, limits: RunLimits | None = None
    ) -> CommandResult:
        self._check_allowed(args)
        logger.info("Running %s", args[0])
        completed: CommandResult = (
            subprocess.run(
                args,
                input=stdin_text,
                env=self._environment,
                capture_output=True,
                text=True,
                check=False,
            )
            if limits is None
            else self._run_limited(args, stdin_text, limits)
        )
        logger.info("%s exited with %d", args[0], completed.returncode)
        return completed

    @override
    @contextmanager
    def run_in_background(self, args: Sequence[str], stop_timeout: timedelta) -> Iterator[None]:
        self._check_allowed(args)
        logger.info("Starting %s in the background", args[0])
        with subprocess.Popen(
            args, env=self._environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        ) as process:
            try:
                yield
            finally:
                process.terminate()
                try:
                    process.wait(stop_timeout.total_seconds())
                except subprocess.TimeoutExpired:
                    logger.warning(
                        "%s did not stop within %s of terminate, so it is killed",
                        args[0],
                        stop_timeout,
                    )
                    process.kill()
                    process.wait()
                logger.info("Stopped %s, exit code %d", args[0], process.returncode)

    def _run_limited(
        self, args: Sequence[str], stdin_text: str | None, limits: RunLimits
    ) -> CommandResult:
        if limits.cancelled.is_set():
            raise CommandCancelledError(args[0])
        # own session, so stopping its group also stops programs it started
        with subprocess.Popen(
            args,
            env=self._environment,
            stdin=subprocess.DEVNULL if stdin_text is None else subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        ) as process:
            try:
                stdout, stderr = _communicate(process, args[0], stdin_text, limits)
            except BaseException:
                logger.warning("Stopping %s before it finished", args[0])
                os.killpg(process.pid, signal.SIGKILL)
                raise
        return subprocess.CompletedProcess(args, process.returncode, stdout, stderr)

    def _check_allowed(self, args: Sequence[str]) -> None:
        if args[0] not in self._programs:
            not_allowed: str = f"{args[0]} is not one of the programs this runner may start"
            raise PermissionError(not_allowed)


# Builds a runner allowed to start only the given programs.
type RunnerFactory = Callable[[frozenset[str]], CommandRunner]
