import asyncio
from contextlib import asynccontextmanager
from threading import Event

import pytest
from nicegui import ui

from markcom.commands import CommandCancelledError
from markcom.long_job import CANCEL_MARKER, JobRunningError, LongJob, draw_job

WAIT_SECONDS = 10
# 0.1 s each, and pages redraw every binding_refresh_sec
REDRAW_RETRIES = 100


class Work:
    def __init__(self):
        self.reported = Event()
        self.released = Event()

    def half_then_wait(self, job):
        job.report_progress(0.5)
        self.reported.set()
        assert self.released.wait(WAIT_SECONDS)


def wait_for_cancel(job):
    assert job.cancelled.wait(WAIT_SECONDS)
    raise CommandCancelledError


def fail_some(job):
    job.report_failure("run 3")
    last = "run 4"
    raise ValueError(last)


@pytest.fixture
def work():
    return Work()


@asynccontextmanager
async def started(job):
    async with asyncio.TaskGroup() as tasks:
        running = tasks.create_task(job.run())
        await asyncio.sleep(0)
        yield running


async def test_shows_progress_while_running(serve, work):
    job = LongJob(work.half_then_wait)
    async with serve(lambda: draw_job(job)) as user:
        await user.open("/")
        await user.should_not_see(ui.linear_progress)
        async with started(job):
            await asyncio.to_thread(work.reported.wait, WAIT_SECONDS)
            await user.should_see(ui.linear_progress, retries=REDRAW_RETRIES)
            (bar,) = user.find(ui.linear_progress).elements
            assert bar.value == 0.5
            work.released.set()
        await user.should_not_see(ui.linear_progress, retries=REDRAW_RETRIES)


async def test_the_cancel_button_stops_the_job_without_a_failure(serve):
    job = LongJob(wait_for_cancel)
    async with serve(lambda: draw_job(job)) as user:
        await user.open("/")
        async with started(job):
            await user.should_see(marker=CANCEL_MARKER, retries=REDRAW_RETRIES)
            user.find(marker=CANCEL_MARKER).click()
    assert not job.is_running
    assert job.failures == ()


async def test_shows_reported_failures_and_the_one_that_ended_the_job(serve):
    job = LongJob(fail_some)
    async with serve(lambda: draw_job(job)) as user:
        await user.open("/")
        await job.run()
        assert job.failures == ("run 3", "run 4")
        await user.should_see("run 3", retries=REDRAW_RETRIES)
        await user.should_see("run 4")


async def test_a_second_start_while_running_is_refused(serve, work):
    job = LongJob(work.half_then_wait)
    async with serve(lambda: None), started(job):
        with pytest.raises(JobRunningError):
            await job.run()
        work.released.set()


async def test_a_new_run_starts_afresh(serve):
    job = LongJob(fail_some)
    async with serve(lambda: None):
        await job.run()
        await job.run()
    assert job.failures == ("run 3", "run 4")


async def test_work_still_running_when_the_app_quits_is_cancelled(serve, work):
    job = LongJob(work.half_then_wait)
    async with serve(lambda: None):
        running = asyncio.create_task(job.run())
        await asyncio.to_thread(work.reported.wait, WAIT_SECONDS)
        running.cancel()
        with pytest.raises(asyncio.CancelledError):
            await running
    assert job.cancelled.is_set()
    work.released.set()
