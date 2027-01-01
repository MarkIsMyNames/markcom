import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from threading import Event

from nicegui import run, ui

from markcom.commands import CommandCancelledError

logger: logging.Logger = logging.getLogger(__name__)

NO_PROGRESS: float = 0.0
CANCEL_ICON: str = "cancel"
CANCEL_MARKER: str = "cancel-job"
PANEL_STYLE: str = "w-full items-center no-wrap"
FAILURES_STYLE: str = "text-negative whitespace-pre-line"


class JobRunningError(RuntimeError): ...


class LongJob:
    """Runs on a worker thread. Pages poll its attributes, so it never touches their elements."""

    def __init__(self, work: Callable[["LongJob"], None]) -> None:
        self._work: Callable[[LongJob], None] = work
        self.cancelled: Event = Event()
        self.fraction: float = NO_PROGRESS
        self.failures: tuple[str, ...] = ()
        self.is_running: bool = False

    def report_progress(self, fraction: float) -> None:
        self.fraction = fraction

    def report_failure(self, failure: str) -> None:
        logger.warning("part of the job failed: %s", failure)
        self.failures += (failure,)

    def cancel(self) -> None:
        logger.info("job cancelled")
        self.cancelled.set()

    async def run(self) -> None:
        with self._running():
            await run.io_bound(self._work, self)

    @contextmanager
    def _running(self) -> Iterator[None]:
        if self.is_running:
            raise JobRunningError
        self.cancelled.clear()
        self.fraction = NO_PROGRESS
        self.failures = ()
        self.is_running = True
        logger.info("job started")
        try:
            yield
        except CommandCancelledError:
            logger.info("job stopped by its cancellation")
        except Exception as error:
            logger.exception("job failed")
            self.failures += (str(error) or type(error).__name__,)
        finally:
            # quitting leaves the worker thread running, and the process waits for it
            self.cancelled.set()
            self.is_running = False
            logger.info("job ended, fraction done %.2f", self.fraction)


def draw_job(job: LongJob) -> None:
    with ui.row().classes(PANEL_STYLE).bind_visibility_from(job, "is_running"):
        ui.linear_progress(show_value=False).bind_value_from(job, "fraction")
        ui.button(icon=CANCEL_ICON, on_click=job.cancel).mark(CANCEL_MARKER)
    ui.label().classes(FAILURES_STYLE).bind_text_from(job, "failures", backward="\n".join)
