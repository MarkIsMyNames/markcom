import asyncio
from contextlib import asynccontextmanager
from threading import Event

import pytest

from markcom.commands import CommandCancelledError
from markcom.long_job import JobRunningError, LongJob

WAIT_SECONDS = 10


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


async def test_reports_progress_while_running(work):
    job = LongJob(work.half_then_wait)
    async with started(job):
        await asyncio.to_thread(work.reported.wait, WAIT_SECONDS)
        assert (job.is_running, job.fraction) == (True, 0.5)
        work.released.set()
    assert not job.is_running


async def test_cancelling_stops_the_job_without_a_failure():
    job = LongJob(wait_for_cancel)
    async with started(job):
        job.cancel()
    assert not job.is_running
    assert job.failures == ()


async def test_keeps_reported_failures_and_the_one_that_ended_the_job():
    job = LongJob(fail_some)
    await job.run()
    assert job.failures == ("run 3", "run 4")


async def test_a_second_start_while_running_is_refused(work):
    job = LongJob(work.half_then_wait)
    async with started(job):
        with pytest.raises(JobRunningError):
            await job.run()
        work.released.set()


async def test_a_new_run_starts_afresh():
    job = LongJob(fail_some)
    await job.run()
    await job.run()
    assert job.failures == ("run 3", "run 4")


async def test_work_still_running_when_the_app_quits_is_cancelled(work):
    job = LongJob(work.half_then_wait)
    running = asyncio.create_task(job.run())
    await asyncio.to_thread(work.reported.wait, WAIT_SECONDS)
    running.cancel()
    with pytest.raises(asyncio.CancelledError):
        await running
    assert job.cancelled.is_set()
    work.released.set()
