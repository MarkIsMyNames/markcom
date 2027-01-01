import os
import select
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from threading import Event

import pytest

from markcom.commands import (
    CommandCancelledError,
    CommandFailedError,
    CommandRunner,
    CommandTimeoutError,
    RunLimits,
    SubprocessRunner,
)

PYTHON: str = sys.executable
MISSING: str = "markcom-no-such-command"
ENVIRONMENT: dict[str, str] = {"PATH": os.environ["PATH"], "MARKCOM_TEST": "given"}
STOP_TIMEOUT: timedelta = timedelta(seconds=5)
# child sends pid only once ready (handler set): test never races it
READY_TIMEOUT_SECONDS: float = 30.0
SLEEPER: str = (
    "import os, sys, time; open(sys.argv[1], 'w').write(str(os.getpid())); time.sleep(600)"
)
TERM_IGNORER: str = (
    "import os, signal, sys, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); "
    "open(sys.argv[1], 'w').write(str(os.getpid())); time.sleep(600)"
)


@pytest.fixture
def runner() -> CommandRunner:
    return SubprocessRunner(frozenset({PYTHON, MISSING}), ENVIRONMENT)


@pytest.fixture
def pid_fifo(tmp_path: Path) -> Path:
    path: Path = tmp_path / "pid"
    os.mkfifo(path)
    return path


def read_pid(fifo: Path) -> int:
    with os.fdopen(os.open(fifo, os.O_RDONLY | os.O_NONBLOCK), "rb", buffering=0) as reader:
        readable, _, _ = select.select([reader], [], [], READY_TIMEOUT_SECONDS)
        assert readable, "child never reported its pid"
        return int(reader.read())


def is_running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


# an orphan stays a zombie until init reaps it, so wait on its pidfd instead of polling
def wait_until_gone(pid: int) -> None:
    try:
        pidfd: int = os.pidfd_open(pid)
    except ProcessLookupError:
        return
    with os.fdopen(pidfd, "rb", buffering=0) as process:
        ended, _, _ = select.select([process], [], [], READY_TIMEOUT_SECONDS)
        assert ended, "process still running"


def run_args(runner: CommandRunner, args: list[str]) -> None:
    runner.run(args)


def enter_background(runner: CommandRunner, args: list[str]) -> None:
    with runner.run_in_background(args, STOP_TIMEOUT):
        pass


@pytest.mark.parametrize("returncode", [0, 2])
def test_run_returns_the_exit_code_and_output_without_raising(
    runner: CommandRunner, returncode: int
) -> None:
    script: str = f"import sys; print('out'); print('err', file=sys.stderr); exit({returncode})"
    completed = runner.run([PYTHON, "-c", script])
    assert (completed.returncode, completed.stdout, completed.stderr) == (
        returncode,
        "out\n",
        "err\n",
    )


@pytest.mark.parametrize("start", [run_args, enter_background])
def test_missing_command_raises_not_found(
    runner: CommandRunner, start: Callable[[CommandRunner, list[str]], None]
) -> None:
    with pytest.raises(FileNotFoundError):
        start(runner, [MISSING])


@pytest.mark.parametrize("start", [run_args, enter_background])
def test_a_program_not_allowed_is_refused(
    runner: CommandRunner, start: Callable[[CommandRunner, list[str]], None]
) -> None:
    with pytest.raises(PermissionError):
        start(runner, ["true"])


def test_the_child_gets_only_the_given_environment(runner: CommandRunner) -> None:
    script: str = "import os; print(sorted(k for k in os.environ if k != 'LC_CTYPE'))"
    assert runner.run([PYTHON, "-c", script]).stdout == "['MARKCOM_TEST', 'PATH']\n"


def test_run_passes_stdin_text(runner: CommandRunner) -> None:
    script: str = "import sys; exit(0 if sys.stdin.read() == 'y\\n' else 1)"
    assert runner.run([PYTHON, "-c", script], "y\n").returncode == 0


def test_background_stops_process_on_exit(runner: CommandRunner, pid_fifo: Path) -> None:
    with runner.run_in_background([PYTHON, "-c", SLEEPER, str(pid_fifo)], STOP_TIMEOUT):
        pid: int = read_pid(pid_fifo)
        assert is_running(pid)
    assert not is_running(pid)


def test_background_stops_process_when_body_raises(runner: CommandRunner, pid_fifo: Path) -> None:
    pids: list[int] = []

    def fail_inside_block() -> None:
        with runner.run_in_background([PYTHON, "-c", SLEEPER, str(pid_fifo)], STOP_TIMEOUT):
            pids.append(read_pid(pid_fifo))
            raise KeyError

    with pytest.raises(KeyError):
        fail_inside_block()
    assert not is_running(pids[0])


def test_background_kills_process_ignoring_terminate(runner: CommandRunner, pid_fifo: Path) -> None:
    with runner.run_in_background(
        [PYTHON, "-c", TERM_IGNORER, str(pid_fifo)], timedelta(milliseconds=100)
    ):
        pid: int = read_pid(pid_fifo)
    assert not is_running(pid)


def test_check_returncode_raises_command_failed_on_nonzero_exit(runner: CommandRunner) -> None:
    with pytest.raises(CommandFailedError):
        runner.run([PYTHON, "-c", "raise SystemExit(3)"]).check_returncode()


LONG_LIMIT: timedelta = timedelta(minutes=5)
# parent starts a child of its own, which reports its pid, and waits for it
PARENT_OF_SLEEPER: str = (
    "import subprocess, sys; "
    f"subprocess.run([sys.executable, '-c', {SLEEPER!r}, sys.argv[1]], check=False)"
)


def test_a_limited_run_that_finishes_in_time_returns_its_output(runner: CommandRunner) -> None:
    script: str = "import sys, time; time.sleep(0.3); print(sys.stdin.read()); exit(4)"
    completed = runner.run([PYTHON, "-c", script], "given", RunLimits(LONG_LIMIT, Event()))
    assert (completed.returncode, completed.stdout) == (4, "given\n")


def test_a_run_past_its_time_limit_is_stopped(runner: CommandRunner) -> None:
    limits: RunLimits = RunLimits(timedelta(milliseconds=200), Event())
    with pytest.raises(CommandTimeoutError):
        runner.run([PYTHON, "-c", "import time; time.sleep(600)"], limits=limits)


@pytest.mark.parametrize("script", [SLEEPER, TERM_IGNORER, PARENT_OF_SLEEPER])
def test_cancelling_a_run_stops_the_program_and_any_it_started(
    runner: CommandRunner, pid_fifo: Path, script: str
) -> None:
    limits: RunLimits = RunLimits(LONG_LIMIT, Event())
    with ThreadPoolExecutor() as pool:
        running = pool.submit(runner.run, [PYTHON, "-c", script, str(pid_fifo)], limits=limits)
        pid: int = read_pid(pid_fifo)
        limits.cancelled.set()
        with pytest.raises(CommandCancelledError):
            running.result()
    wait_until_gone(pid)


def test_a_run_cancelled_beforehand_does_not_start(runner: CommandRunner, tmp_path: Path) -> None:
    limits: RunLimits = RunLimits(LONG_LIMIT, Event())
    limits.cancelled.set()
    started: Path = tmp_path / "started"
    script: str = "import sys; open(sys.argv[1], 'w')"
    with pytest.raises(CommandCancelledError):
        runner.run([PYTHON, "-c", script, str(started)], limits=limits)
    assert not started.exists()
