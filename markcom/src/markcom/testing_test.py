import os
import subprocess
from datetime import timedelta

import pytest

from markcom.commands import CommandFailedError
from markcom.testing import SUCCEEDED, FakeCommands, RealCommandError, ScriptedResult

TOOL = "tool"


def test_scripted_command_answered():
    commands = FakeCommands({(TOOL, "list"): ScriptedResult(0, "a\n")})
    result = commands.runner_for(frozenset({TOOL})).run([TOOL, "list", "--all"])
    assert (result.returncode, result.stdout) == (0, "a\n")
    assert commands.answered((TOOL, "list", "--all"), None)


def test_longest_prefix_wins():
    commands = FakeCommands({(TOOL,): SUCCEEDED, (TOOL, "bad"): ScriptedResult(1, "")})
    with pytest.raises(CommandFailedError):
        commands.runner_for(frozenset({TOOL})).run([TOOL, "bad"]).check_returncode()


def test_unscripted_command_fails_the_test():
    with pytest.raises(AssertionError):
        FakeCommands({}).runner_for(frozenset({TOOL})).run([TOOL])


def test_program_outside_the_runner_refused():
    with pytest.raises(PermissionError):
        FakeCommands({("other",): SUCCEEDED}).runner_for(frozenset({TOOL})).run(["other"])


def test_answered_starting_finds_commands_by_their_start():
    commands = FakeCommands({(TOOL,): SUCCEEDED})
    runner = commands.runner_for(frozenset({TOOL}))
    runner.run([TOOL, "add", "first"])
    runner.run([TOOL, "remove", "second"])
    assert commands.answered_starting((TOOL, "add")) == [(TOOL, "add", "first")]


@pytest.mark.usefixtures("isolate_from_the_machine")
def test_guard_refuses_real_commands():
    with pytest.raises(RealCommandError):
        subprocess.run(["/usr/bin/true"], check=False)


@pytest.mark.usefixtures("isolate_from_the_machine")
def test_guard_gives_each_test_its_own_home(tmp_path):
    assert os.environ["HOME"] == str(tmp_path)


def test_background_run_not_faked():
    runner = FakeCommands({}).runner_for(frozenset({TOOL}))
    with pytest.raises(NotImplementedError):
        runner.run_in_background([TOOL, "serve"], timedelta(seconds=1))
